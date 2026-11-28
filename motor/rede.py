"""HTTP simples (biblioteca padrão): JSON, bytes e download de arquivo com retentativa."""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .util import ErroFluxo, log

AGENTE = "fluxo-video/1.0"
RETENTAVEIS = {408, 429, 500, 502, 503, 504}


def _abrir(req: urllib.request.Request, timeout: float, tentativas: int = 3):
    espera = 2.0
    for k in range(tentativas):
        try:
            return urllib.request.urlopen(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            corpo = ""
            try:
                corpo = e.read().decode("utf-8", "replace")[:500]
            except Exception:
                pass
            if e.code in RETENTAVEIS and k < tentativas - 1:
                try:
                    pausa = float((e.headers or {}).get("Retry-After") or espera)
                except ValueError:  # Retry-After em formato de data
                    pausa = espera
                log(f"[rede] HTTP {e.code} em {req.full_url.split('?')[0]} — nova tentativa em {pausa:.0f}s")
                time.sleep(min(pausa, 60))
                espera *= 2
                continue
            raise ErroFluxo(f"HTTP {e.code} em {req.full_url.split('?')[0]}: {corpo}") from e
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if k < tentativas - 1:
                time.sleep(espera)
                espera *= 2
                continue
            raise ErroFluxo(f"sem conexão com {req.full_url.split('?')[0]}: {e}") from e
    raise ErroFluxo(f"falha de rede em {req.full_url.split('?')[0]}")


def _url(url: str, params: dict | None) -> str:
    if not params:
        return url
    q = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None and v != ""})
    return f"{url}{'&' if '?' in url else '?'}{q}"


def get_json(url: str, params: dict | None = None, headers: dict | None = None, timeout: float = 30) -> dict:
    req = urllib.request.Request(_url(url, params), headers={"User-Agent": AGENTE, **(headers or {})})
    with _abrir(req, timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def post_json(url: str, corpo: dict, headers: dict | None = None, timeout: float = 120, tentativas: int = 3) -> dict:
    dados = json.dumps(corpo).encode("utf-8")
    req = urllib.request.Request(url, data=dados, method="POST",
                                 headers={"User-Agent": AGENTE, "Content-Type": "application/json", **(headers or {})})
    with _abrir(req, timeout, tentativas) as r:
        return json.loads(r.read().decode("utf-8"))


def post_bytes(url: str, corpo: dict, headers: dict | None = None, timeout: float = 300) -> bytes:
    dados = json.dumps(corpo).encode("utf-8")
    req = urllib.request.Request(url, data=dados, method="POST",
                                 headers={"User-Agent": AGENTE, "Content-Type": "application/json", **(headers or {})})
    with _abrir(req, timeout) as r:
        return r.read()


def baixar_arquivo(url: str, destino: Path, headers: dict | None = None, max_mb: float | None = None,
                   timeout: float = 120) -> Path:
    """Baixa para destino.part e renomeia no fim (um download interrompido nunca vira arquivo 'pronto')."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial = destino.with_name(destino.name + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": AGENTE, **(headers or {})})
    with _abrir(req, timeout) as r, open(parcial, "wb") as f:
        total = 0
        while True:
            bloco = r.read(1 << 20)
            if not bloco:
                break
            total += len(bloco)
            if max_mb and total > max_mb * 1024 * 1024:
                f.close()
                parcial.unlink(missing_ok=True)
                raise ErroFluxo(f"arquivo maior que {max_mb:.0f} MB: {url.split('?')[0]}")
            f.write(bloco)
    os.replace(parcial, destino)
    return destino
