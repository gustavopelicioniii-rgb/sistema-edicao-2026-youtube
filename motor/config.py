"""Chaves de API e ajustes locais.

As chaves ficam no .env do projeto (uma por linha, CHAVE=valor), que nunca é versionado:

    ANTHROPIC_API_KEY=...      roteiro com Claude
    PEXELS_API_KEY=...         vídeos de banco (pexels.com/api)
    PIXABAY_API_KEY=...        vídeos de banco (pixabay.com/api/docs)
    ELEVENLABS_API_KEY=...     narração ElevenLabs (opcional)
    OLLAMA_HOST=http://127.0.0.1:11434   (opcional)

Variáveis já definidas no ambiente valem mais que o .env.
"""
from __future__ import annotations

import os

from .util import RAIZ

ENV = RAIZ / ".env"
# do_arquivo: chaves presentes no .env; definidas: as que este processo pôs no ambiente a partir do .env
_estado = {"carregado": False, "do_arquivo": set(), "definidas": set()}


def _ler_arquivo() -> dict[str, str]:
    if not ENV.exists():
        return {}
    out = {}
    for linha in ENV.read_text(encoding="utf-8-sig").splitlines():
        s = linha.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and v:
            out[k] = v
    return out


def recarregar_env() -> None:
    """Relê o .env (o painel fica aberto enquanto você edita o arquivo). Nunca sobrescreve uma variável
    que já vinha do ambiente do Windows; remove as que saíram do arquivo."""
    novos = _ler_arquivo()
    for k in list(_estado["definidas"]):
        if k not in novos:
            os.environ.pop(k, None)
            _estado["definidas"].discard(k)
    for k, v in novos.items():
        if k in _estado["definidas"] or k not in os.environ:
            os.environ[k] = v
            _estado["definidas"].add(k)
    _estado["do_arquivo"] = set(novos)
    _estado["carregado"] = True


def carregar_env() -> None:
    if not _estado["carregado"]:
        recarregar_env()


def chave(nome: str) -> str | None:
    """Valor de uma chave (ambiente ou .env), ou None se não houver."""
    carregar_env()
    v = (os.environ.get(nome) or "").strip()
    return v or None


def veio_do_env(nome: str) -> bool:
    """True se a variável foi definida no .env do projeto (e não herdada de outro programa)."""
    carregar_env()
    return nome in _estado["do_arquivo"]
