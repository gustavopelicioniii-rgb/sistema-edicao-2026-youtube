"""Operações locais do Studio OS. CLI e painel usam get() e post().

A pasta do episódio continua sendo o identificador e a fonte dos artefatos.
O SQLite guarda planejamento, aprovações, revisões, execuções e medições.

Integração: action identifica a operação e acao é o alias dos formulários.
Mutações de registros retornam item; textos retornam texto, versao, assinatura
e revisoes. A fila recebe comando como argv de fv.py, sem o executável.
Para acompanhar uma automação, envie o item.id como execucao e inclua no
e tentativa ao registrar o resultado. Retomar devolve o próximo comando
quando as revisões exigidas estão aprovadas.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sqlite3
import sys
from contextlib import closing, contextmanager
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from urllib.parse import quote, unquote, urlsplit
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from motor.util import RAIZ, ErroFluxo

BANCO = "studio_os.sqlite3"
FUSO = "America/Sao_Paulo"
ETAPAS = ("roteiro", "narracao", "midia", "analisar", "timeline", "render",
          "thumbnail", "publicacao", "verificar", "shorts")
REVISOES = ("roteiro", "narracao", "midia", "edicao", "thumb", "publicacao")
DEPENDENCIAS = {
    "roteiro": (),
    "narracao": ("roteiro",),
    "midia": ("narracao",),
    "edicao": ("midia",),
    "thumb": (),
    "publicacao": ("edicao", "thumb"),
}
COLUNAS = ("ideias", "roteiro", "narracao", "midia", "edicao", "publicacao")
NOS = (
    ("pesquisa", "Pesquisa de tendências", None, None),
    ("roteiro", "Agente de roteiro", "roteiro", "roteiro"),
    ("midia", "Geração de imagens", "midia", "midia"),
    ("narracao", "Narração IA", "narracao", "narracao"),
    ("render", "Renderização", "analisar", "render"),
    ("publicacao", "Publicação YouTube", "publicacao", "verificar"),
)
CATEGORIAS = ("imagens", "narracao", "edicao", "outros")
RECURSOS = ("ideias", "agenda", "automacoes", "revisoes", "canais", "roteiro",
            "midia", "thumb", "custos", "eventos")
MIGRACOES = (
    (
        """CREATE TABLE registros (
            recurso TEXT NOT NULL, id TEXT NOT NULL, dados TEXT NOT NULL,
            PRIMARY KEY (recurso, id)
        )""",
        """CREATE TABLE versoes_texto (
            episodio TEXT NOT NULL, recurso TEXT NOT NULL, versao INTEGER NOT NULL,
            texto TEXT NOT NULL, quando TEXT NOT NULL,
            PRIMARY KEY (episodio, recurso, versao)
        )""",
        """CREATE TABLE versoes_automacao (
            id TEXT NOT NULL, versao INTEGER NOT NULL, dados TEXT NOT NULL,
            PRIMARY KEY (id, versao)
        )""",
        """CREATE TABLE eventos (
            id INTEGER PRIMARY KEY, tipo TEXT NOT NULL, mensagem TEXT NOT NULL,
            episodio TEXT, dados TEXT NOT NULL, quando TEXT NOT NULL
        )""",
    ),
    (
        "CREATE INDEX eventos_episodio ON eventos (episodio, id)",
        """CREATE TABLE revisoes (
            episodio TEXT NOT NULL, etapa TEXT NOT NULL, status TEXT NOT NULL,
            assinatura TEXT, observacao TEXT NOT NULL, quando TEXT NOT NULL,
            PRIMARY KEY (episodio, etapa)
        )""",
    ),
)


class _PreRequisito(ErroFluxo):
    """Uma transição recusada que também deve aparecer no histórico."""


def _json(dados):
    try:
        return json.dumps(dados, ensure_ascii=False, allow_nan=False)
    except (ValueError, TypeError) as exc:
        raise ErroFluxo("dados inválidos para JSON") from exc


def _agora():
    return datetime.now(UTC).isoformat(timespec="microseconds")


@contextmanager
def _banco(escrita=False):
    with closing(sqlite3.connect(Path(RAIZ) / BANCO, timeout=15, isolation_level=None)) as db:
        db.row_factory = sqlite3.Row
        try:
            versao = db.execute("PRAGMA user_version").fetchone()[0]
            if versao != len(MIGRACOES):
                db.execute("BEGIN IMMEDIATE")
                versao = db.execute("PRAGMA user_version").fetchone()[0]
                if versao > len(MIGRACOES):
                    raise ErroFluxo("banco criado por uma versão mais recente do Studio OS")
                for indice, comandos in enumerate(MIGRACOES[versao:], start=versao + 1):
                    for comando in comandos:
                        db.execute(comando)
                    db.execute(f"PRAGMA user_version = {indice}")
                db.commit()
            db.execute("BEGIN IMMEDIATE" if escrita else "BEGIN")
            yield db
            db.commit()
        except sqlite3.Error as exc:
            db.rollback()
            raise ErroFluxo(f"falha no banco local do Studio OS: {exc}") from exc


def _objeto(valor, campo):
    if not isinstance(valor, dict):
        raise ErroFluxo(f"{campo} deve ser um objeto")
    return valor


def _texto(valor, campo, limite=2000, vazio=False):
    if not isinstance(valor, str) or (not vazio and not valor.strip()) or len(valor) > limite or "\x00" in valor:
        raise ErroFluxo(f"{campo} inválido")
    return valor


def _id(valor, campo="id"):
    valor = _texto(valor, campo, 128)
    if (not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", valor)
            or valor.endswith(".") or re.fullmatch(r"(?i:CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])", valor.split(".")[0])):
        raise ErroFluxo(f"{campo} inválido")
    return valor


def _opcao(valor, opcoes, campo):
    if valor not in opcoes:
        raise ErroFluxo(f"{campo} inválido. Escolha entre {', '.join(opcoes)}")
    return valor


def _bool(valor, campo):
    if not isinstance(valor, bool):
        raise ErroFluxo(f"{campo} deve ser true ou false")
    return valor


def _filtro_bool(valor, campo):
    if isinstance(valor, str) and valor.lower() in ("true", "false", "1", "0"):
        return valor.lower() in ("true", "1")
    return _bool(valor, campo)


def _filtro_inteiro(valor, campo, minimo=0, maximo=500):
    if isinstance(valor, str) and re.fullmatch(r"[0-9]{1,19}", valor):
        valor = int(valor)
    return _inteiro(valor, campo, minimo, maximo)


def _numero(valor, campo, minimo=0):
    if type(valor) not in (int, float) or abs(valor) > 1e15 or not math.isfinite(valor) or valor < minimo:
        raise ErroFluxo(f"{campo} inválido")
    return valor


def _inteiro(valor, campo, minimo=0, maximo=500):
    if type(valor) is not int or not minimo <= valor <= maximo:
        raise ErroFluxo(f"{campo} inválido")
    return valor


def _dentro(base, relativo):
    base = base.resolve()
    destino = (base / relativo).resolve()
    if not destino.is_relative_to(base):
        raise ErroFluxo("caminho fora da pasta permitida")
    return destino


def _episodio(nome):
    pasta = _dentro(Path(RAIZ), "episodios") / _id(nome, "episodio")
    if pasta.resolve() != pasta or not _dentro(pasta, "episodio.json").is_file():
        raise ErroFluxo(f"episódio não encontrado: {nome}")
    return pasta


def _ler_json(pasta, arquivo, padrao):
    caminho = _dentro(pasta, arquivo)
    try:
        return json.loads(caminho.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return padrao
    except (ValueError, OSError) as exc:
        raise ErroFluxo(f"não foi possível ler {arquivo}") from exc


def _perfil(nome):
    nome = _id(nome, "perfil")
    pasta = _dentro(Path(RAIZ), "perfis")
    if nome.startswith("_") or not _dentro(pasta, f"{nome}.json").is_file():
        raise ErroFluxo(f"perfil não encontrado: {nome}")
    return nome


def _buscar(db, recurso, identificador, obrigatorio=True):
    linha = db.execute("SELECT dados FROM registros WHERE recurso = ? AND id = ?",
                       (recurso, identificador)).fetchone()
    if linha:
        return json.loads(linha["dados"])
    if obrigatorio:
        raise ErroFluxo(f"{recurso}: registro não encontrado ({identificador})")
    return None


def _listar(db, recurso):
    linhas = db.execute("SELECT dados FROM registros WHERE recurso = ? ORDER BY rowid DESC", (recurso,))
    return [json.loads(linha["dados"]) for linha in linhas]


def _salvar(db, recurso, item):
    db.execute("""INSERT INTO registros VALUES (?, ?, ?)
        ON CONFLICT(recurso, id) DO UPDATE SET dados = excluded.dados""", (recurso, item["id"], _json(item)))
    return item


def _evento(db, tipo, mensagem, episodio=None, dados=None):
    quando = _agora()
    dados = {} if dados is None else dados
    cursor = db.execute("INSERT INTO eventos (tipo, mensagem, episodio, dados, quando) VALUES (?, ?, ?, ?, ?)",
                        (tipo, mensagem, episodio, _json(dados), quando))
    return {"id": cursor.lastrowid, "tipo": tipo, "mensagem": mensagem, "episodio": episodio,
            "dados": dados, "quando": quando}


def _acao(data, permitidas, padrao=None):
    acao = data.get("action", data.get("acao", padrao))
    acao = {"editar": "atualizar", "remover": "excluir"}.get(acao, acao) if isinstance(acao, str) else acao
    return _opcao(acao, permitidas, "action")


def _fuso(nome):
    nome = _texto(nome, "fuso", 128)
    try:
        return ZoneInfo(nome)
    except ZoneInfoNotFoundError:
        # Instalações Windows sem tzdata mantêm o fuso padrão atual do estúdio.
        if nome == FUSO:
            return timezone(timedelta(hours=-3), FUSO)
        if nome == "UTC":
            return UTC
        raise ErroFluxo(f"fuso indisponível: {nome}") from None
    except ValueError as exc:
        raise ErroFluxo("fuso inválido") from exc


def _data(valor, campo="data"):
    try:
        return date.fromisoformat(_texto(valor, campo, 10))
    except ValueError as exc:
        raise ErroFluxo(f"{campo} deve ser AAAA-MM-DD") from exc


def _instante(valor, fuso=UTC, campo="quando"):
    try:
        resultado = datetime.fromisoformat(_texto(valor, campo, 50))
    except ValueError as exc:
        raise ErroFluxo(f"{campo} inválido. Use data e hora ISO 8601") from exc
    return resultado.replace(tzinfo=fuso) if resultado.tzinfo is None else resultado


def _url_http(valor, campo):
    valor = _texto(valor, campo, 2048)
    try:
        url = urlsplit(valor)
        if (url.scheme in ("http", "https") and url.hostname and url.username is None
                and not re.search(r"[\s\\\x00-\x1f\x7f]", valor)):
            return valor
    except ValueError:
        pass
    raise ErroFluxo(f"{campo}: use uma URL HTTP ou HTTPS válida")


def _imagem(valor, campo):
    if valor in (None, ""):
        return None
    valor = _texto(valor, campo, 2048)
    prefixo = next((prefixo for prefixo in ("/estatico/", "/static/") if valor.startswith(prefixo)), None)
    if prefixo:
        relativo = unquote(valor.removeprefix(prefixo))
        if (re.fullmatch(r"[\w ./-]+\.(?:jpe?g|png|webp|gif|avif)", relativo, re.IGNORECASE)
                and all(parte not in ("", ".", "..") and not parte.endswith((".", " "))
                        for parte in relativo.split("/"))):
            _dentro(_dentro(Path(RAIZ), "painel"), relativo)
            return "/estatico/" + quote(relativo, safe="")
        raise ErroFluxo(f"{campo}: caminho de imagem estática inválido")
    return _url_http(valor, campo)


def _canais(db, params):
    pasta = _dentro(Path(RAIZ), "perfis")
    base = _objeto(_ler_json(pasta, "_base.json", {}), "perfil base")
    itens = []
    for arquivo in sorted(pasta.glob("*.json")):
        nome = arquivo.stem
        if nome.startswith("_") or (params.get("perfil") and nome != params["perfil"]):
            continue
        dados = _objeto(_ler_json(pasta, arquivo.name, {}), "perfil")
        override = _buscar(db, "canais", nome, False) or {}
        estudio = dados.get("estudio") or {}
        item = {"id": nome, "perfil": nome, "nome": nome, "ativo": True, "capa_url": None,
                "avatar_url": None, "youtube_id": None, "idioma": dados.get("idioma", base.get("idioma")),
                "formato": dados.get("formato", base.get("formato")), **override}
        item["voz"] = {**(base.get("estudio", {}).get("voz") or {}), **(estudio.get("voz") or {}),
                       **(override.get("voz") or {})}
        item["voz"].pop("_provedores", None)
        filtro = params.get("ativo")
        if filtro is None or item["ativo"] is _filtro_bool(filtro, "ativo"):
            itens.append(item)
    return itens


def _youtube_id(valor):
    if valor is None or valor == "":
        return None
    if not re.fullmatch(r"UC[A-Za-z0-9_-]{22}", _texto(valor, "youtube_id", 24)):
        raise ErroFluxo("youtube_id deve ser o ID UC do canal")
    return valor


def _voz(valor):
    dados = {} if valor is None else _objeto(valor, "voz")
    for campo, valor in dados.items():
        nome = f"voz.{campo}"
        if campo == "provedor":
            _opcao(valor, ("piper", "windows", "elevenlabs"), nome)
        elif campo in ("piper_modelo", "windows_voz", "elevenlabs_voz", "elevenlabs_modelo"):
            _texto(valor, nome, 240, vazio=True)
            formatos = {"piper_modelo": r"[A-Za-z0-9_]+-[A-Za-z0-9_]+-[A-Za-z0-9_-]+",
                        "elevenlabs_voz": r"[A-Za-z0-9_-]+", "elevenlabs_modelo": r"[A-Za-z0-9_-]+",
                        "windows_voz": r"[\w][\w .(),'-]*"}
            if valor and not re.fullmatch(formatos[campo], valor):
                raise ErroFluxo(f"{nome} inválido")
        elif campo in ("velocidade", "pausa_frase_s", "pausa_paragrafo_s"):
            _numero(valor, nome, minimo=0.01 if campo == "velocidade" else 0)
        elif campo == "ajustar_ao_ritmo":
            _bool(valor, nome)
        else:
            raise ErroFluxo(f"opção de voz inválida: {campo}")
    return dados


def _canal_post(db, data):
    acao = _acao(data, ("criar", "atualizar", "salvar", "excluir"), "salvar")
    nome = _perfil(data.get("perfil", data.get("id")))
    if acao == "excluir":
        db.execute("DELETE FROM registros WHERE recurso = 'canais' AND id = ?", (nome,))
    else:
        item = _buscar(db, "canais", nome, False) or {"id": nome}
        for chave in ("capa_url", "avatar_url"):
            if chave in data:
                item[chave] = _imagem(data[chave], chave)
        if "nome" in data:
            item["nome"] = _texto(data["nome"], "nome", 160).strip()
        if "ativo" in data:
            item["ativo"] = _bool(data["ativo"], "ativo")
        if "youtube_id" in data:
            item["youtube_id"] = _youtube_id(data["youtube_id"])
        if "voz" in data:
            item["voz"] = _voz(data["voz"])
        _salvar(db, "canais", item)
    return {"item": _canais(db, {"perfil": nome})[0]}


def _novo_episodio(perfil, titulo, referencias, voz, pauta, nome=None):
    from motor.util import slug

    raiz = _dentro(Path(RAIZ), "episodios")
    raiz.mkdir(exist_ok=True)
    base = slug(titulo)[:80]
    gerar_nome = nome is None
    nome = base if gerar_nome else _id(nome, "episodio")
    # Uma promoção interrompida após a criação da pasta pode ser retomada pelo mesmo ID.
    for arquivo in raiz.glob(f"{nome}*/episodio.json" if gerar_nome else f"{nome}/episodio.json"):
        if arquivo.parent.is_symlink():
            continue
        try:
            config = _ler_json(arquivo.parent, arquivo.name, {})
        except ErroFluxo:
            continue
        if isinstance(config, dict) and (config.get("estudio") or {}).get("id_pauta") == pauta:
            return arquivo.parent.name
    if gerar_nome:
        indice = 2
        while (raiz / nome).exists() or (raiz / nome).is_symlink():
            nome = f"{base}_{indice}"
            indice += 1
        _id(nome, "episodio")
    destino = raiz / nome
    if destino.exists() or destino.is_symlink():
        raise ErroFluxo(f"episódio já existe: {nome}")
    with TemporaryDirectory(prefix=".studio-", dir=raiz) as temporario:
        pasta = Path(temporario) / nome
        for subpasta in ("fontes/baixados", "musicas", "trabalho", "saida"):
            (pasta / subpasta).mkdir(parents=True)
        (pasta / "links.txt").write_text("", encoding="utf-8")
        (pasta / "fontes.txt").write_text("", encoding="utf-8")
        ajustes = {"estudio": {"voz": voz}} if voz else {}
        _gravar(pasta / "episodio.json", _json({"perfil": perfil, "titulo": titulo, "sobrescrever_perfil": ajustes,
                                              "estudio": {"tema": titulo, "referencias": referencias, "id_pauta": pauta}}))
        try:
            pasta.rename(destino)
        except FileExistsError as exc:
            raise ErroFluxo(f"episódio já existe: {nome}") from exc
    return nome


def _planejar(db, recurso, data):
    acao = _acao(data, ("criar", "atualizar", "excluir", "promover", "transicionar",
                        "confirmar") if recurso == "agenda" else
                 ("criar", "atualizar", "excluir", "promover", "transicionar"))
    if acao == "transicionar":
        return {"item": _transicionar(db, data)}
    if acao == "criar":
        item = {"id": uuid4().hex, "criado": _agora(), "status": "planejado" if recurso == "agenda" else "ideia"}
    else:
        item = _buscar(db, recurso, _id(data.get("id")))
    if acao == "excluir":
        if item.get("status") in ("enviado", "agendado", "publicado"):
            raise _PreRequisito("um registro de envio deve permanecer no calendário")
        db.execute("DELETE FROM registros WHERE recurso = ? AND id = ?", (recurso, item["id"]))
        return {"item": item}
    anterior = item.copy()
    episodio = data.get("episodio", item.get("episodio"))
    if episodio:
        cfg = _ler_json(_episodio(episodio), "episodio.json", {})
        if item.get("episodio") and item["episodio"] != episodio:
            raise _PreRequisito("o episódio vinculado já foi definido")
    else:
        if item.get("episodio"):
            raise _PreRequisito("o episódio vinculado já foi definido")
        cfg = {}
    item["episodio"] = episodio or None
    item["perfil"] = _perfil(data.get("perfil", item.get("perfil", cfg.get("perfil"))))
    if cfg and cfg.get("perfil") != item["perfil"]:
        raise _PreRequisito("o episódio pertence a outro perfil")
    item["titulo"] = _texto(data.get("titulo", item.get("titulo", cfg.get("titulo"))), "titulo", 240).strip()
    item["descricao"] = _texto(data.get("descricao", item.get("descricao", "")), "descricao", 8000, vazio=True)
    referencias = data.get("referencias", item.get("referencias", []))
    if not isinstance(referencias, list):
        raise ErroFluxo("referencias deve ser uma lista")
    for referencia in referencias:
        if isinstance(referencia, dict):
            _url_http(referencia.get("url"), "referencia.url")
        else:
            _url_http(referencia, "referencia")
    item["referencias"] = referencias
    if recurso == "agenda":
        item["fuso"] = data.get("fuso", item.get("fuso", FUSO))
        item["data"] = _instante(data.get("data", item.get("data")), _fuso(item["fuso"]), "data").isoformat()
        pedido = data.get("status", item["status"])
        video_existente = item.get("_youtube_video_id")
        if acao == "confirmar" and video_existente and data.get("youtube_video_id", video_existente) != video_existente:
            raise _PreRequisito("ID do vídeo diferente do ID já registrado")
        ordem = ("planejado", "enviado", "agendado", "publicado")
        _opcao(pedido, ordem, "status")
        if pedido != item["status"]:
            if acao != "confirmar" or (item["status"], pedido) not in {
                ("planejado", "enviado"), ("enviado", "agendado"), ("enviado", "publicado"), ("agendado", "publicado")
            }:
                raise _PreRequisito("a mudança de estado exige confirmação do envio ou do YouTube")
            if not item["episodio"]:
                raise _PreRequisito("vincule um episódio antes de confirmar o envio")
            video_id = _texto(data.get("youtube_video_id", item.get("_youtube_video_id")), "youtube_video_id", 11)
            if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id) or item.get("_youtube_video_id", video_id) != video_id:
                raise _PreRequisito("ID do vídeo inválido ou diferente do ID já registrado")
            item["_youtube_video_id"] = video_id
            item["status"] = pedido
        elif item["status"] != "planejado" and (item["data"] != anterior.get("data") or item["fuso"] != anterior.get("fuso")):
            raise _PreRequisito("a previsão só pode ser editada enquanto o agendamento é local")
    elif data.get("status", item["status"]) != item["status"]:
        raise _PreRequisito("use promover para iniciar a produção de uma ideia")
    if acao == "promover":
        if not item["episodio"]:
            # Verifica a serialização antes de criar a pasta.
            _json(item)
            canal = _buscar(db, "canais", item["perfil"], False) or {}
            if not canal.get("ativo", True):
                raise _PreRequisito("ative o canal antes de abrir um episódio")
            item["episodio"] = _novo_episodio(item["perfil"], item["titulo"], referencias,
                                              canal.get("voz"), item["id"], data.get("nome_episodio"))
        if recurso == "ideias":
            item["status"] = "em_producao"
    item["atualizado"] = _agora()
    _salvar(db, recurso, item)
    _evento(db, f"{recurso}.{acao}", item["titulo"], item["episodio"], {"id": item["id"]})
    return {"item": _agenda_publica(item) if recurso == "agenda" else item}


def _agenda_publica(item):
    item = item.copy()
    video_id = item.pop("_youtube_video_id", None)
    if video_id and item["status"] in ("agendado", "publicado"):
        item["youtube_video_id"] = video_id
        if item["status"] == "publicado":
            item["youtube_url"] = f"https://www.youtube.com/watch?v={video_id}"
    return item



def _ler_texto(pasta, recurso):
    if recurso == "thumb":
        dados = _objeto(_ler_json(pasta, "roteiro.json", {}), "roteiro.json")
        return (dados.get("thumbnail") or {}).get("texto") or ""
    try:
        return _dentro(pasta, "roteiro.txt").read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return ""


def _gravar(caminho, texto):
    # Mesmo volume para replace atômico, inclusive em Windows.
    with NamedTemporaryFile(mode="w", encoding="utf-8", newline="", delete=False,
                            dir=caminho.parent, prefix=f".{caminho.name}.") as arquivo:
        temporario = Path(arquivo.name)
        try:
            arquivo.write(texto)
            arquivo.flush()
            os.fsync(arquivo.fileno())
            arquivo.close()
            os.replace(temporario, caminho)
        finally:
            temporario.unlink(missing_ok=True)


def _versoes_texto(db, pasta, recurso):
    return [dict(linha) for linha in db.execute("""SELECT versao, texto, quando FROM versoes_texto
        WHERE episodio = ? AND recurso = ? ORDER BY versao DESC""", (pasta.name, recurso))]


def _thumbs(pasta):
    return [caminho for caminho in sorted(_dentro(pasta, "saida").glob("thumbnail_*.jpg"))
            if re.fullmatch(r"thumbnail_[0-9]+\.jpg", caminho.name)
            and _dentro(pasta, caminho).is_file()]


def _doc_texto(db, pasta, recurso):
    texto = _ler_texto(pasta, recurso)
    revisoes = _versoes_texto(db, pasta, recurso)
    atual = revisoes[0] if revisoes else None
    resposta = {"episodio": pasta.name, "texto": texto, "versao": atual["versao"] if atual else 0, "revisoes": revisoes,
                "assinatura": hashlib.sha256(texto.encode()).hexdigest(),
                "alterado_externamente": bool(atual and atual["texto"] != texto)}
    if recurso == "thumb":
        variantes = [{"nome": caminho.name, "url": f"/arquivo/{quote(pasta.name)}/saida/{caminho.name}"}
                     for caminho in _thumbs(pasta)]
        resposta.update(variantes=variantes, principal=_principal(pasta))
    return resposta


def _hash(arquivos):
    assinatura = []
    for arquivo in arquivos:
        try:
            stat = arquivo.stat()
        except FileNotFoundError:
            continue
        if not arquivo.is_file() or not stat.st_size:
            continue
        marca = ((stat.st_size, stat.st_mtime_ns) if stat.st_size > 512_000
                 else hashlib.sha256(arquivo.read_bytes()).hexdigest())
        assinatura.append((arquivo.name, marca))
    return hashlib.sha256(_json(assinatura).encode()).hexdigest() if assinatura else None


def _assinatura(pasta, etapa):
    if etapa == "roteiro":
        texto = _ler_texto(pasta, etapa)
        if texto.strip() and not texto.lstrip().startswith("Cole aqui o roteiro."):
            falas = [linha for linha in texto.splitlines() if linha.strip() and not linha.lstrip().startswith(("#", "@"))]
            if falas:
                return hashlib.sha256(texto.encode()).hexdigest()
        return None
    if etapa == "thumb":
        return _hash(_thumbs(pasta))
    if etapa == "edicao":
        return _hash(_videos(pasta))
    if etapa == "midia":
        midia = _dentro(pasta, "trabalho/midia.json")
        timeline = _dentro(pasta, "timeline.json")
        dados = _ler_json(pasta, "trabalho/midia.json", {})
        cenas = _ler_json(pasta, "timeline.json", {}).get("video") or []
        if dados.get("itens"):
            manual = [(cena.get("id"), cena.get("fonte"), cena.get("entrada")) for cena in cenas
                      if cena.get("selecao") == "manual"]
            return hashlib.sha256(_json([_hash((midia,)), manual]).encode()).hexdigest()
        return _hash((timeline,)) if cenas else None
    arquivo = {"narracao": "narracao.wav", "publicacao": "saida/publicacao.json"}[etapa]
    return _hash((_dentro(pasta, arquivo),))


def _assinatura_revisada(pasta, etapa, assinatura):
    if etapa == "thumb" and assinatura:
        return hashlib.sha256(_json([assinatura, _ler_texto(pasta, "thumb"),
                                    _principal(pasta)]).encode()).hexdigest()
    return assinatura


def _principal(pasta):
    pub = _ler_json(pasta, "saida/publicacao.json", {})
    nome = Path(pub["thumbnail"]).name if pub.get("thumbnail") else None
    variantes = [caminho.name for caminho in _thumbs(pasta)]
    return nome if nome in variantes else next(iter(variantes), None)


def _videos(pasta):
    return [_dentro(pasta, caminho) for caminho in sorted(_dentro(pasta, "saida").glob("*.mp4"))
            if not caminho.name.startswith("short_")]


def _revisoes_db(db, episodio):
    linhas = db.execute("SELECT * FROM revisoes WHERE episodio = ?", (episodio,))
    return {linha["etapa"]: dict(linha) for linha in linhas}


def _revisao_gravar(db, pasta, etapa, status, assinatura, observacao=""):
    db.execute("""INSERT INTO revisoes VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(episodio, etapa) DO UPDATE SET status = excluded.status, assinatura = excluded.assinatura,
        observacao = excluded.observacao, quando = excluded.quando""",
        (pasta.name, etapa, status, assinatura, observacao, _agora()))


def _revisoes(db, pasta):
    registradas = _revisoes_db(db, pasta.name)
    revisoes = {}
    for etapa in REVISOES:
        linha = registradas.get(etapa, {})
        status = linha.get("status", "pendente")
        if status == "aprovado":
            assinatura = _assinatura_revisada(pasta, etapa, _assinatura(pasta, etapa))
            if assinatura != linha["assinatura"] or any(revisoes[dep]["status"] != "aprovado" for dep in DEPENDENCIAS[etapa]):
                status = "desatualizado"
        revisoes[etapa] = {"episodio": pasta.name, "etapa": etapa, "status": status,
                          "observacao": linha.get("observacao", ""), "quando": linha.get("quando")}
    return revisoes


def _invalidar(db, pasta, etapas, motivo, retroceder=None):
    registradas = _revisoes_db(db, pasta.name)
    for etapa in etapas:
        assinatura = _assinatura(pasta, etapa)
        if assinatura or etapa in registradas:
            _revisao_gravar(db, pasta, etapa, "desatualizado", assinatura, motivo)
    progresso = _buscar(db, "producao", pasta.name, False)
    if progresso:
        coluna = retroceder or ("publicacao" if etapas[0] in ("thumb", "publicacao") else etapas[0])
        if COLUNAS.index(progresso["etapa"]) > COLUNAS.index(coluna):
            progresso.update(etapa=coluna, atualizado=_agora())
            _salvar(db, "producao", progresso)


def _editar_texto(db, recurso, data):
    acao = _acao(data, ("criar", "atualizar", "salvar", "excluir", "restaurar"), "salvar")
    pasta = _episodio(data.get("episodio"))
    atual = _doc_texto(db, pasta, recurso)
    assinatura_base = data.get("assinatura_base")
    if "versao_base" in data and (_inteiro(data["versao_base"], "versao_base", maximo=2**31) != atual["versao"]
                                  or (atual["alterado_externamente"] and not assinatura_base)):
        raise _PreRequisito("o conteúdo mudou. Recarregue antes de salvar")
    if assinatura_base is not None and assinatura_base != atual["assinatura"]:
        raise _PreRequisito("o conteúdo mudou. Recarregue antes de salvar")
    if acao == "restaurar":
        versao = _inteiro(data.get("versao"), "versao", 1, 2**31)
        nova = next((item["texto"] for item in atual["revisoes"] if item["versao"] == versao), None)
        if nova is None:
            raise ErroFluxo("versão de texto não encontrada")
    elif acao == "excluir":
        nova = ""
    else:
        nova = _texto(data.get("texto"), "texto", 500_000 if recurso == "roteiro" else 160, vazio=True)
    nova = nova.replace("\r\n", "\n").replace("\r", "\n")
    if nova == atual["texto"]:
        return atual
    versao = atual["versao"]
    anteriores = atual["revisoes"]
    for texto in ([atual["texto"]] if not anteriores or atual["alterado_externamente"] else []) + [nova]:
        versao += 1
        db.execute("INSERT INTO versoes_texto VALUES (?, ?, ?, ?, ?)", (pasta.name, recurso, versao, texto, _agora()))
    if recurso == "roteiro":
        _revisao_gravar(db, pasta, "roteiro", "pendente", None, "roteiro alterado")
        _invalidar(db, pasta, REVISOES[1:], "roteiro alterado", retroceder="roteiro")
        caminho, conteudo = _dentro(pasta, "roteiro.txt"), nova
    else:
        _invalidar(db, pasta, ("thumb", "publicacao"), "texto da thumbnail alterado")
        caminho = _dentro(pasta, "roteiro.json")
        dados = _ler_json(pasta, "roteiro.json", {})
        dados["thumbnail"] = {**(dados.get("thumbnail") or {}), "texto": nova}
        conteudo = _json(dados) + "\n"
    invalidadas = list(REVISOES[1:] if recurso == "roteiro" else ("thumb", "publicacao"))
    _evento(db, f"{recurso}.{acao}", "Texto atualizado", pasta.name, {"versao": versao, "invalidadas": invalidadas})
    resposta = {**atual, "texto": nova, "versao": versao, "revisoes": _versoes_texto(db, pasta, recurso),
                "assinatura": hashlib.sha256(nova.encode()).hexdigest(), "alterado_externamente": False,
                "invalidadas": invalidadas}
    _gravar(caminho, conteudo)
    return resposta


def _revisao_post(db, data):
    acao = _acao(data, ("aprovar", "rejeitar", "reabrir", "excluir", "salvar", "atualizar"))
    pasta = _episodio(data.get("episodio"))
    etapa = _opcao(data.get("etapa"), REVISOES, "etapa")
    observacao = _texto(data.get("observacao", data.get("nota", "")), "observacao", 2000, vazio=True)
    estados = {"aprovar": "aprovado", "rejeitar": "rejeitado", "reabrir": "pendente", "excluir": "pendente"}
    status = estados[acao] if acao in estados else _opcao(
        data.get("status"), ("pendente", "aprovado", "rejeitado"), "status")
    assinatura = _assinatura(pasta, etapa)
    anterior = _revisoes_db(db, pasta.name).get(etapa)
    if status == "aprovado":
        revisoes = _revisoes(db, pasta)
        for dep in DEPENDENCIAS[etapa]:
            if revisoes[dep]["status"] != "aprovado":
                raise _PreRequisito(f"aprove {dep} antes de aprovar {etapa}")
        if not assinatura:
            raise _PreRequisito(f"gere ou importe {etapa} antes de aprovar")
        if anterior and anterior["status"] == "desatualizado" and assinatura == anterior["assinatura"]:
            raise _PreRequisito(f"refaça {etapa} antes de aprovar")
        if etapa == "publicacao":
            _verificado(pasta)
        assinatura = _assinatura_revisada(pasta, etapa, assinatura)
    if status != "aprovado" or (anterior and anterior["status"] == "aprovado" and assinatura != anterior["assinatura"]):
        dependentes = {
            "roteiro": REVISOES[1:], "narracao": ("midia", "edicao", "publicacao"),
            "midia": ("edicao", "publicacao"), "edicao": ("publicacao",), "thumb": ("publicacao",),
            "publicacao": (),
        }[etapa]
        if dependentes:
            _invalidar(db, pasta, dependentes, f"revisão de {etapa} alterada")
    if anterior and anterior["status"] == "desatualizado" and status != "aprovado":
        # Reabrir uma revisão não libera o arquivo obsoleto para aprovação.
        assinatura = anterior["assinatura"]
        status = "desatualizado"
    _revisao_gravar(db, pasta, etapa, status, assinatura, observacao)
    _evento(db, f"revisao.{status}", f"{etapa}: {status}", pasta.name, {"etapa": etapa, "observacao": observacao})
    return {"item": _revisoes(db, pasta)[etapa]}


def _verificado(pasta):
    for video in _videos(pasta):
        relativo = f"saida/{video.stem}_verificacao.json"
        verificacao = _ler_json(pasta, relativo, {})
        if verificacao.get("ok") is True and _dentro(pasta, relativo).stat().st_mtime_ns >= video.stat().st_mtime_ns:
            return
    raise _PreRequisito("verifique o render atual antes de publicar")


def _transicionar(db, data):
    pasta = _episodio(data.get("episodio"))
    destino = _opcao(data.get("etapa"), COLUNAS, "etapa")
    anterior = _buscar(db, "producao", pasta.name, False)
    revisoes = _revisoes(db, pasta)
    atual = anterior["etapa"] if anterior else "roteiro"
    if anterior is None:
        for coluna in COLUNAS[2:]:
            if revisoes[COLUNAS[COLUNAS.index(coluna) - 1]]["status"] != "aprovado":
                break
            atual = coluna
    origem, alvo = COLUNAS.index(atual), COLUNAS.index(destino)
    if alvo > origem + 1:
        raise _PreRequisito(f"avance uma etapa por vez a partir de {atual}")
    if alvo > origem and alvo >= 2:
        requisito = COLUNAS[alvo - 1]
        if revisoes[requisito]["status"] != "aprovado":
            raise _PreRequisito(f"aprove {requisito} antes de avançar para {destino}")
        if destino == "publicacao":
            _verificado(pasta)
    item = {"id": pasta.name, "episodio": pasta.name, "etapa": destino, "atualizado": _agora()}
    _evento(db, "producao.transicao", f"{atual} → {destino}", pasta.name, {"de": atual, "para": destino})
    return _salvar(db, "producao", item)


def _midia(pasta):
    metadados = _ler_json(pasta, "trabalho/midia.json", {})
    cenas = _ler_json(pasta, "timeline.json", {}).get("video") or []
    itens = []
    for identificador, midia in (metadados.get("itens") or {}).items():
        paragrafos = [indice for indice, dados in (metadados.get("paragrafos") or {}).items()
                      if identificador in dados.get("fontes", [])]
        itens.append({**midia, "id": identificador, "paragrafos": paragrafos,
                      "cenas": [cena["id"] for cena in cenas if cena.get("fonte") == identificador]})
    for cena in cenas:
        if cena.get("tipo") == "clipe" and cena.get("fonte") not in (metadados.get("itens") or {}):
            itens.append({"id": cena["id"], "fonte": cena.get("fonte"), "cenas": [cena["id"]], "paragrafos": []})
    por_id = {item["id"]: item for item in itens}
    cenas = [{**cena, "selecionado": por_id.get(cena.get("fonte"), {}),
              "candidatos": [{**opcao, "id": str(indice)}
                             for indice, opcao in enumerate(cena.get("candidatos") or [], 1)]}
             for cena in cenas if cena.get("tipo") == "clipe"]
    mistura = {}
    try:  # % de imagens em vigor (a do vídeo, se houver, ou a do canal) e a real da timeline
        from .episodio import Episodio
        ep = Episodio(pasta)
        mistura = {**((ep.perfil()["estudio"].get("midia") or {}).get("mistura") or {}),
                   "do_video": bool((((ep.config.get("sobrescrever_perfil") or {}).get("estudio") or {})
                                     .get("midia") or {}).get("mistura")),
                   "real": _ler_json(pasta, "timeline.json", {}).get("mistura")}
        mistura.pop("_comentario", None)
    except Exception:  # noqa: BLE001 — a página de mídia abre mesmo com perfil quebrado
        pass
    return {"items": itens, "creditos": metadados.get("creditos") or [], "cenas": cenas, "mistura": mistura}


def _midia_post(db, data):
    acao = _acao(data, ("aprovar", "rejeitar", "reabrir", "trocar", "gerar"))
    if acao in ("aprovar", "rejeitar", "reabrir"):
        return _revisao_post(db, {**data, "etapa": "midia"})
    pasta = _episodio(data.get("episodio"))
    if acao == "gerar":
        if _revisoes(db, pasta)["narracao"]["status"] != "aprovado":
            raise _PreRequisito("aprove narracao antes de gerar a mídia final")
        return {"comando": _producao(pasta, "midia", "midia") + ["--refazer", "midia"]}
    cena = _id(data.get("cena", data.get("id")), "cena")
    info = next((item for item in _midia(pasta)["cenas"] if item.get("id") == cena and item.get("tipo") == "clipe"), None)
    if info is None:
        raise ErroFluxo("clipe não encontrado na timeline")
    if data.get("entrada") not in (None, ""):
        # take livre: qualquer fonte do episódio (padrão: a atual) a partir de um ponto escolhido (ajuste fino/trim)
        fonte = _id(data.get("fonte") or info.get("fonte"), "fonte")
        fontes = _ler_json(pasta, "trabalho/fontes.json", {})
        if fonte not in fontes:
            raise ErroFluxo(f"fonte '{fonte}' não está registrada no episódio")
        try:
            entrada = round(float(data["entrada"]), 3)
        except (TypeError, ValueError) as e:
            raise ErroFluxo("entrada: informe o ponto de início em segundos") from e
        dur_take = float(info.get("fim", 0)) - float(info.get("inicio", 0))
        dur_fonte = float(fontes[fonte].get("duracao") or 0)
        if entrada < 0 or (dur_fonte and entrada > max(0.0, dur_fonte - 0.2)):
            raise ErroFluxo(f"entrada fora do clipe (0 a {dur_fonte:.1f} s)")
        if dur_fonte and entrada + dur_take > dur_fonte + 0.05:
            entrada = round(max(0.0, dur_fonte - dur_take), 3)  # o take precisa caber no clipe
        return {"comando": ["trocar", pasta.name, cena, "--fonte", fonte, "--entrada", f"{entrada:.3f}"]}
    candidatos = info.get("candidatos") or []
    candidato = data.get("candidato", data.get("take"))
    if isinstance(candidato, str) and not candidato.isdecimal():
        candidato = next((indice for indice, item in enumerate(candidatos, 1)
                          if candidato in (item.get("id"), item.get("fonte"))), None)
    candidato = _filtro_inteiro(candidato, "candidato", 1, len(candidatos))
    return {"comando": ["trocar", pasta.name, cena, "--candidato", str(candidato)]}



def _automacao_padrao():
    return {"id": "padrao", "nome": "Fluxo de produção", "ativo": True, "versao": 1, "gatilho": "manual",
            "limite_custo": None, "moeda": "BRL", "tentativas": 2,
            "nos": [{"id": identificador, "nome": nome, "ativo": True, "opcional": identificador == "pesquisa",
                     "aprovacao": identificador in ("roteiro", "midia", "narracao")}
                    for identificador, nome, _, _ in NOS if identificador != "pesquisa"]}


def _sem_pesquisa(item):
    """Fluxos salvos antes de 01/12/2026 começavam pela pesquisa de tendências, que saiu do painel."""
    if isinstance(item, dict) and isinstance(item.get("nos"), list):
        item["nos"] = [no for no in item["nos"] if not (isinstance(no, dict) and no.get("id") == "pesquisa")]
    return item


def _automacoes(db):
    itens = [_sem_pesquisa(item) for item in _listar(db, "automacoes")]
    if not any(item["id"] == "padrao" for item in itens):
        itens.insert(0, _automacao_padrao())
    return itens


def _automacao_obter(db, identificador):
    return _sem_pesquisa(_buscar(db, "automacoes", identificador, False) or _automacao_padrao()
                         if identificador == "padrao" else _buscar(db, "automacoes", identificador))


def _moeda(valor):
    if not re.fullmatch(r"[A-Z]{3}", _texto(valor, "moeda", 3)):
        raise ErroFluxo("moeda inválida. Use três letras maiúsculas")
    return valor


def _automacao_versao(db, item):
    db.execute("INSERT OR IGNORE INTO versoes_automacao VALUES (?, ?, ?)",
               (item["id"], item["versao"], _json(item)))


def _validar_nos(nos):
    if not isinstance(nos, list) or not nos:
        raise ErroFluxo("nos deve ser uma lista de etapas")
    base = {item["id"]: item for item in _automacao_padrao()["nos"]}
    saida = []
    vistos = set()
    nos = [no for no in nos if (no if isinstance(no, str) else (no or {}).get("id")) != "pesquisa"]
    for no in nos:
        no = {"id": no} if isinstance(no, str) else _objeto(no, "nó")
        identificador = _opcao(no.get("id"), tuple(base), "nó")
        if identificador in vistos:
            raise ErroFluxo(f"nó duplicado: {identificador}")
        vistos.add(identificador)
        item = base[identificador].copy()
        for campo in ("ativo", "opcional", "aprovacao"):
            if campo in no:
                item[campo] = _bool(no[campo], campo)
        saida.append(item)
    ativos = [item["id"] for item in saida if item["ativo"]]
    if not ativos:
        raise ErroFluxo("ative pelo menos um nó")
    if "render" in ativos and any(no in ativos and ativos.index(no) > ativos.index("render")
                                for no in ("roteiro", "narracao", "midia")):
        raise _PreRequisito("render deve seguir roteiro, narração e mídia")
    if "publicacao" in ativos and ativos[-1] != "publicacao":
        raise _PreRequisito("publicação deve ser o último nó")
    if "roteiro" in ativos and "narracao" in ativos and ativos.index("roteiro") > ativos.index("narracao"):
        raise _PreRequisito("roteiro deve vir antes de narração")
    return saida


def _automacao_config(db, acao, data):
    if acao == "criar":
        identificador = _id(data["id"]) if "id" in data else uuid4().hex
        if identificador == "padrao" or _buscar(db, "automacoes", identificador, False):
            raise ErroFluxo("automação já existe")
        anterior = {**_automacao_padrao(), "id": identificador, "versao": 0}
    else:
        anterior = _automacao_obter(db, _id(data.get("id", "padrao")))
    if "versao_base" in data and _inteiro(data["versao_base"], "versao_base", maximo=2**31) != anterior["versao"]:
        raise _PreRequisito("a automação mudou. Recarregue antes de salvar")
    item = anterior.copy()
    if acao == "excluir":
        item["ativo"] = False
        item["arquivado"] = True
    else:
        item["nome"] = _texto(data.get("nome", item["nome"]), "nome", 160).strip()
        item["ativo"] = _bool(data.get("ativo", item["ativo"]), "ativo")
        item["gatilho"] = _opcao(data.get("gatilho", item["gatilho"]), ("manual", "agenda", "ideia"), "gatilho")
        item["nos"] = _validar_nos(data.get("nos", item["nos"]))
        item["tentativas"] = _inteiro(data.get("tentativas", item["tentativas"]), "tentativas", 1, 20)
        limite = data.get("limite_custo", item["limite_custo"])
        item["limite_custo"] = _numero(limite, "limite_custo") if limite is not None else None
        item["moeda"] = _moeda(data.get("moeda", item["moeda"]))
        if item["ativo"]:
            item.pop("arquivado", None)
    if anterior["versao"] and item == anterior:
        return {"item": item}
    if anterior["versao"]:
        _automacao_versao(db, anterior)
    item["versao"] += 1
    item["atualizado"] = _agora()
    _automacao_versao(db, item)
    _evento(db, f"automacao.{acao}", item["nome"], dados={"id": item["id"], "versao": item["versao"]})
    return {"item": _salvar(db, "automacoes", item)}


def _producao(pasta, de, ate=None):
    de = _opcao(de, ETAPAS, "de")
    comando = ["produzir", pasta.name, "--de", de]
    if ate:
        ate = _opcao(ate, ETAPAS, "ate")
        if ETAPAS.index(ate) < ETAPAS.index(de):
            raise ErroFluxo("ate deve ser igual ou posterior a de")
        comando.extend(("--ate", ate))
    return comando


def _plano(item):
    plano = [no.copy() for no in item["nos"] if no["ativo"]]
    ids = [no["id"] for no in plano]
    if "midia" in ids and "narracao" in ids and ids.index("midia") < ids.index("narracao"):
        previa = plano[ids.index("midia")]
        previa["previa"] = True
        plano.insert(ids.index("narracao") + 1, {**previa, "id": "midia_final", "previa": False})
    return plano


def _comando_no(pasta, no):
    identificador = no["id"]
    if identificador == "pesquisa":
        cfg = _ler_json(pasta, "episodio.json", {})
        tema = (cfg.get("estudio") or {}).get("tema") or cfg.get("titulo") or pasta.name
        return ["pesquisar", "--", tema]
    if identificador == "midia_final":
        return _producao(pasta, "midia", "midia") + ["--refazer", "midia"]
    if identificador == "publicacao":
        return _producao(pasta, "thumbnail", "verificar")
    _, _, de, ate = next(item for item in NOS if item[0] == identificador)
    return _producao(pasta, de, ate)


def _revisao_no(no):
    if no.get("previa"):
        return None
    return {"roteiro": "roteiro", "narracao": "narracao", "midia": "midia", "midia_final": "midia",
            "render": "edicao", "publicacao": "publicacao"}.get(no["id"])


def _atingiu_limite(db, execucao):
    limite = execucao["config"]["limite_custo"]
    if limite is None:
        return False
    moeda = execucao["config"]["moeda"]
    valor = sum(Decimal(str(item["valor"])) for item in _listar(db, "custos")
                if item["episodio"] == execucao["episodio"] and item["valor"] is not None and item["moeda"] == moeda)
    return valor >= Decimal(str(limite))


def _automacao_executar(db, acao, data):
    if acao == "disparar":
        pasta = _episodio(data.get("episodio"))
        config = _automacao_obter(db, _id(data.get("id", "padrao")))
        if not config["ativo"]:
            raise _PreRequisito("automação inativa")
        if data.get("gatilho", "manual") != config["gatilho"]:
            raise _PreRequisito(f"o gatilho configurado é {config['gatilho']}")
        ativos = ("proposto", "em_execucao", "aguardando_revisao", "erro", "interrompido", "limite_custo")
        anterior = next((item for item in _listar(db, "execucoes")
                         if item["episodio"] == pasta.name and item["automacao"] == config["id"]
                         and item["status"] in ativos), None)
        if anterior:
            raise _PreRequisito(f"já existe uma execução aberta. Retome {anterior['id']}")
        atual = {"id": uuid4().hex, "automacao": config["id"], "versao": config["versao"], "episodio": pasta.name,
                 "criado": _agora(), "config": config, "plano": _plano(config), "indice": 0, "tentativa": 0}
    elif acao == "retomar" and not data.get("execucao"):
        pasta = _episodio(data.get("episodio"))
        estado = _ler_json(pasta, "trabalho/producao.json", {}).get("etapas") or {}
        falhas = [e for e in ETAPAS if (estado.get(e) or {}).get("status") == "erro"]
        de = data.get("de") or max(falhas, key=lambda e: estado[e].get("quando", ""), default=None)
        if de is None:
            raise _PreRequisito("indique de ou escolha uma execução com falha para retomar")
        comando = _producao(pasta, de, data.get("ate"))
        _evento(db, "producao.retomar", f"Retomada proposta a partir de {de}", pasta.name)
        return {"episodio": pasta.name, "comando": comando}
    else:
        atual = _buscar(db, "execucoes", _id(data.get("execucao"), "execucao"))
        pasta = _episodio(atual["episodio"])
        status = atual["status"]
        if status in ("concluido", "cancelado"):
            raise _PreRequisito("esta execução já foi encerrada")
        if "tentativa" in data and data["tentativa"] != atual["tentativa"]:
            raise _PreRequisito("o resultado pertence a outra tentativa")
        if "no" in data and data["no"] != atual["no"]:
            raise _PreRequisito("o resultado pertence a outro nó")
        if acao in ("iniciar", "concluir", "falhar", "interromper") and status not in ("proposto", "em_execucao"):
            raise _PreRequisito(f"a execução está {status}")
        if acao == "retomar":
            if status == "proposto":
                return {"item": atual, "comando": atual["comando"]}
            if status == "em_execucao":
                raise _PreRequisito("registre a interrupção antes de retomar")
            if status == "aguardando_revisao":
                etapa = _revisao_no(atual["plano"][atual["indice"]])
                if _revisoes(db, pasta)[etapa]["status"] != "aprovado":
                    raise _PreRequisito(f"aprove {etapa} antes de continuar")
                atual.update(indice=atual["indice"] + 1, tentativa=0)
        elif acao == "concluir":
            no = atual["plano"][atual["indice"]]
            etapa = _revisao_no(no)
            if no["aprovacao"] and etapa and _revisoes(db, pasta)[etapa]["status"] != "aprovado":
                atual["status"] = "aguardando_revisao"
            else:
                atual.update(indice=atual["indice"] + 1, tentativa=0)
                acao = "retomar"
        elif acao == "ignorar":
            if not atual["plano"][atual["indice"]]["opcional"] or status == "em_execucao":
                raise _PreRequisito("só é possível ignorar um nó opcional fora de execução")
            atual.update(indice=atual["indice"] + 1, tentativa=0)
            acao = "retomar"
        elif acao == "falhar":
            atual.update(status="erro", erro=_texto(data.get("erro"), "erro", 2000))
        else:
            atual["status"] = {"iniciar": "em_execucao", "interromper": "interrompido",
                               "cancelar": "cancelado"}[acao]
    comando = None
    if acao in ("disparar", "retomar"):
        if atual["indice"] == len(atual["plano"]):
            atual.update(status="concluido", no=None, erro=None)
        else:
            if atual["tentativa"] >= atual["config"]["tentativas"]:
                raise _PreRequisito("limite de tentativas atingido para este nó")
            no = atual["plano"][atual["indice"]]
            if _atingiu_limite(db, atual):
                atual.update(status="limite_custo", no=no["id"], erro="o episódio atingiu o limite de custo")
            else:
                comando = _comando_no(pasta, no)
                atual.update(status="proposto", no=no["id"], tentativa=atual["tentativa"] + 1, erro=None)
    atual.update(atualizado=_agora(), comando=comando)
    _salvar(db, "execucoes", atual)
    _evento(db, f"automacao.{atual['status']}", f"Execução da automação: {atual['status']}", pasta.name,
            {chave: atual[chave] for chave in ("id", "automacao", "versao", "no", "tentativa", "erro") if chave in atual})
    return {"item": atual, "comando": comando}


def _automacao_get(db, params):
    if params.get("execucao"):
        return {"items": [_buscar(db, "execucoes", _id(params["execucao"], "execucao"))]}
    if _filtro_bool(params.get("historico", False), "historico"):
        itens = _listar(db, "execucoes")
        if params.get("episodio"):
            itens = [item for item in itens if item["episodio"] == params["episodio"]]
        if params.get("id"):
            itens = [item for item in itens if item["automacao"] == params["id"]]
        return {"items": itens}
    itens = _automacoes(db)
    if params.get("id"):
        identificador = _id(params["id"])
        item = _automacao_obter(db, identificador)
        if _filtro_bool(params.get("versoes", False), "versoes"):
            linhas = db.execute("SELECT dados FROM versoes_automacao WHERE id = ? ORDER BY versao DESC", (identificador,))
            return {"items": [json.loads(linha["dados"]) for linha in linhas] or [item]}
        itens = [item]
    return {"items": itens}



def _custo_post(db, data):
    acao = _acao(data, ("registrar", "criar", "atualizar", "excluir"), "registrar")
    identificador = _id(data["id"]) if "id" in data else uuid4().hex
    if acao in ("atualizar", "excluir"):
        item = _buscar(db, "custos", identificador)
    else:
        anterior = _buscar(db, "custos", identificador, False)
        if anterior:
            if acao == "registrar":
                return {"item": anterior}
            raise ErroFluxo("lançamento já existe")
        item = {"id": identificador, "quando": _agora()}
    if acao == "excluir":
        db.execute("DELETE FROM registros WHERE recurso = 'custos' AND id = ?", (identificador,))
        _evento(db, "custo.excluir", item["operacao"], item["episodio"], {"id": identificador})
        return {"item": item}
    for campo in ("provedor", "operacao", "unidade"):
        item[campo] = _texto(data.get(campo, item.get(campo)), campo, 128).strip()
    item["categoria"] = _opcao(data.get("categoria", item.get("categoria", "outros")), CATEGORIAS, "categoria")
    item["quantidade"] = _numero(data.get("quantidade", item.get("quantidade")), "quantidade")
    episodio = data.get("episodio", item.get("episodio"))
    item["episodio"] = _episodio(episodio).name if episodio is not None else None
    item["quando"] = _instante(data.get("quando", item["quando"])).astimezone(UTC).isoformat(timespec="microseconds")
    valor = data.get("valor", item.get("valor"))
    origem = data.get("origem", item.get("origem", "desconhecido"))
    item["origem"] = _opcao(origem, ("real", "estimado", "desconhecido", "local"), "origem")
    if origem in ("desconhecido", "local") and valor is not None:
        raise ErroFluxo("uso sem tarifa deve ter valor monetário nulo")
    if origem in ("real", "estimado") and valor is None:
        raise ErroFluxo("informe o valor monetário ou use origem desconhecido")
    item["valor"] = _numero(valor, "valor") if valor is not None else None
    moeda = data.get("moeda", item.get("moeda"))
    item["moeda"] = _moeda(moeda) if moeda is not None else None
    if valor is not None and item["moeda"] is None:
        raise ErroFluxo("informe a moeda do valor monetário")
    for campo in ("tarifa", "taxa_conversao"):
        if campo in data:
            item[campo] = _numero(data[campo], campo) if data[campo] is not None else None
    for campo in ("tarifa_vigencia", "data_conversao"):
        if campo in data:
            item[campo] = _data(data[campo], campo).isoformat() if data[campo] is not None else None
    for valor_campo, data_campo in (("tarifa", "tarifa_vigencia"), ("taxa_conversao", "data_conversao")):
        if (item.get(valor_campo) is None) != (item.get(data_campo) is None):
            raise ErroFluxo(f"informe {valor_campo} e {data_campo} em conjunto")
    _evento(db, f"custo.{acao}", item["operacao"], item["episodio"], {"id": identificador})
    return {"item": _salvar(db, "custos", item)}


def _custos(db, params):
    moeda = _moeda(params.get("moeda", "BRL"))
    fuso = _fuso(params.get("fuso", FUSO))
    agora = _instante(_agora()).astimezone(fuso)
    hoje = agora.date()
    inicio = _data(params["inicio"], "inicio") if "inicio" in params else hoje
    fim = _data(params["fim"], "fim") if "fim" in params else hoje
    if inicio > fim:
        raise ErroFluxo("inicio deve ser anterior ou igual a fim")
    ontem = hoje - timedelta(days=1)
    fim_ontem = datetime.combine(ontem, agora.timetz())
    totais = {chave: Decimal(0) for chave in ("real", "estimado")}
    categorias = {categoria: totais.copy() for categoria in CATEGORIAS}
    total_hoje = total_ontem = Decimal(0)
    itens = []
    uso = {}
    hoje_conhecido = ontem_conhecido = False
    for item in _listar(db, "custos"):
        if any(params.get(campo) and params[campo] != item[campo] for campo in ("episodio", "categoria", "provedor", "id")):
            continue
        quando = _instante(item["quando"]).astimezone(fuso)
        monetario = item["valor"] is not None and item["moeda"] == moeda
        valor = Decimal(str(item["valor"])) if monetario else Decimal(0)
        if monetario and quando.date() == hoje and quando <= agora:
            total_hoje += valor
            hoje_conhecido = True
        if monetario and quando.date() == ontem and quando <= fim_ontem:
            total_ontem += valor
            ontem_conhecido = True
        if not inicio <= quando.date() <= fim:
            continue
        itens.append(item)
        if monetario:
            totais[item["origem"]] += valor
            categorias[item["categoria"]][item["origem"]] += valor
        chave = (item["provedor"], item["unidade"])
        uso[chave] = uso.get(chave, Decimal(0)) + Decimal(str(item["quantidade"]))
    return {"items": itens, "moeda": moeda, "inicio": inicio.isoformat(), "fim": fim.isoformat(),
            "total_hoje": float(total_hoje) if hoje_conhecido else None,
            "total_ontem_equivalente": float(total_ontem) if ontem_conhecido else None,
            "total": float(sum(totais.values())) if any(item["valor"] is not None and item["moeda"] == moeda
                                                         for item in itens) else None,
            "categorias": [{"categoria": chave, "total": float(sum(somas.values())),
                            **{origem: float(valor) for origem, valor in somas.items()}}
                           for chave, somas in categorias.items()],
            "uso": [{"provedor": provedor, "unidade": unidade, "quantidade": float(quantidade)}
                    for (provedor, unidade), quantidade in sorted(uso.items())]}


def _eventos(db, params):
    limite = _filtro_inteiro(params.get("limite", 100), "limite", 1)
    depois = _filtro_inteiro(params.get("desde", 0), "desde", maximo=2**63 - 1)
    linhas = db.execute("""SELECT * FROM eventos WHERE id > ?
        AND (? IS NULL OR episodio = ?) AND (? IS NULL OR tipo = ?)
        ORDER BY id DESC LIMIT ?""",
        (depois, params.get("episodio"), params.get("episodio"), params.get("tipo"), params.get("tipo"), limite))
    return [{**dict(linha), "criado": linha["quando"], "dados": json.loads(linha["dados"])} for linha in linhas]


def _evento_post(db, data):
    _acao(data, ("criar", "registrar"), "registrar")
    episodio = data.get("episodio")
    if episodio is not None:
        episodio = _episodio(episodio).name
    item = _evento(db, _texto(data.get("tipo"), "tipo", 120),
                   _texto(data.get("mensagem"), "mensagem", 2000), episodio,
                   _objeto(data.get("dados", {}), "dados"))
    return {"item": item}


def _get(db, recurso, params):
    if recurso == "canais":
        return {"items": _canais(db, params)}
    if recurso == "custos":
        return _custos(db, params)
    if recurso == "eventos":
        return {"items": _eventos(db, params)}
    if recurso == "automacoes":
        return _automacao_get(db, params)
    if recurso == "revisoes":
        if params.get("episodio"):
            pastas = [_episodio(params["episodio"])]
        else:
            raiz = _dentro(Path(RAIZ), "episodios")
            pastas = [pasta for pasta in sorted(raiz.glob("*"))
                      if not pasta.is_symlink() and (pasta / "episodio.json").is_file()]
        itens = [item for pasta in pastas for item in _revisoes(db, pasta).values()
                 if all(not params.get(campo) or item[campo] == params[campo] for campo in ("etapa", "status"))]
        return {"items": itens}
    if recurso in ("ideias", "agenda"):
        itens = [item for item in _listar(db, recurso)
                 if all(not params.get(campo) or item.get(campo) == params[campo]
                        for campo in ("id", "perfil", "episodio", "status"))]
        for item in itens:
            if item.get("episodio"):
                progresso = _buscar(db, "producao", item["episodio"], False)
                if progresso:
                    item["etapa"] = progresso["etapa"]
        if recurso == "agenda":
            fuso = _fuso(params["fuso"]) if "fuso" in params else None
            inicio = _data(params["inicio"], "inicio") if "inicio" in params else date.min
            fim = _data(params["fim"], "fim") if "fim" in params else date.max
            if inicio > fim:
                raise ErroFluxo("inicio deve ser anterior ou igual a fim")
            agenda = []
            for item in sorted(itens, key=lambda item: _instante(item["data"])):
                instante = _instante(item["data"])
                dia = instante.astimezone(fuso).date() if fuso else instante.date()
                if inicio <= dia <= fim:
                    agenda.append(_agenda_publica(item))
            itens = agenda
        return {"items": itens}
    pasta = _episodio(params.get("episodio"))
    if recurso == "midia":
        return _midia(pasta)
    return _doc_texto(db, pasta, recurso)


def get(recurso, params=None):
    """Consulta um recurso e retorna dados serializáveis em JSON."""
    recurso = _opcao(recurso, RECURSOS, "recurso")
    params = {} if params is None else _objeto(params, "params")
    try:
        with _banco() as db:
            return _get(db, recurso, params)
    except (OSError, UnicodeError, sqlite3.Error, OverflowError) as exc:
        raise ErroFluxo(f"não foi possível consultar {recurso}: {exc}") from exc


def _post(db, recurso, data):
    if recurso == "automacoes":
        configs = ("criar", "atualizar", "salvar", "excluir")
        acoes = ("disparar", "retomar", "iniciar", "concluir", "falhar", "interromper", "ignorar", "cancelar")
        acao = _acao(data, configs + acoes, "salvar")
        return (_automacao_config if acao in configs else _automacao_executar)(db, acao, data)
    if recurso in ("ideias", "agenda"):
        return _planejar(db, recurso, data)
    if recurso in ("roteiro", "thumb"):
        return _editar_texto(db, recurso, data)
    operacoes = {"canais": _canal_post, "revisoes": _revisao_post, "midia": _midia_post,
                 "custos": _custo_post, "cost": _custo_post, "eventos": _evento_post}
    return operacoes[recurso](db, data)


def post(recurso, data):
    """Executa a ação do recurso. Erros de validação são ErroFluxo."""
    recurso = _opcao(recurso, RECURSOS + ("cost",), "recurso")
    data = _objeto(data, "data")
    try:
        with _banco(escrita=True) as db:
            return _post(db, recurso, data)
    except _PreRequisito as exc:
        with _banco(escrita=True) as db:
            episodio = data.get("episodio")
            _evento(db, f"{recurso}.recusado", str(exc), episodio if isinstance(episodio, str) else None,
                    {"action": data.get("action", data.get("acao"))})
        raise
    except (OSError, UnicodeError, sqlite3.Error, OverflowError) as exc:
        raise ErroFluxo(f"não foi possível atualizar {recurso}: {exc}") from exc


def cli(argv=None):
    """Uso: python -m motor.studio_os get|post RECURSO [OBJETO_JSON]."""
    parser = argparse.ArgumentParser(prog="fv studio")
    parser.add_argument("metodo", choices=("get", "post"))
    parser.add_argument("recurso", choices=RECURSOS + ("cost",))
    parser.add_argument("json", nargs="?", default="{}", help="objeto JSON ou - para ler stdin")
    args = parser.parse_args(argv)
    try:
        dados = json.loads(sys.stdin.read() if args.json == "-" else args.json)
        resultado = (get if args.metodo == "get" else post)(args.recurso, dados)
        print(_json(resultado))
        return 0
    except (ValueError, ErroFluxo) as exc:
        print(_json({"erro": str(exc)}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(cli())

