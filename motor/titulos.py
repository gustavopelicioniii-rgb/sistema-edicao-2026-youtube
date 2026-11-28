"""Conferência de título + thumbnail como um par, adaptada para pt-BR do title.py do youtube-agent-skill (MIT).

O par é a unidade: título que repete o texto da thumbnail desperdiça metade da área de clique. O YouTube corta
perto de 60 caracteres na busca do computador e perto de 40 no feed do celular; o limite rígido é 100.
"""
from __future__ import annotations

import re

from .ganchos import NUMEROS, VAGAS, _norm, palavras

COMPUTADOR, CELULAR, LIMITE = 60, 40, 100
VAZIAS = {_norm(w) for w in ("o", "a", "os", "as", "um", "uma", "de", "do", "da", "dos", "das", "e", "em", "no", "na",
                             "nos", "nas", "para", "pra", "por", "com", "que", "é", "seu", "sua", "isso", "este",
                             "esta", "the", "of", "to", "in", "and", "is", "your", "you", "this")}


def conferir(titulo: str, thumb: str | None = None) -> dict:
    t = titulo.strip()
    n = len(t)
    problemas, bons = [], []
    if n > LIMITE:
        problemas.append(("tamanho", f"{n} caracteres: o limite do YouTube é {LIMITE}"))
    elif n > COMPUTADOR:
        problemas.append(("tamanho", f"{n} caracteres: a busca no computador corta perto de {COMPUTADOR}"))
    else:
        bons.append(f"{n} caracteres, dentro do corte de {COMPUTADOR}")
    if n > CELULAR:
        inicio = t[:CELULAR].rsplit(" ", 1)[0]
        problemas.append(("celular", f'no celular aparece só "{inicio}…": confira se o assunto sobrevive'))
    caps = [w for w in t.split() if len(w) > 2 and w.isupper()]
    if len(caps) > 2:
        problemas.append(("gritando", f"{len(caps)} palavras em MAIÚSCULAS: mais de duas parece spam"))
    w = palavras(t)
    vagas = sorted({x for x in w if x in VAGAS})
    if vagas:
        problemas.append(("vago", f"{', '.join(vagas)}: troque por um número, um nome ou uma data"))
    if re.search(r"\d", t) or any(x in NUMEROS for x in w):
        bons.append("tem um número ou medida concreta")
    else:
        problemas.append(("sem_numero", "sem número, data ou medida: costuma ser o ajuste mais certeiro"))
    if t.endswith("?"):
        bons.append("pergunta em aberto no título")
    if not [x for x in w[:3] if x not in VAZIAS]:
        problemas.append(("inicio_vazio", "as três primeiras palavras não dizem nada: traga o assunto para a frente"))
    if thumb:
        tw = {x for x in w if x not in VAZIAS}
        hw = {x for x in palavras(thumb.replace("*", "")) if x not in VAZIAS}
        repetidas = tw & hw
        if repetidas:
            problemas.append(("repete_thumb", f"a thumbnail repete o título em {', '.join(sorted(repetidas))}: "
                                              "ela deve dizer o que o título não diz"))
        else:
            bons.append("título e thumbnail usam palavras diferentes")
        if len(hw) > 4:
            problemas.append(("thumb_longa", f"{len(hw)} palavras na thumbnail: três é o teto no tamanho do feed"))
    nota = max(0, min(100, 100 - 14 * len(problemas) + 4 * len(bons)))
    return {"titulo": t, "caracteres": n, "nota": nota, "problemas": [m for _, m in problemas],
            "tipos": [k for k, _ in problemas], "bons": bons}
