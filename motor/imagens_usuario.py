"""Imagens suas no vídeo: envie no painel (aba Imagens e vídeos) e elas viram takes do episódio.

Cada imagem vira um clipe com movimento suave (fontes/us_<id>.mp4, o original fica em fontes/imagens/) e entra no
material de um parágrafo: o que você escolher, ou o mais parecido com ela pelo CLIP (comparando a imagem com a
@busca de cada parágrafo). Na montagem, takes seus têm preferência sobre o banco de vídeos. Depois de enviar,
rode de novo a partir de "Análise" para remontar o vídeo.
"""
from __future__ import annotations

import io

from .episodio import FORMATOS, Episodio
from .util import ErroFluxo, gravar_json, hash_curto, ler_json, log

PREFIXO = "us_"
LIMITE_MB = 25
MOVIMENTOS = ("zoom_in", "deriva_esq", "zoom_out", "deriva_dir")


def _paragrafos(ep: Episodio) -> list[dict]:
    from .montagem import ler_roteiro
    pars = ler_roteiro(ep.roteiro)
    out = []
    for i, p in enumerate(pars, 1):
        busca = next((" | ".join(d["args"]) or d["kv"].get("texto", "") for d in p["diretivas"] if d["nome"] == "busca"), "")
        out.append({"i": i, "texto": p["texto"], "busca": busca})
    return out


def paragrafo_mais_parecido(imagem, pars: list[dict]) -> int:
    """Índice (1..n) do parágrafo cuja @busca mais combina com a imagem (CLIP). Sem buscas, o 1º."""
    candidatos = [p for p in pars if p["busca"]]
    if not candidatos:
        return 1
    from .analise import _clip, texto_para_vetor
    c = _clip()
    with c["torch"].no_grad():
        x = c["pre"](imagem.convert("RGB")).unsqueeze(0).to(c["dev"])
        f = c["m"].encode_image(x).float()
        vet_img = (f / f.norm(dim=-1, keepdim=True)).cpu().numpy()[0]
    return max(candidatos, key=lambda p: float(texto_para_vetor(p["busca"]) @ vet_img))["i"]


def _aplicar(ep: Episodio, meta: dict) -> None:
    from .banco import aplicar_fontes
    fontes = {int(k): v["fontes"] for k, v in meta.get("paragrafos", {}).items() if v.get("fontes")}
    texto = ep.roteiro.read_text(encoding="utf-8")
    novo = aplicar_fontes(texto, fontes)
    if novo != texto:
        ep.roteiro.write_text(novo, encoding="utf-8")


def importar(ep: Episodio, dados: bytes, nome_arquivo: str = "", paragrafo: int | None = None,
             extra: dict | None = None) -> dict:
    """`extra` completa o registro (ex.: origem Google Flow, imagem gerada por IA)."""
    from PIL import Image, UnidentifiedImageError
    from .imagens_ia import imagem_para_clipe
    if not dados or len(dados) > LIMITE_MB * 1024 * 1024:
        raise ErroFluxo(f"a imagem precisa ter até {LIMITE_MB} MB")
    try:
        img = Image.open(io.BytesIO(dados))
        img.load()
    except (UnidentifiedImageError, OSError) as e:
        raise ErroFluxo("não consegui abrir essa imagem (use JPG, PNG ou WEBP)") from e
    pars = _paragrafos(ep)
    if not pars:
        raise ErroFluxo("o episódio ainda não tem roteiro: gere ou cole o roteiro antes de enviar imagens")
    if paragrafo is not None and not 1 <= paragrafo <= len(pars):
        raise ErroFluxo(f"parágrafo {paragrafo} não existe (o roteiro tem {len(pars)})")
    escolhido = paragrafo or paragrafo_mais_parecido(img, pars)
    fid = f"{PREFIXO}{hash_curto({'b': hash_curto(dados.hex()[:20000]), 'n': len(dados)})}"
    ep.garantir_pastas()
    pasta_img = ep.fontes_dir / "imagens"
    pasta_img.mkdir(parents=True, exist_ok=True)
    original = pasta_img / f"{fid}.jpg"
    img.convert("RGB").save(original, "JPEG", quality=93)
    perfil = ep.perfil()
    W, H = FORMATOS[perfil["formato"]]
    meta = ler_json(ep.trabalho / "midia.json", {"itens": {}, "paragrafos": {}})
    n_seus = sum(1 for k in meta["itens"] if k.startswith(PREFIXO))
    dur = max(4.0, min(8.0, float(perfil["ritmo"]["take_max_s"]) + 0.5))
    clipe = ep.fontes_dir / f"{fid}.mp4"
    imagem_para_clipe(original, clipe, dur, W, H, int(perfil["fps"]), MOVIMENTOS[n_seus % len(MOVIMENTOS)])
    item = registrar(ep, fid, escolhido, pars, {
        "provedor": "usuario", "arquivo": f"fontes/{fid}.mp4", "imagem": f"fontes/imagens/{fid}.jpg",
        "nome_original": (nome_arquivo or "")[:120], "automatico": paragrafo is None, "licenca": "imagem própria",
        "origem": None, "autor": None, **(extra or {})})
    log(f"[imagens] {fid} -> parágrafo {escolhido}" + (" (escolhido pelo CLIP)" if paragrafo is None else ""))
    return item


def registrar(ep: Episodio, fid: str, paragrafo: int, pars: list[dict], item: dict) -> dict:
    """Põe a mídia `fid` (já em fontes/) no topo do parágrafo; reenvio muda de parágrafo, não duplica."""
    meta = ler_json(ep.trabalho / "midia.json", {"itens": {}, "paragrafos": {}})
    for p in meta["paragrafos"].values():
        if fid in p.get("fontes", []):
            p["fontes"].remove(fid)
    par = meta["paragrafos"].setdefault(str(paragrafo), {"busca": pars[paragrafo - 1]["busca"], "precisa": 0, "fontes": []})
    par["fontes"].insert(0, fid)
    meta["itens"][fid] = {**(meta["itens"].get(fid) or {}), **item, "id": fid, "paragrafo": paragrafo}
    gravar_json(ep.trabalho / "midia.json", meta)
    _aplicar(ep, meta)
    return meta["itens"][fid]


def listar(ep: Episodio) -> dict:
    meta = ler_json(ep.trabalho / "midia.json", {"itens": {}, "paragrafos": {}})
    itens = [it for k, it in meta["itens"].items() if k.startswith(PREFIXO) and (ep.pasta / it["arquivo"]).exists()]
    pars = [{"i": p["i"], "resumo": " ".join(p["texto"].split()[:10])} for p in _paragrafos(ep)]
    return {"itens": sorted(itens, key=lambda x: (x["paragrafo"], x["id"])), "paragrafos": pars}


def remover(ep: Episodio, fid: str) -> dict:
    if not fid.startswith(PREFIXO) or not fid[len(PREFIXO):].isalnum():
        raise ErroFluxo("imagem inválida")
    meta = ler_json(ep.trabalho / "midia.json", {"itens": {}, "paragrafos": {}})
    item = meta["itens"].pop(fid, None)
    if not item:
        raise ErroFluxo("imagem não encontrada")
    for p in meta["paragrafos"].values():
        if fid in p.get("fontes", []):
            p["fontes"].remove(fid)
    gravar_json(ep.trabalho / "midia.json", meta)
    _aplicar(ep, meta)
    for rel in (item["arquivo"], item.get("imagem")):
        if rel:
            (ep.pasta / rel).unlink(missing_ok=True)
    return {"removida": fid}
