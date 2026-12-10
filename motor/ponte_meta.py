"""Ponte Meta AI: usar o Muse (Meta AI) com a sua conta, sem automação do site e sem guardar login.

Como funciona:
1. No painel você pede uma imagem para uma cena (revisão de cenas) ou uma thumbnail. O estúdio monta o prompt (estilo
   do canal + o que a cena precisa mostrar, ou o texto da thumbnail), copia para a área de transferência e abre o
   Meta AI no seu navegador, onde você já está logado.
2. Você cola, gera e baixa a imagem normalmente.
3. A vigia do painel vê a imagem nova (na pasta vigiada ou em Downloads, criada DEPOIS do pedido) e a entrega ao
   pedido mais antigo que está esperando: na cena, ela vira a imagem da cena; na thumbnail, vira mais uma opção.

Regras de segurança: só pega imagens criadas depois do pedido e enquanto há pedido esperando; pedidos expiram em
30 min; o arquivo importado sai da pasta (vai para _importados/<episódio>/). Nada de login, cookie ou clique
automático no site.
"""
from __future__ import annotations

import hashlib
import re
import secrets
import time
from pathlib import Path

from .episodio import Episodio
from .util import EPISODIOS, RAIZ, ErroFluxo, gravar_json, ler_json, log

ARQ = RAIZ / "studio_dados" / "meta_pedidos.json"
META_URL = "https://www.meta.ai/"
EXPIRA_S = 30 * 60
EXT = {".jpg", ".jpeg", ".png", ".webp"}
LIMITE_MB = 25
ESPERA_ESTAVEL_S = 3


def _ler() -> dict:
    d = ler_json(ARQ, {})
    return {"pedidos": list(d.get("pedidos") or []), "vistos": list(d.get("vistos") or [])}


def _gravar(d: dict) -> None:
    ARQ.parent.mkdir(parents=True, exist_ok=True)
    d["vistos"] = d["vistos"][-500:]
    d["pedidos"] = [p for p in d["pedidos"] if p["status"] == "aguardando" or time.time() - p["criado"] < 86400][-200:]
    gravar_json(ARQ, d)


def _expirar(d: dict, agora: float) -> None:
    for p in d["pedidos"]:
        if p["status"] == "aguardando" and agora - p["criado"] > EXPIRA_S:
            p["status"] = "expirado"


# ------------------------------------------------------------------ prompts
def _estilo(perfil: dict) -> str:
    from .imagens_ia import ESTILO_PADRAO
    return ((((perfil.get("estudio") or {}).get("midia") or {}).get("ia") or {}).get("estilo")) or ESTILO_PADRAO


def prompt_cena(ep: Episodio, cena: str, descricao: str | None = None) -> str:
    from .revisao_cenas import _frase, _item, _palavras
    tl = ler_json(ep.timeline)
    item = _item(tl, cena)
    assunto = (descricao or item.get("busca") or _frase(_palavras(ep), item["inicio"], item["fim"])).strip().rstrip(".!?; ")
    if not assunto:
        raise ErroFluxo("a cena não tem busca nem frase: descreva a imagem")
    perfil = ep.perfil()
    formato = "vertical 9:16" if perfil.get("formato") == "vertical" else "horizontal 16:9"
    return f"Create a {formato} image: {assunto}. Style: {_estilo(perfil)}."


def _texto_thumb(ep: Episodio) -> str:
    pub = ler_json(ep.saida / "publicacao.json", {})
    rj = ler_json(ep.pasta / "roteiro.json", {})
    texto = ((rj.get("thumbnail") or {}).get("texto") or "").replace("*", "").strip()
    return texto or pub.get("titulo") or (rj.get("titulos") or [ep.config.get("titulo") or ep.nome])[0]


def prompt_thumbnail(ep: Episodio, texto: str | None = None, descricao: str | None = None) -> str:
    texto = " ".join((texto or _texto_thumb(ep)).split())[:60]
    if not texto:
        raise ErroFluxo("escreva o texto da thumbnail")
    perfil = ep.perfil()
    tema = (descricao or (ep.config.get("estudio") or {}).get("tema") or ep.config.get("titulo") or "").strip()
    cores = (perfil.get("identidade") or {}).get("cor_primaria") or "#ffd400"
    sobre = f" about: {tema.rstrip('.')}" if tema else ""
    return (f"Create a horizontal 16:9 YouTube thumbnail{sobre}. Big bold readable text that says exactly "
            f"\"{texto.upper()}\", high contrast, text color close to {cores}, one strong subject, dramatic lighting, "
            f"clean composition with the text on one side. Style: {_estilo(perfil)}. No other text, no watermark, no logo.")


# ------------------------------------------------------------------ pedidos
def pedir(ep: Episodio, alvo: str, cena: str | None = None, texto: str | None = None,
          descricao: str | None = None) -> dict:
    """alvo 'cena' (com o id da cena) ou 'thumbnail'. Devolve o pedido com o prompt para colar no Meta AI."""
    if alvo == "cena":
        if not cena:
            raise ErroFluxo("informe a cena")
        prompt = prompt_cena(ep, cena, descricao)
    elif alvo == "thumbnail":
        prompt = prompt_thumbnail(ep, texto, descricao)
    else:
        raise ErroFluxo("alvo inválido")
    d = _ler()
    agora = time.time()
    _expirar(d, agora)
    for p in d["pedidos"]:  # pedir de novo para a mesma cena substitui o pedido anterior
        if p["status"] == "aguardando" and p["episodio"] == ep.nome and p["alvo"] == alvo and p.get("cena") == cena:
            p["status"] = "substituido"
    pedido = {"id": secrets.token_hex(4), "episodio": ep.nome, "alvo": alvo, "cena": cena, "prompt": prompt,
              "criado": agora, "status": "aguardando"}
    d["pedidos"].append(pedido)
    _gravar(d)
    return {**pedido, "url": META_URL}


