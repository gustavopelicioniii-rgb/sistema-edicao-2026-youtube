"""Colar do chat: separa a resposta inteira do Claude/ChatGPT em roteiro narrado e metadados do YouTube.

Entende os formatos comuns dessas respostas: rótulos ("Título:", "**Descrição**", "## Roteiro", "Tags:"),
listas de títulos, capítulos ("00:00 Introdução") e hashtags. O que não é rótulo nem metadado vira o texto
falado, sem marcações de markdown, indicações de cena ("[MÚSICA]", "(pausa)") e prefixos como "NARRADOR:".

Devolve {"roteiro", "titulos", "descricao", "tags", "capitulos", "avisos"}; nada é inventado: campos que a
resposta não traz voltam vazios e o estúdio gera como sempre.
"""
from __future__ import annotations

import re

from .util import ErroFluxo

# rótulo de seção -> campo (comparação sem acento, minúsculas)
SECOES = {
    "titulo": "titulos", "titulos": "titulos", "title": "titulos", "titles": "titulos",
    "titulos sugeridos": "titulos", "opcoes de titulo": "titulos", "sugestoes de titulo": "titulos",
    "titulos alternativos": "titulos", "outros titulos": "titulos", "alternative titles": "titulos",
    "opcoes de titulos": "titulos", "sugestoes de titulos": "titulos", "titulo do video": "titulos",
    "descricao": "descricao", "description": "descricao", "descricao do video": "descricao",
    "tags": "tags", "palavras-chave": "tags", "palavras chave": "tags", "keywords": "tags", "hashtags": "tags",
    "capitulos": "capitulos", "chapters": "capitulos", "timestamps": "capitulos",
    "roteiro": "roteiro", "script": "roteiro", "narracao": "roteiro", "texto narrado": "roteiro",
    "roteiro completo": "roteiro", "texto": "roteiro",
    "thumbnail": "ignorar", "texto da thumbnail": "ignorar", "ideia de thumbnail": "ignorar", "observacoes": "ignorar",
    "notas": "ignorar", "notas de producao": "ignorar",
}
_ROTULO = re.compile(r"^\s*(?:#{1,6}\s*)?(?:\*\*|__)?\s*([\wÀ-ÿ \-]{3,40}?)\s*(?:\*\*|__)?\s*:?\s*(?:\*\*|__)?\s*(?::\s*(.*))?$")
_CAPITULO = re.compile(r"^\s*[-*•]?\s*\(?((?:\d{1,2}:)?\d{1,2}:\d{2})\)?\s*[-–—:]?\s*(.+)$")
_DIRECAO = re.compile(r"^\s*[\[(][^\])]{0,80}[\])]\s*$")
_PREFIXO_FALA = re.compile(r"^\s*(?:narrador|narração|narrator|voz|locutor|vo)\s*:\s*", re.I)
MAX_CHARS = 200_000


def _sem_acento(t: str) -> str:
    import unicodedata
    return unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower().strip()


def _limpar_md(t: str) -> str:
    t = re.sub(r"(\*\*|__|\*|_|`)", "", t)
    return re.sub(r"\s+", " ", t).strip()


def _rotulo(linha: str) -> tuple[str, str] | None:
    """('titulos', 'resto da linha') quando a linha abre uma seção conhecida."""
    m = _ROTULO.match(linha)
    if not m:
        return None
    campo = SECOES.get(_sem_acento(_limpar_md(m.group(1))).rstrip(":"))
    if not campo:
        return None
    tem_marca = bool(re.match(r"^\s*(#|\*\*|__)", linha)) or ":" in linha
    return (campo, (m.group(2) or "").strip()) if tem_marca else None


def _itens_lista(linhas: list[str]) -> list[str]:
    out = []
    for l in linhas:
        t = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", l).strip()
        t = _limpar_md(t).strip('"“”')
        if t:
            out.append(t)
    return out


