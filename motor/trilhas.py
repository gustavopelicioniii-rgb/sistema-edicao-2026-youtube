"""Catálogo local, seleção por canal e edição da faixa na timeline.

O catálogo guarda declarações por arquivo em trilhas/<clima>/_licenca.json.
Os nomes gerados e a mídia copiada para o episódio são estáveis entre renders.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import threading
import uuid
from array import array
from pathlib import Path
from statistics import median
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit

from .episodio import Episodio, carregar_perfil
from .util import EPISODIOS, PERFIS, RAIZ, ErroFluxo, exigir, gravar_json, ler_json, log

CLIMAS = ("tensa", "épica", "calma", "alegre", "misteriosa", "emocional", "corporativa", "documental")
ORIGENS = ("Mixkit", "YouTube Audio Library", "Pixabay Music", "Comprada", "Minha")
LIMITE_BYTES = 100 * 1024**2
_EXT = {".mp3": "mp3", ".wav": "wav", ".m4a": "mov", ".flac": "flac"}
_LEGADO = {**_EXT, ".ogg": "ogg"}
_NOME = re.compile(r"[A-Za-z0-9_-]{1,80}")
_ID = re.compile(r"[0-9a-f]{24}")
_CATALOGO = "_licenca.json"
_TRAVA = threading.RLock()
_ROTULO = {"video": "Uma música por vídeo", "paragrafos": "Trocar em parágrafos longos"}
_MIN_PARAGRAFO = 35
_MIN_AUDIO = 0.1


def clima(valor, *, estrito=False) -> str | None:
    if isinstance(valor, str):
        valor = valor.strip().casefold()
        if valor == "epica":
            valor = "épica"
        if valor in CLIMAS:
            return valor
    if estrito and valor not in (None, ""):
        raise ErroFluxo("Escolha um clima da lista.")
    return None


def _texto(valor, maximo, campo) -> str | None:
    if valor in (None, ""):
        return None
    if not isinstance(valor, str) or len(valor.strip()) > maximo or any(ord(c) < 32 for c in valor):
        raise ErroFluxo(f"{campo} inválido.")
    return valor.strip() or None


def _site(valor) -> str | None:
    valor = _texto(valor, 600, "Link da origem")
    if valor:
        try:
            url = urlsplit(valor)
            if url.scheme not in ("http", "https") or not url.hostname or url.username or url.password:
                raise ValueError
        except ValueError as exc:
            raise ErroFluxo("Informe um link de origem HTTP ou HTTPS.") from exc
    return valor


def _nome(valor, campo) -> str:
    if not isinstance(valor, str) or not _NOME.fullmatch(valor) or valor.startswith("_"):
        raise ErroFluxo(f"{campo} inválido.")
    return valor


def _id(valor) -> str:
    if not isinstance(valor, str) or not _ID.fullmatch(valor):
        raise ErroFluxo("Trilha inválida.")
    return valor


def _decisao(valor, campo) -> bool | None:
    if valor is None or isinstance(valor, bool):
        return valor
    raise ErroFluxo(f"{campo} deve ser sim, não ou desconhecido.")


def _numero(valor, minimo, maximo, campo) -> float:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not minimo <= valor <= maximo:
        raise ErroFluxo(f"{campo} deve estar entre {minimo} e {maximo}.")
    return valor


def _obj(valor) -> dict:
    return valor if isinstance(valor, dict) else {}


def _raiz() -> Path:
    pasta = RAIZ / "trilhas"
    if pasta.resolve() != pasta:
        raise ErroFluxo("A biblioteca de trilhas deve ficar na pasta local do estúdio.")
    return pasta


def _catalogo(pasta: Path) -> dict:
    return _obj(ler_json(pasta / _CATALOGO, {}))


def _entrada_audio(caminho: Path, ext: str) -> list[str]:
    opts = ["-protocol_whitelist", "file,pipe", "-f", _LEGADO[ext]]
    if ext == ".m4a":
        opts += ["-enable_drefs", "0"]
    return [*opts, "-i", str(caminho)]


def _rodar_audio(comando, segundos):
    try:
        return subprocess.run(comando, capture_output=True, check=True, timeout=segundos).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        raise ErroFluxo("Não foi possível ler ou processar o áudio local.") from exc


def _medir_duracao(caminho: Path, ext: str) -> float:
    dados = _rodar_audio([exigir("ffprobe"), "-v", "error", "-show_entries", "format=duration:stream=codec_type",
                          "-of", "json", *_entrada_audio(caminho, ext)], 25)
    info = json.loads(dados)
    try:
        segundos = float(info["format"]["duration"])
        if not math.isfinite(segundos) or segundos < _MIN_AUDIO:
            raise ValueError
        if not any(s.get("codec_type") == "audio" for s in info["streams"]):
            raise ValueError
    except (KeyError, TypeError, ValueError) as exc:
        raise ErroFluxo("O arquivo precisa ter uma faixa de áudio com duração válida.") from exc
    return round(segundos, 3)


def _bpm(pcm: bytes) -> int | None:
    """Estimativa pelo intervalo entre ataques de energia. Sons sem pulso retornam None."""
    audio = array("h")
    audio.frombytes(pcm[:len(pcm) // 2 * 2])
    if sys.byteorder == "big":
        audio.byteswap()
    passo = 160  # 20 ms a 8 kHz
    energia = [math.log1p(sum(v * v for v in audio[i:i + passo]) / passo)
               for i in range(0, len(audio) - passo + 1, passo)]
    if len(energia) < 250:
        return None
    ataques = [max(0, b - a) for a, b in zip(energia, energia[1:])]
    maximo = max(ataques)
    if maximo < 0.25:
        return None
    limiar = max(0.15, maximo * 0.18, median(ataques) * 3)
    batidas = [i for i in range(1, len(ataques) - 1)
               if ataques[i] >= limiar and ataques[i] > ataques[i - 1] and ataques[i] >= ataques[i + 1]]
    intervalos = [b - a for a, b in zip(batidas, batidas[1:]) if b - a >= 10]
    if len(intervalos) < 5:
        return None
    periodo = median(intervalos)
    regulares = [p for p in intervalos if abs(p - periodo) <= max(2, periodo * .08)]
    if len(regulares) < .65 * len(intervalos):
        return None
    estimado = 3000 / median(regulares)
    while estimado < 60:
        estimado *= 2
    while estimado > 190:
        estimado /= 2
    return round(estimado)


def _verificar_audio(caminho: Path, ext: str) -> tuple[float, int | None]:
    duracao = _medir_duracao(caminho, ext)
    pcm = _rodar_audio([exigir("ffmpeg"), "-nostdin", "-v", "error", *_entrada_audio(caminho, ext),
                        "-map", "0:a:0", "-t", "90", "-ac", "1", "-ar", "8000", "-f", "s16le", "pipe:1"], 35)
    if not pcm:
        raise ErroFluxo("O áudio não pôde ser decodificado.")
    return duracao, _bpm(pcm)


def importar(caminho: Path | str, metadados: dict) -> dict:
    """Importa um arquivo local já recebido pelo servidor. A origem é declarada pelo operador."""
    dados = _obj(metadados)
    origem = _texto(dados.get("origem"), 100, "Origem")
    licenca = _texto(dados.get("licenca"), 260, "Licença")
    estilo = clima(dados.get("clima"), estrito=True)
    if not origem or not licenca or not estilo:
        raise ErroFluxo("Preencha origem, licença e clima.")
    nome = _texto(dados.get("arquivo"), 180, "Nome do arquivo")
    if not nome or "/" in nome or chr(92) in nome:
        raise ErroFluxo("Informe apenas o nome original do arquivo de áudio.")
    ext = Path(nome).suffix.lower()
    if ext not in _EXT:
        raise ErroFluxo("Selecione áudio MP3, WAV, M4A ou FLAC.")
    energia = _numero(dados.get("energia"), 1, 5, "Energia")
    if int(energia) != energia:
        raise ErroFluxo("A energia deve ser um número inteiro de 1 a 5.")
    item = {"titulo": _texto(dados.get("titulo"), 150, "Título") or Path(nome).stem[:150],
            "origem": origem, "licenca": licenca, "clima": estilo, "energia": int(energia),
            "uso_comercial": _decisao(dados.get("uso_comercial"), "Uso comercial"),
            "atribuir": _decisao(dados.get("atribuir"), "Atribuição"),
            "autor": _texto(dados.get("autor"), 150, "Autor"), "site": _site(dados.get("site")),
            "credito": _texto(dados.get("credito"), 450, "Texto de atribuição"), "nome_original": nome}
    caminho = Path(caminho).resolve()
    if not caminho.is_file() or not 0 < caminho.stat().st_size <= LIMITE_BYTES:
        raise ErroFluxo("Selecione um arquivo de áudio de até 100 MB.")
    identificador = uuid.uuid4().hex[:24]
    pasta = _raiz() / estilo
    if pasta.resolve() != pasta:
        raise ErroFluxo("A pasta de destino deve ficar dentro da biblioteca local.")
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / (identificador + ext)
    temporario = pasta / (identificador + ".part")
    try:
        with caminho.open("rb") as fonte, temporario.open("xb") as copia:
            total = 0
            while bloco := fonte.read(1024**2):
                total += len(bloco)
                if total > LIMITE_BYTES:
                    raise ErroFluxo("Selecione um arquivo de áudio de até 100 MB.")
                copia.write(bloco)
        segundos, bpm = _verificar_audio(temporario, ext)
        item.update(id=identificador, duracao_s=segundos, bpm=bpm)
        with _TRAVA:
            catalogo = _catalogo(pasta)
            faixas = dict(_obj(catalogo.get("faixas")))
            faixas[destino.name] = item
            temporario.replace(destino)
            try:
                gravar_json(pasta / _CATALOGO, {**catalogo, "faixas": faixas})
            except (OSError, ValueError):
                destino.unlink(missing_ok=True)
                raise
    finally:
        temporario.unlink(missing_ok=True)
    return {"ok": True, "item": _publica(item, monetizado=True)}


def _id_local(caminho: Path) -> str:
    chave = caminho.relative_to(RAIZ).as_posix() if caminho.is_relative_to(RAIZ) else str(caminho)
    return hashlib.sha256(os.path.normcase(chave).encode()).hexdigest()[:24]


def _metadados(caminho: Path, raiz: Path) -> dict:
    pasta = caminho.parent
    dados = {}
    while pasta.is_relative_to(raiz):
        try:
            cat = _catalogo(pasta)
        except (OSError, ValueError):
            # Um catálogo ilegível não autoriza comercialmente as faixas.
            break
        if cat:
            dados = {k: v for k, v in cat.items() if k != "faixas"}
            dados.update(_obj(_obj(cat.get("faixas")).get(caminho.name)))
            if dados:
                break
        if pasta == raiz:
            break
        pasta = pasta.parent
    id_salvo = dados.get("id")
    if not isinstance(id_salvo, str) or not _ID.fullmatch(id_salvo) or caminho.stem != id_salvo:
        id_salvo = _id_local(caminho)
    pasta_clima = clima(caminho.parent.name)
    return {**dados, "id": id_salvo, "caminho": caminho, "clima": clima(dados.get("clima")) or pasta_clima,
            "titulo": dados.get("titulo") or caminho.stem, "nome_original": dados.get("nome_original") or caminho.name}


def _listar(raizes: list[Path]) -> list[dict]:
    vistos = set()
    itens = []
    for raiz in raizes:
        if not raiz.is_dir():
            continue
        for arq in sorted(raiz.rglob("*")):
            if arq.suffix.lower() not in _LEGADO or not arq.is_file():
                continue
            caminho = arq.resolve()
            if caminho == arq and caminho not in vistos and caminho.is_relative_to(raiz):
                vistos.add(caminho)
                itens.append(_metadados(caminho, raiz))
    return itens


def _publica(item: dict, monetizado: bool) -> dict:
    campos = ("id", "titulo", "nome_original", "origem", "site", "licenca", "clima", "energia", "bpm",
              "duracao_s", "autor", "credito")
    dados = {campo: item.get(campo) for campo in campos}
    declarado = item.get("uso_comercial")
    dados.update(uso_comercial=declarado if isinstance(declarado, bool) else None,
                 atribuir=item.get("atribuir") is True, apta=not monetizado or declarado is True,
                 previa_url=f"/api/trilhas/previa/{item['id']}")
    return dados


def _raizes(perfil: dict | None = None) -> list[Path]:
    from .banco import pastas_da_lista

    configuradas = (perfil or {}).get("estudio", {}).get("trilhas") or []
    return list(dict.fromkeys([*pastas_da_lista(configuradas), _raiz()]))


def _encontrar(itens: list[dict], identificador: str) -> dict:
    faixa = next((item for item in itens if item["id"] == identificador), None)
    if faixa is None:
        raise ErroFluxo("A trilha não está na biblioteca.")
    return faixa


def previa(identificador: str) -> Path:
    """Gera sob demanda uma prévia MP3 local, limitada a 15 segundos."""
    from .util import hash_curto

    identificador = _id(identificador)
    pasta = RAIZ / "studio_dados" / "trilhas-previas"
    if pasta.resolve() != pasta:
        raise ErroFluxo("A pasta de prévias deve ficar dentro do estúdio.")
    # As pastas extras cadastradas nos perfis continuam acessíveis por ID.
    raizes = _raizes()
    for caminho in sorted(PERFIS.glob("*.json")):
        if not caminho.name.startswith("_"):
            raizes.extend(_raizes(_obj(ler_json(caminho))))
    faixa = _encontrar(_listar(list(dict.fromkeys(raizes))), identificador)
    arq = faixa["caminho"]
    st = arq.stat()
    nome = f"{identificador}-{hash_curto([st.st_size, st.st_mtime_ns])}.mp3"
    destino = pasta / nome
    if destino.is_file() and destino.stat().st_size:
        return destino
    pasta.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=pasta, suffix=".mp3", delete=False) as fp:
        temp = Path(fp.name)
    try:
        _rodar_audio([exigir("ffmpeg"), "-nostdin", "-v", "error", "-y", *_entrada_audio(arq, arq.suffix.lower()),
                       "-map", "0:a:0", "-t", "15", "-vn", "-c:a", "libmp3lame", "-b:a", "96k", str(temp)], 35)
        temp.replace(destino)
    finally:
        temp.unlink(missing_ok=True)
    return destino


def _preferencias(perfil: dict) -> dict:
    dados = _obj(perfil.get("estudio", {}).get("trilha"))
    climas = dados.get("climas")
    return {"climas": list(dict.fromkeys(c for v in climas if (c := clima(v)))) if isinstance(climas, list) else [],
            "modo": "paragrafos" if dados.get("modo") == "paragrafos" else "video"}


def _config_publica(perfil: dict) -> dict:
    audio = perfil["audio"]
    return {**_preferencias(perfil), "volume_db": audio["trilha_db"],
            "ducking_intensidade": audio["ducking_intensidade"],
            "monetizado": perfil["estudio"].get("monetizado", True)}


def configurar_perfil(perfil: str, dados: dict) -> dict:
    nome = _nome(perfil, "Perfil")
    caminho = PERFIS / f"{nome}.json"
    lista = dados.get("climas")
    if not isinstance(lista, list) or len(lista) > len(CLIMAS):
        raise ErroFluxo("Informe os climas preferidos em uma lista.")
    climas = list(dict.fromkeys(clima(item, estrito=True) for item in lista))
    if None in climas:
        raise ErroFluxo("Escolha os climas na lista.")
    modo = dados.get("modo")
    if not isinstance(modo, str) or modo not in _ROTULO:
        raise ErroFluxo("Escolha o modo de troca de trilha.")
    volume = _numero(dados.get("volume_db"), -26, -12, "Volume")
    intensidade = _numero(dados.get("ducking_intensidade"), 1, 20, "Intensidade do ducking")
    with _TRAVA:
        carregar_perfil(nome)
        if caminho.resolve() != caminho:
            raise ErroFluxo("O perfil precisa estar na pasta local do estúdio.")
        original = ler_json(caminho)
        estudio = original.setdefault("estudio", {})
        audio = original.setdefault("audio", {})
        estudio["trilha"] = {**_obj(estudio.get("trilha")), "climas": climas, "modo": modo}
        audio.update(trilha_db=volume, ducking_intensidade=intensidade, ducking=intensidade > 1)
        gravar_json(caminho, original)
    return _config_publica(carregar_perfil(nome))


def _legadas(ep: Episodio) -> list[dict]:
    registro = ler_json(ep.trabalho / "trilhas.json", [])
    metadados = {i.get("arquivo"): i for i in registro if isinstance(i, dict)} if isinstance(registro, list) else {}
    itens = _listar([ep.musicas_dir])
    for item in itens:
        dados = _obj(metadados.get(item["caminho"].name))
        for campo in ("origem", "site", "licenca", "uso_comercial", "atribuir", "autor", "credito", "clima"):
            if item.get(campo) is None and campo in dados:
                item[campo] = dados[campo]
    return [item for item in itens if not item["caminho"].name.startswith("trilha-")]


def _duracao(faixa: dict) -> float:
    valor = faixa.get("duracao_s")
    if (isinstance(valor, (int, float)) and not isinstance(valor, bool)
            and math.isfinite(valor) and valor >= _MIN_AUDIO):
        return valor
    arq = faixa["caminho"]
    valor = _medir_duracao(arq, arq.suffix.lower())
    faixa["duracao_s"] = valor
    return valor


def selecionar(ep: Episodio, perfil: dict, duracao_s: float | None = None, *,
               config: dict | None = None, maximo: int = 3) -> tuple[list[dict], str]:
    """Seleciona faixas locais sem adquirir mídia. A entrada explícita vence o automático."""
    conf = ep.config if config is None else config
    escolha = conf.get("trilha_id")
    exigido = clima(conf.get("trilha_clima"))
    pref = _preferencias(perfil)
    roteiro = _obj(ler_json(ep.pasta / "roteiro.json", {}))
    roteiro_clima = clima(roteiro.get("clima"))
    monetizado = perfil["estudio"].get("monetizado", True)
    if escolha:
        item = _encontrar(_listar(_raizes(perfil)), _id(escolha))
        if monetizado and item.get("uso_comercial") is not True:
            raise ErroFluxo("Esta trilha não tem uso comercial confirmado para o canal.")
        _duracao(item)
        return [item], "escolhida para o vídeo"

    climas = [exigido] if exigido else pref["climas"]
    fontes = _listar(_raizes(perfil))
    legadas = _legadas(ep)
    if not climas and not roteiro_clima and legadas:
        fontes = legadas + fontes
    elif not fontes:
        fontes = legadas
    fontes = [faixa for faixa in fontes if not monetizado or faixa.get("uso_comercial") is True]
    if climas:
        fontes = [faixa for faixa in fontes if faixa["clima"] in climas]
    if not fontes:
        motivo = "sem faixa elegível para " + ", ".join(climas) if climas else "sem faixa elegível na biblioteca"
        return [], motivo

    prioritario = roteiro_clima if roteiro_clima and (not climas or roteiro_clima in climas) else None
    ordem = list(dict.fromkeys([c for c in [prioritario, *climas] if c]))
    fontes.sort(key=lambda f: ordem.index(f["clima"]) if f["clima"] in ordem else len(ordem))
    grupo = fontes[0]["clima"]
    if grupo in ordem:
        fontes = [f for f in fontes if f["clima"] == grupo]
    else:
        # Dentro do mesmo clima, evita juntar faixas de estilos distintos por acaso.
        ordem_dia = hashlib.sha256(ep.nome.encode()).hexdigest()
        grupo = sorted({f["clima"] or "" for f in fontes})[int(ordem_dia[:8], 16) % len({f["clima"] for f in fontes})]
        fontes = [f for f in fontes if (f["clima"] or "") == grupo]

    medidos = []
    for faixa in fontes:
        try:
            _duracao(faixa)
            medidos.append(faixa)
        except ErroFluxo:
            log(f"[trilha] áudio ignorado, duração indisponível: {faixa['caminho'].name}")
    alvo = duracao_s or 0
    medidos.sort(key=lambda f: (0 if f["duracao_s"] >= alvo else 1,
                               abs(f["duracao_s"] - alvo) if alvo else 0,
                               hashlib.sha256(f"{ep.nome}:{f['id']}".encode()).hexdigest()))
    motivo = f"clima {grupo}" if grupo else "biblioteca local"
    if exigido:
        motivo += " definido para o vídeo"
    elif grupo == roteiro_clima and roteiro_clima:
        motivo += " pelo tom do roteiro"
    elif grupo in pref["climas"]:
        motivo += " entre as preferências do canal"
    if medidos and alvo and medidos[0]["duracao_s"] >= alvo:
        motivo += ", cobre a duração do vídeo"
    return medidos[:maximo], motivo


def _copiar(ep: Episodio, faixa: dict) -> dict:
    origem = faixa["caminho"]
    if ep.musicas_dir.resolve() != ep.pasta.resolve() / "musicas":
        raise ErroFluxo("A pasta de músicas deve ficar dentro do episódio.")
    ep.musicas_dir.mkdir(parents=True, exist_ok=True)
    if origem.parent == ep.musicas_dir:
        destino = origem
    else:
        carimbo = hashlib.sha256(f"{origem.stat().st_mtime_ns}:{origem.stat().st_size}".encode()).hexdigest()[:8]
        destino = ep.musicas_dir / f"trilha-{faixa['id']}-{carimbo}{origem.suffix.lower()}"
        if not destino.exists():
            with NamedTemporaryFile(dir=ep.musicas_dir, suffix=".part", delete=False) as fp:
                tmp = Path(fp.name)
            try:
                shutil.copy2(origem, tmp)
                tmp.replace(destino)
            finally:
                tmp.unlink(missing_ok=True)
    dados = _publica(faixa, monetizado=False)
    dados.pop("previa_url")
    dados.pop("apta")
    return {**dados, "arquivo": destino.relative_to(ep.pasta).as_posix()}


def preparar(ep: Episodio, perfil: dict, maximo: int = 3) -> list[dict]:
    """Compatibilidade com a etapa de mídia. A timeline confirma a seleção final."""
    with _TRAVA:
        anterior = ler_json(ep.trabalho / "trilhas.json", [])
        dur = _medir_duracao(ep.narracao, ".wav") + perfil["ritmo"]["respiro_final_s"] if ep.narracao.is_file() else None
        faixas, motivo = selecionar(ep, perfil, dur, maximo=maximo)
        registros = [_copiar(ep, faixa) for faixa in faixas]
        # Preserva a proveniência das cópias antigas em episódios que ainda as usam.
        existentes = {item["arquivo"]: item for item in anterior if isinstance(item, dict) and "arquivo" in item}
        existentes.update({Path(item["arquivo"]).name: {**item, "arquivo": Path(item["arquivo"]).name} for item in registros})
        gravar_json(ep.trabalho / "trilhas.json", list(existentes.values()))
        log(f"[trilha] {motivo}" + (": " + ", ".join(f["titulo"] for f in registros) if registros else ""))
        return [{**item, "arquivo": Path(item["arquivo"]).name} for item in registros]


def _janelas(duracao_s: float, inicios: list[float], modo: str):
    cortes = [0.0]
    if modo == "paragrafos":
        for segundo in sorted(set(inicios)):
            if segundo - cortes[-1] >= _MIN_PARAGRAFO and duracao_s - segundo >= _MIN_PARAGRAFO:
                cortes.append(segundo)
    return list(zip(cortes, [*cortes[1:], duracao_s]))


def _blocos(faixas: list[dict], duracao_s: float, inicios, modo, audio: dict) -> list[dict]:
    if not faixas or duracao_s < .001:
        return []
    fade = max(0, float(audio["fade_trilha_s"]))
    blocos = []
    k = 0
    for inicio, limite in _janelas(duracao_s, inicios, modo):
        pulso = inicio
        while pulso < limite - .001:
            faixa = faixas[k % len(faixas)]
            tamanho = min(faixa["duracao_s"], limite - pulso)
            sobreposicao = 0
            if blocos:
                duracao_anterior = blocos[-1]["fim"] - blocos[-1]["inicio"]
                sobreposicao = round(min(fade, tamanho / 3, duracao_anterior / 3), 3)
            comeco = round(pulso - sobreposicao, 3)
            fim = round(min(limite, comeco + faixa["duracao_s"]), 3)
            tamanho = fim - comeco
            if blocos:
                blocos[-1]["fade_out_s"] = sobreposicao
            blocos.append({"arquivo": faixa["arquivo"], "trilha_id": faixa["id"], "titulo": faixa["titulo"],
                           "inicio": comeco, "fim": fim, "entrada": 0.0, "volume_db": audio["trilha_db"],
                           "ducking": audio["ducking"], "fade_s": fade,
                           "fade_in_s": sobreposicao if len(blocos) else round(min(fade, tamanho / 3), 3),
                           "fade_out_s": round(min(fade, tamanho / 3), 3),
                           "credito": credito_faixa(faixa)})
            pulso = fim
            k += 1
    return blocos


def compor(ep: Episodio, perfil: dict, duracao_s: float, inicios=(), *, config=None) -> dict:
    if not isinstance(duracao_s, (int, float)) or not math.isfinite(duracao_s) or duracao_s < 0:
        raise ErroFluxo("A duração da timeline é inválida.")
    with _TRAVA:
        modo = _preferencias(perfil)["modo"]
        conf = ep.config if config is None else config
        maximo = 1 if conf.get("trilha_id") else (3 if modo == "paragrafos" else 2)
        faixas, motivo = selecionar(ep, perfil, duracao_s, config=conf, maximo=maximo)
        registros = [_copiar(ep, faixa) for faixa in faixas]
        audio = perfil["audio"]
        blocos = _blocos(registros, duracao_s, inicios, modo, audio)
        nomes = list(dict.fromkeys(b["titulo"] for b in blocos))
        if nomes:
            log(f"[trilha] {motivo}: {', '.join(nomes)}")
        else:
            log(f"[trilha] {motivo} (mixagem sem música)")
        return {"trilha": blocos, "audio_trilha": {"modo": modo, "ducking_intensidade": audio["ducking_intensidade"],
                                                  "motivo": motivo}}


def credito_faixa(faixa: dict) -> dict | None:
    if faixa.get("atribuir") is not True:
        return None
    return {k: faixa.get(k) for k in ("id", "titulo", "autor", "origem", "site", "licenca", "credito")}


def creditos_timeline(timeline: dict) -> list[dict]:
    vistos = set()
    creditos = []
    for faixa in timeline.get("trilha", []):
        item = _obj(faixa.get("credito"))
        chave = item.get("id") or faixa.get("arquivo")
        if item and chave not in vistos:
            vistos.add(chave)
            creditos.append(item)
    return creditos


def _episodio(nome: str) -> Episodio:
    nome = _nome(nome, "Episódio")
    pasta = EPISODIOS / nome
    if pasta.resolve() != pasta:
        raise ErroFluxo("Episódio fora da pasta do estúdio.")
    return Episodio.abrir(str(pasta))


def _inicios_timeline(timeline: dict) -> list[float]:
    paragrafos = {}
    for item in timeline.get("video", []):
        numero = item.get("paragrafo")
        if numero is not None:
            paragrafos.setdefault(numero, item["inicio"])
    return list(paragrafos.values())


def aplicar(nome: str, dados: dict) -> dict:
    if "trilha_id" not in dados and "trilha_clima" not in dados:
        raise ErroFluxo("Informe uma trilha ou um clima para o episódio.")
    ep = _episodio(nome)
    with _TRAVA:
        anterior = ep.config
        nova = dict(anterior)
        if "trilha_id" in dados:
            valor = dados["trilha_id"]
            nova["trilha_id"] = _id(valor) if valor is not None else None
        if "trilha_clima" in dados:
            nova["trilha_clima"] = clima(dados["trilha_clima"], estrito=True)
        perfil = ep.perfil()
        tl = ler_json(ep.timeline) if ep.timeline.is_file() else None
        if tl is None:
            selecionar(ep, perfil, config=nova)
            nova_timeline = None
        else:
            nova_timeline = {**tl, **compor(ep, perfil, tl["duracao"], _inicios_timeline(tl), config=nova)}
        alterou = nova_timeline is not None and nova_timeline != tl
        arquivo = ep.pasta / "episodio.json"
        if nova != anterior:
            gravar_json(arquivo, nova)
        if alterou:
            try:
                gravar_json(ep.timeline, nova_timeline)
            except (OSError, ValueError):
                if nova != anterior:
                    gravar_json(arquivo, anterior)
                raise
        return {"episodio": ep.nome, "trilha_id": nova.get("trilha_id"), "trilha_clima": nova.get("trilha_clima"),
                "trilha": nova_timeline["trilha"] if nova_timeline else [], "reexportar": alterou}


def get(params=None) -> dict:
    if params is not None and not isinstance(params, dict):
        raise ErroFluxo("Informe os filtros em um objeto JSON.")
    dados = {} if params is None else params
    estilo = clima(dados.get("clima"), estrito=True)
    nome = dados.get("episodio")
    ep = _episodio(nome) if nome else None
    perfil_nome = dados.get("perfil")
    perfil = ep.perfil() if ep else (carregar_perfil(_nome(perfil_nome, "Perfil")) if perfil_nome else None)
    itens = _listar(_raizes(perfil))
    monetizado = not perfil or perfil["estudio"].get("monetizado", True)
    resultado = {"ok": True, "items": [_publica(i, monetizado) for i in itens if not estilo or i["clima"] == estilo],
                 "climas": list(CLIMAS), "origens": list(ORIGENS), "limite_bytes": LIMITE_BYTES}
    resultado["items"].sort(key=lambda i: str(i["titulo"]).casefold())
    if perfil:
        resultado["perfil"] = _config_publica(perfil)
    if ep:
        config = ep.config
        tl = ler_json(ep.timeline, {})
        resultado["episodio"] = {"nome": ep.nome, "trilha_id": config.get("trilha_id"),
                                  "trilha_clima": config.get("trilha_clima"), "trilha": tl.get("trilha", [])}
    return resultado


def post(dados: dict) -> dict:
    if not isinstance(dados, dict):
        raise ErroFluxo("Informe os dados da trilha.")
    acao = dados.get("acao")
    if acao == "configurar_perfil":
        return {"ok": True, "perfil": configurar_perfil(dados.get("perfil"), dados)}
    if acao == "aplicar":
        return {"ok": True, **aplicar(dados.get("episodio"), dados)}
    raise ErroFluxo("Ação de trilha inválida.")


def _cli(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Biblioteca local de trilhas")
    parser.add_argument("acao", choices=("listar", "importar", "configurar_perfil", "aplicar"))
    parser.add_argument("--json", default="{}")
    parser.add_argument("--arquivo", type=Path)
    args = parser.parse_args(argv)
    try:
        dados = json.loads(args.json)
        if args.acao == "listar":
            resultado = get(dados)
        elif args.acao == "importar":
            if args.arquivo is None:
                raise ErroFluxo("Informe --arquivo com o caminho do áudio local.")
            resultado = importar(args.arquivo, {"arquivo": args.arquivo.name, **dados})
        else:
            resultado = post({**dados, "acao": args.acao})
    except (ErroFluxo, OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(json.dumps(resultado, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli())
