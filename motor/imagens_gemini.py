"""Imagens pela Gemini API oficial (família "Nano Banana"), cobradas por imagem, sem você por perto.

Chave no .env do projeto (Google AI Studio > Get API key; a cobrança usa o projeto do Google Cloud, onde os créditos
mensais do plano Ultra podem ser ativados pelo Google Developer Program):
    GEMINI_API_KEY=...
Opcionais:
    GEMINI_MODELO_IMAGEM=gemini-nano-banana-2.1   (ou gemini-3.1-flash-image, gemini-3-pro-image)
    GEMINI_TAMANHO=1K                              (1K ou 2K; 4K custa bem mais)
    GEMINI_TETO_USD_VIDEO=3                        (teto de gasto por episódio)
    GEMINI_TETO_USD_DIA=10                         (teto de gasto por dia, todos os episódios)

Requisição: POST https://generativelanguage.googleapis.com/v1beta/interactions com x-goog-api-key, corpo
{"model", "input", "response_format": {"type": "image", "aspect_ratio", "image_size"}}; a imagem volta em base64 em
steps[].content[] com type "image". Referências entram em `input` como {"type": "image", "data", "mime_type"}.
Fonte: aistudio.google.com/docs/image-generation e /docs/pricing (consultadas em 02/12/2026).

O gasto estimado fica em studio_dados/gemini_uso.json; o estúdio para antes de passar dos tetos.
"""
from __future__ import annotations

import base64
import binascii
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .config import chave
from .util import RAIZ, ErroFluxo, gravar_json, hash_curto, ler_json, log

URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
ARQ_USO = RAIZ / "studio_dados" / "gemini_uso.json"
PASTA_CACHE = RAIZ / "imagens_ia_cache" / "gemini"
FONTE_PRECOS = "https://aistudio.google.com/docs/pricing (consultado em 02/12/2026; confira se mudou)"
# US$ por imagem, nível Standard
PRECOS = {
    "gemini-nano-banana-2.1": {"nome": "Nano Banana 2.1", "1K": 0.0336, "2K": 0.0504, "4K": 0.113},
    "gemini-3.1-flash-image": {"nome": "Nano Banana 2", "1K": 0.067, "2K": 0.101, "4K": 0.151},
    "gemini-3-pro-image": {"nome": "Nano Banana Pro", "1K": 0.134, "2K": 0.134, "4K": 0.24},
}
MODELO_PADRAO, TAMANHO_PADRAO = "gemini-nano-banana-2.1", "1K"
PROPORCOES = ("1:1", "16:9", "9:16", "4:3", "3:4", "3:2", "2:3", "21:9")
MAX_REFERENCIAS = 6
_TRAVA = threading.Lock()


class SemOrcamento(ErroFluxo):
    """O teto de gasto do episódio ou do dia seria ultrapassado."""


def disponivel() -> bool:
    return bool(chave("GEMINI_API_KEY"))


def config() -> dict:
    modelo = (chave("GEMINI_MODELO_IMAGEM") or MODELO_PADRAO).strip()
    tamanho = (chave("GEMINI_TAMANHO") or TAMANHO_PADRAO).strip().upper()
    if modelo not in PRECOS:
        raise ErroFluxo(f"GEMINI_MODELO_IMAGEM desconhecido: use {', '.join(PRECOS)}")
    if tamanho not in ("1K", "2K", "4K"):
        raise ErroFluxo("GEMINI_TAMANHO: use 1K, 2K ou 4K")
    return {"modelo": modelo, "tamanho": tamanho, "preco": PRECOS[modelo][tamanho], "nome": PRECOS[modelo]["nome"],
            "teto_video": _numero("GEMINI_TETO_USD_VIDEO", 3.0), "teto_dia": _numero("GEMINI_TETO_USD_DIA", 10.0)}


def _numero(nome: str, padrao: float) -> float:
    try:
        return max(0.0, float((chave(nome) or "").replace(",", ".") or padrao))
    except ValueError:
        raise ErroFluxo(f"{nome} precisa ser um número em dólares (ex.: 3)") from None