def _paragrafos_falados(linhas: list[str]) -> list[str]:
    blocos, atual = [], []
    for l in linhas + [""]:
        s = l.strip()
        if not s or re.fullmatch(r"[-*_=]{3,}", s):
            if atual:
                blocos.append(" ".join(atual))
                atual = []
            continue
        if s.startswith("#") or _DIRECAO.match(s) or re.match(r"^\s*(cena|scene|parte|part)\s*\d+\s*[:.-]?\s*$", s, re.I):
            continue
        s = _PREFIXO_FALA.sub("", s)
        s = re.sub(r"\[[^\]]{0,80}\]|\((?:pausa|música|music|sfx|efeito)[^)]{0,60}\)", "", s, flags=re.I)
        s = _limpar_md(s)
        if s:
            atual.append(s)
    return [b for b in blocos if len(b.split()) >= 3]


def separar(texto: str) -> dict:
    if not texto or not texto.strip():
        raise ErroFluxo("cole a resposta do chat")
    if len(texto) > MAX_CHARS:
        raise ErroFluxo("a resposta é grande demais (limite de 200 mil caracteres)")
    secoes: dict[str, list[str]] = {"roteiro": [], "titulos": [], "descricao": [], "tags": [], "capitulos": [], "ignorar": []}
    sem_rotulo: list[str] = []
    atual = None
    for linha in texto.replace("\r\n", "\n").split("\n"):
        r = _rotulo(linha)
        if r:
            atual = r[0]
            if r[1]:
                secoes[atual].append(r[1])
            continue
        (secoes[atual] if atual else sem_rotulo).append(linha)

    avisos = []
    falado = secoes["roteiro"] or sem_rotulo
    if not secoes["roteiro"] and sem_rotulo and any(secoes[k] for k in ("titulos", "descricao", "tags")):
        avisos.append("não achei uma seção 'Roteiro': usei o texto fora dos rótulos como narração")
    paragrafos = _paragrafos_falados(falado)

    titulos = [t for t in _itens_lista(secoes["titulos"]) if len(t) <= 150 and not t.endswith(":")][:5]
    descricao = "\n".join(l.rstrip() for l in secoes["descricao"]).strip()
    descricao = re.sub(r"\n{3,}", "\n\n", _limpar_md_linhas(descricao))
    tags_txt = " ".join(secoes["tags"])
    tags = [t.strip().lstrip("#").strip() for t in re.split(r"[,;\n]|(?<=\w)\s+(?=#)", tags_txt) if t.strip().lstrip("#").strip()]
    tags = list(dict.fromkeys(_limpar_md(t) for t in tags if len(t) <= 100))[:40]
    capitulos = []
    for l in secoes["capitulos"] + [l for l in secoes["descricao"] if _CAPITULO.match(l)]:
        m = _CAPITULO.match(l)
        if m:
            capitulos.append({"tempo": m.group(1), "titulo": _limpar_md(m.group(2))})
    capitulos = list({c["tempo"]: c for c in capitulos}.values())
    if len(paragrafos) < 3:
        avisos.append("o texto narrado tem menos de 3 parágrafos; confira se o roteiro veio completo")
    return {"roteiro": "\n\n".join(paragrafos), "paragrafos": len(paragrafos),
            "palavras": sum(len(p.split()) for p in paragrafos),
            "titulos": titulos, "descricao": descricao, "tags": tags, "capitulos": capitulos, "avisos": avisos}


def _limpar_md_linhas(t: str) -> str:
    return "\n".join(re.sub(r"(\*\*|__|`)", "", l) for l in t.split("\n"))


def metadados_validos(d) -> dict:
    """Só o que a publicação usa, com limites do YouTube."""
    if not isinstance(d, dict):
        raise ErroFluxo("metadados inválidos")
    titulos = [str(t).strip()[:100] for t in (d.get("titulos") or []) if str(t).strip()][:5]
    descricao = str(d.get("descricao") or "").strip()[:4500]
    tags = [str(t).strip()[:100] for t in (d.get("tags") or []) if str(t).strip()][:40]
    return {k: v for k, v in (("titulos", titulos), ("descricao", descricao), ("tags", tags)) if v}