def cancelar(pedido_id: str) -> dict:
    d = _ler()
    p = next((x for x in d["pedidos"] if x["id"] == pedido_id), None)
    if not p:
        raise ErroFluxo("pedido não encontrado")
    if p["status"] == "aguardando":
        p["status"] = "cancelado"
    _gravar(d)
    return p


def pendentes(episodio: str | None = None) -> list[dict]:
    d = _ler()
    _expirar(d, time.time())
    return [p for p in d["pedidos"] if p["status"] == "aguardando" and (not episodio or p["episodio"] == episodio)]


def recentes(episodio: str) -> list[dict]:
    return [p for p in _ler()["pedidos"] if p["episodio"] == episodio][-20:]


# ------------------------------------------------------------------ chegada das imagens
def _pastas() -> list[Path]:
    from .ponte_flow import pasta_vigiada
    return [pasta_vigiada(), Path.home() / "Downloads"]


def candidatos(pastas: list[Path] | None, desde: float, vistos: set[str]) -> list[Path]:
    """Imagens criadas depois de `desde`, já com o download terminado e ainda não usadas."""
    out = []
    for pasta in pastas or _pastas():
        if not pasta.is_dir():
            continue
        for p in pasta.iterdir():
            if not p.is_file() or p.suffix.lower() not in EXT or p.name.startswith("."):
                continue
            st = p.stat()
            if st.st_mtime < desde or time.time() - st.st_mtime < ESPERA_ESTAVEL_S or str(p) in vistos:
                continue
            if st.st_size > LIMITE_MB * 1024 * 1024 or st.st_size == 0:
                continue
            out.append(p)
    return sorted(out, key=lambda p: p.stat().st_mtime)


def _entregar(pedido: dict, arquivo: Path) -> dict:
    from . import revisao_cenas
    ep = Episodio(EPISODIOS / pedido["episodio"])
    dados = arquivo.read_bytes()
    if pedido["alvo"] == "cena":
        item = revisao_cenas.usar_imagem(ep, pedido["cena"], dados, arquivo.name,
                                         {"provedor": "meta", "gerada_por_ia": True,
                                          "licenca": "gerada por IA (Meta AI / Muse)", "prompt": pedido["prompt"]})
        return {"cena": pedido["cena"], "fonte": item["fonte"]}
    return {"thumbnail": instalar_thumbnail(ep, dados, pedido["prompt"]).name}


def instalar_thumbnail(ep: Episodio, dados: bytes, prompt: str = "") -> Path:
    """Mais uma opção de thumbnail (1280×720, < 2 MB), registrada como gerada por IA."""
    import io
    from PIL import Image, ImageOps, UnidentifiedImageError
    try:
        img = Image.open(io.BytesIO(dados))
        img.load()
    except (UnidentifiedImageError, OSError) as e:
        raise ErroFluxo("não consegui abrir essa imagem") from e
    img = ImageOps.fit(img.convert("RGB"), (1280, 720))
    ep.saida.mkdir(parents=True, exist_ok=True)
    n = 1
    while (ep.saida / f"thumbnail_meta_{n}.jpg").exists():
        n += 1
    destino = ep.saida / f"thumbnail_meta_{n}.jpg"
    for q in (92, 85, 75):
        img.save(destino, "JPEG", quality=q, optimize=True)
        if destino.stat().st_size < 2 * 1024 * 1024:
            break
    registro = ler_json(ep.saida / "thumbnails.json", [])
    registro.append({"arquivo": destino.name, "origem": "meta", "prompt": prompt[:500]})
    gravar_json(ep.saida / "thumbnails.json", registro)
    return destino


def verificar(pastas: list[Path] | None = None, ocupado=lambda ep: False) -> list[dict]:
    """Chamado pela vigia do painel: entrega cada imagem nova ao pedido mais antigo que espera por ela."""
    from .ponte_flow import arquivar
    d = _ler()
    agora = time.time()
    _expirar(d, agora)
    esperando = sorted((p for p in d["pedidos"] if p["status"] == "aguardando"), key=lambda p: p["criado"])
    if not esperando:
        _gravar(d)
        return []
    vistos = set(d["vistos"])
    entregues = []
    for arquivo in candidatos(pastas, esperando[0]["criado"], vistos):
        pedido = next((p for p in esperando if p["status"] == "aguardando" and p["criado"] <= arquivo.stat().st_mtime
                       and not ocupado(p["episodio"])), None)
        if not pedido:
            continue
        d["vistos"].append(str(arquivo))
        vistos.add(str(arquivo))
        try:
            resultado = _entregar(pedido, arquivo)
        except ErroFluxo as erro:
            pedido.update(status="erro", erro=str(erro)[:300])
            log(f"[meta] {arquivo.name}: {erro}")
            continue
        pedido.update(status="importado", arquivo=arquivo.name, resultado=resultado,
                      hash=hashlib.sha1(arquivo.read_bytes()).hexdigest()[:12], importado=time.time())
        arquivar([arquivo], pedido["episodio"])
        log(f"[meta] {arquivo.name} -> {pedido['episodio']} {resultado}")
        entregues.append(pedido)
    _gravar(d)
    return entregues


def episodio_valido(nome: str) -> Episodio:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", nome or "") or not (EPISODIOS / nome / "episodio.json").is_file():
        raise ErroFluxo("Episódio não encontrado.")
    return Episodio(EPISODIOS / nome)