# ------------------------------------------------------------------ gasto
def _uso() -> list[dict]:
    return list(ler_json(ARQ_USO, {}).get("uso") or [])


def gasto(episodio: str | None = None, agora: datetime | None = None) -> dict:
    agora = agora or datetime.now(timezone.utc)
    dia = (agora - timedelta(hours=24)).isoformat()
    uso = _uso()
    return {"dia": round(sum(u["usd"] for u in uso if u["quando"] >= dia), 4),
            "episodio": round(sum(u["usd"] for u in uso if episodio and u.get("episodio") == episodio), 4),
            "mes": round(sum(u["usd"] for u in uso if u["quando"][:7] == agora.strftime("%Y-%m")), 4),
            "imagens_mes": sum(1 for u in uso if u["quando"][:7] == agora.strftime("%Y-%m"))}


def orcamento(n: int, episodio: str | None) -> dict:
    """Custo de `n` imagens e se cabe nos tetos (mostrado antes de gerar)."""
    cfg = config()
    g = gasto(episodio)
    custo = round(n * cfg["preco"], 4)
    cabe_video = g["episodio"] + custo <= cfg["teto_video"] + 1e-9
    cabe_dia = g["dia"] + custo <= cfg["teto_dia"] + 1e-9
    return {**cfg, "n": n, "custo": custo, "gasto_episodio": g["episodio"], "gasto_dia": g["dia"],
            "cabe": cabe_video and cabe_dia, "motivo": None if cabe_video and cabe_dia else
            ("passaria do teto do episódio" if not cabe_video else "passaria do teto do dia"), "fonte": FONTE_PRECOS}


def _anotar(modelo: str, usd: float, episodio: str | None, uso_para: str) -> None:
    with _TRAVA:
        d = ler_json(ARQ_USO, {})
        corte = (datetime.now(timezone.utc) - timedelta(days=120)).isoformat()
        uso = [u for u in d.get("uso") or [] if u["quando"] >= corte]
        uso.append({"quando": datetime.now(timezone.utc).isoformat(timespec="seconds"), "modelo": modelo,
                    "usd": usd, "episodio": episodio, "uso": uso_para})
        ARQ_USO.parent.mkdir(parents=True, exist_ok=True)
        gravar_json(ARQ_USO, {"uso": uso[-20000:]})


# ------------------------------------------------------------------ chamada
def _imagem_da_resposta(r) -> bytes:
    """steps[] -> content[] com type "image" -> data (base64); aceita também output_image.data."""
    blocos = []
    if isinstance(r, dict):
        if isinstance(r.get("output_image"), dict):
            blocos.append(r["output_image"])
        for passo in r.get("steps") or []:
            for bloco in (passo or {}).get("content") or [] if isinstance(passo, dict) else []:
                if isinstance(bloco, dict) and bloco.get("type") == "image":
                    blocos.append(bloco)
    for bloco in blocos:
        b64 = bloco.get("data")
        if isinstance(b64, str) and b64:
            if b64.startswith("data:"):
                b64 = b64.split(",", 1)[1]
            try:
                return base64.b64decode(b64, validate=False)
            except (binascii.Error, ValueError) as e:
                raise ErroFluxo("imagem em base64 inválida na resposta da Gemini API") from e
    status = r.get("status") if isinstance(r, dict) else None
    texto = ""
    if isinstance(r, dict):
        for passo in r.get("steps") or []:
            for bloco in (passo or {}).get("content") or [] if isinstance(passo, dict) else []:
                if isinstance(bloco, dict) and bloco.get("type") == "text":
                    texto += bloco.get("text") or ""
    raise ErroFluxo("a Gemini API não devolveu imagem" + (f" (status {status})" if status else "") +
                    (f": {texto[:200]}" if texto else " (o pedido pode ter sido bloqueado pelos filtros de segurança)"))


