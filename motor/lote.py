"""Sessões locais persistentes. O tamanho em disco é o offset confirmado."""
import re
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath, PureWindowsPath

from .util import RAIZ, gravar_json, ler_json

MIB = 1024 ** 2
CHUNK = 8 * MIB
MAX_BYTES = 10 * 1024 ** 3
MAX_FILES = 1000
TIPOS = {ext: tipo for tipo, exts in {
    "imagem": "jpg jpeg png webp heic", "video": "mp4 mov mkv webm", "audio": "wav mp3 m4a",
    "documento": "pdf", "zip": "zip"}.items() for ext in exts.split()}
LOCK = threading.RLock()
FILA = ThreadPoolExecutor(max_workers=1, thread_name_prefix="preparar-material")
ATIVOS = set()


def nome_seguro(nome):
    if not isinstance(nome, str) or not nome or len(nome) > 512:
        raise ValueError("Nome de arquivo inválido.")
    nome = nome.replace("\\", "/")
    if any(p in ("", ".", "..") or PureWindowsPath(p).is_reserved() or
           re.search(r'[<>:"|?*\x00-\x1f]', p) or p.endswith((" ", ".")) for p in nome.split("/")):
        raise ValueError("Caminho de arquivo inválido.")
    return nome


def tipo_de(nome):
    p = PurePosixPath(nome)
    if p.name.lower() in ("manifesto.csv", "manifesto.json"):
        return "manifesto"
    tipo = TIPOS.get(p.suffix.lower()[1:])
    if not tipo:
        raise ValueError(f"Formato não aceito: {nome}")
    return tipo


def validar(lista):
    if not isinstance(lista, list) or not 1 <= len(lista) <= MAX_FILES:
        raise ValueError("Divida o lote em até 1.000 arquivos.")
    nomes, total = set(), 0
    for a in lista:
        if not isinstance(a, dict):
            raise ValueError("Arquivo inválido.")
        nome = a["nome"] = nome_seguro(a.get("nome"))
        tipo = tipo_de(nome)
        n = a.get("tamanho")
        limite = {"imagem": 25 * MIB, "video": 2048 * MIB, "manifesto": 4 * MIB}.get(tipo, MAX_BYTES)
        if type(n) is not int or not 0 < n <= limite:
            raise ValueError(f"Tamanho fora do limite: {nome}")
        if nome.casefold() in nomes:
            raise ValueError(f"Caminho repetido: {nome}")
        nomes.add(nome.casefold())
        total += n
    if total > MAX_BYTES:
        raise ValueError("Divida o lote em até 10 GB.")


def destino(tipo, nome):
    if tipo not in ("episodio", "canal") or "/" in nome_seguro(nome):
        raise ValueError("Destino inválido.")
    base = RAIZ / ("episodios" if tipo == "episodio" else "bibliotecas")
    pasta = (base / nome).resolve()
    if pasta.parent != base.resolve():
        raise ValueError("Destino inválido.")
    registro = pasta / "episodio.json" if tipo == "episodio" else RAIZ / "perfis" / f"{nome}.json"
    if not registro.is_file():
        raise ValueError("Reserve o episódio ou crie o canal primeiro.")
    return pasta


def criar(dados):
    tipo, nome = dados.get("tipo", "episodio"), dados.get("destino")
    destino(tipo, nome)
    lista = dados.get("arquivos")
    validar(lista)
    arquivos = [{"nome": a["nome"], "tamanho": a["tamanho"], "referencia": a.get("referencia") is True}
                for a in lista]
    uid = uuid.uuid4().hex
    estado = dict(id=uid, tipo=tipo, destino=nome, arquivos=arquivos, status="enviando", feitos=0, total=len(lista))
    pasta = RAIZ / "studio_dados" / "lotes" / uid
    gravar_json(pasta / "estado.json", estado)
    return estado


def sessao(uid):
    if not re.fullmatch(r"[0-9a-f]{32}", uid):
        raise ValueError("Identificador de lote inválido.")
    pasta = RAIZ / "studio_dados" / "lotes" / uid
    if not (pasta / "estado.json").exists():
        raise FileNotFoundError("Lote não encontrado.")
    return pasta, ler_json(pasta / "estado.json")


def recebido(pasta, i):
    arq = pasta / f"{i}.part"
    return arq.stat().st_size if arq.exists() else 0


def estado(uid):
    with LOCK:
        pasta, e = sessao(uid)
        if e["status"] == "processando" and uid not in ATIVOS:
            agendar(pasta, e)
        e["offsets"] = [a["tamanho"] if e["status"] == "pronto" else recebido(pasta, i)
                        for i, a in enumerate(e["arquivos"])]
        return e


def parte(uid, i, offset, dados):
    with LOCK:
        pasta, e = sessao(uid)
        if e["status"] != "enviando" or not 0 <= i < len(e["arquivos"]):
            raise ValueError("Lote fechado ou índice inválido.")
        atual = recebido(pasta, i)
        if atual != offset:
            return {"offset": atual}
        if not 0 < len(dados) <= CHUNK or atual + len(dados) > e["arquivos"][i]["tamanho"]:
            raise ValueError("Parte excede o tamanho declarado.")
        with (pasta / f"{i}.part").open("ab") as f:
            f.write(dados)
        return {"offset": atual + len(dados)}


def agendar(pasta, e):
    from .lote_catalogo import processar

    def atualizar(**campos):
        with LOCK:
            e.update(campos)
            gravar_json(pasta / "estado.json", e)

    def executar():
        try:
            processar(pasta, e, atualizar)
            atualizar(status="pronto")
            for i in range(len(e["arquivos"])):
                (pasta / f"{i}.part").unlink(missing_ok=True)
        except Exception as exc:
            atualizar(status="erro", erro=str(exc))
        finally:
            with LOCK:
                ATIVOS.discard(e["id"])

    atualizar(status="processando", etapa="Preparando material", erro=None)
    ATIVOS.add(e["id"])
    FILA.submit(executar)


def concluir(uid):
    with LOCK:
        pasta, e = sessao(uid)
        if e["status"] != "pronto" and uid not in ATIVOS:
            if any(recebido(pasta, i) != a["tamanho"] for i, a in enumerate(e["arquivos"])):
                raise ValueError("O envio ainda está incompleto.")
            agendar(pasta, e)
        return dict(e)