def _traduzir_erro(texto: str) -> ErroFluxo:
    t = texto.lower()
    k = chave("GEMINI_API_KEY") or ""
    if k:
        texto = texto.replace(k, "<chave>")
    if "http 401" in t or "http 403" in t or "api key not valid" in t or "permission" in t:
        return ErroFluxo("a Gemini API recusou a chave: confira GEMINI_API_KEY e se o projeto tem faturamento ativo")
    if "http 429" in t or "quota" in t or "resource_exhausted" in t:
        return ErroFluxo("a Gemini API atingiu o limite de uso do projeto agora; tente mais tarde")
    return ErroFluxo(f"Gemini API: {texto[:300]}")


def _referencias(caminhos) -> list[dict]:
    blocos = []
    for c in list(caminhos or [])[:MAX_REFERENCIAS]:
        p = Path(c) if Path(c).is_absolute() else RAIZ / c
        ext = p.suffix.lower()
        if not p.is_file() or ext not in (".jpg", ".jpeg", ".png", ".webp") or p.stat().st_size > 7 * 1024 * 1024:
            log(f"[gemini] referência ignorada: {p.name}")
            continue
        mime = {".png": "image/png", ".webp": "image/webp"}.get(ext, "image/jpeg")
        blocos.append({"type": "image", "mime_type": mime, "data": base64.b64encode(p.read_bytes()).decode()})
    return blocos


def gerar_imagem(prompt: str, destino: Path, proporcao: str = "16:9", referencias=(), episodio: str | None = None,
                 uso: str = "cena") -> Path:
    """Gera (ou reaproveita do cache) uma imagem; respeita os tetos de gasto antes de chamar a API."""
    from .rede import post_json
    if not disponivel():
        raise ErroFluxo("falta GEMINI_API_KEY no .env do projeto (Google AI Studio > Get API key)")
    if proporcao not in PROPORCOES:
        raise ErroFluxo(f"proporção inválida: use {', '.join(PROPORCOES)}")
    cfg = config()
    prompt = " ".join(str(prompt).split())[:4000]
    refs = _referencias(referencias)
    chave_cache = {"m": cfg["modelo"], "t": cfg["tamanho"], "p": prompt, "a": proporcao,
                   "r": [hash_curto(r["data"][:4000]) for r in refs]}
    cache = PASTA_CACHE / f"{hash_curto(chave_cache)}.jpg"
    if not cache.exists():
        o = orcamento(1, episodio)
        if not o["cabe"]:
            raise SemOrcamento(f"Gemini API: {o['motivo']} (gasto do episódio US$ {o['gasto_episodio']:.2f} de "
                               f"{o['teto_video']:.2f}; do dia US$ {o['gasto_dia']:.2f} de {o['teto_dia']:.2f}). "
                               "Ajuste GEMINI_TETO_USD_VIDEO/GEMINI_TETO_USD_DIA no .env se quiser gastar mais.")
        entrada = [{"type": "text", "text": prompt}, *refs] if refs else prompt
        corpo = {"model": cfg["modelo"], "input": entrada,
                 "response_format": {"type": "image", "mime_type": "image/jpeg", "aspect_ratio": proporcao,
                                     "image_size": cfg["tamanho"]}}
        try:
            r = post_json(URL, corpo, headers={"x-goog-api-key": chave("GEMINI_API_KEY")}, timeout=240,
                          tentativas=1)  # sem repetir: cada chamada é cobrada
        except ErroFluxo as e:
            raise _traduzir_erro(str(e)) from e
        dados = _imagem_da_resposta(r)
        PASTA_CACHE.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(dados)
        _anotar(cfg["modelo"], cfg["preco"], episodio, uso)
        log(f"[gemini] imagem gerada ({cfg['nome']} {cfg['tamanho']}, ~US$ {cfg['preco']:.3f}): {prompt[:70]}…")
    destino.parent.mkdir(parents=True, exist_ok=True)
    if destino.resolve() != cache.resolve():
        destino.write_bytes(cache.read_bytes())
    return destino


def resumo() -> dict:
    try:
        cfg = config() if disponivel() else None
    except ErroFluxo as e:
        return {"disponivel": False, "erro": str(e)}
    g = gasto()
    return {"disponivel": disponivel(), "config": cfg, "gasto": g, "precos": PRECOS, "fonte": FONTE_PRECOS}
