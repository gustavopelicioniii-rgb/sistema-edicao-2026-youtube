"""Gera legendas .ass a partir das palavras do faster-whisper, com estilo do perfil."""
from __future__ import annotations

from pathlib import Path

from .util import cor_ass

FIM_FRASE = (".", "?", "!", "…")


def _esc(t: str) -> str:
    return t.replace("\\", "\\\\").replace("{", "(").replace("}", ")")


def _ts(s: float) -> str:
    s = max(0.0, s)
    h, r = divmod(s, 3600)
    m, r = divmod(r, 60)
    return f"{int(h)}:{int(m):02d}:{r:05.2f}"


def alinhar_ao_roteiro(palavras: list[dict], texto: str) -> tuple[list[dict], float]:
    """Mantém os tempos do whisper e troca a grafia pela do roteiro onde as sequências casam.

    Retorna (palavras, fração alinhada). Trechos que não casam ficam como o whisper ouviu.
    """
    import difflib
    from .montagem import _norm
    rot = texto.split()
    if not rot or not palavras:
        return palavras, 0.0
    a = [_norm(w["p"]) for w in palavras]
    b = [_norm(w) for w in rot]
    out, alinhadas = [], 0
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
        if op == "equal" or (op == "replace" and (i2 - i1) == (j2 - j1)):
            for k in range(i2 - i1):
                out.append({**palavras[i1 + k], "p": rot[j1 + k]})
            alinhadas += i2 - i1
        elif op == "replace" and max(i2 - i1, j2 - j1) <= 4:
            # ex.: whisper ouviu "Monsteriano" onde o roteiro diz "Monster Jam": reparte o tempo
            # das palavras ouvidas entre as do roteiro, proporcional ao tamanho de cada uma
            ini, fim = palavras[i1]["inicio"], palavras[i2 - 1]["fim"]
            novas = rot[j1:j2]
            total = sum(len(w) for w in novas) or 1
            t = ini
            for w in novas:
                d = (fim - ini) * len(w) / total
                out.append({"p": w, "inicio": round(t, 3), "fim": round(t + d, 3)})
                t += d
            alinhadas += i2 - i1
        elif op in ("replace", "delete"):
            out.extend(dict(w) for w in palavras[i1:i2])  # não casa: fica como o whisper ouviu
    return out, alinhadas / len(palavras)


def agrupar(palavras: list[dict], max_chars: int) -> list[list[dict]]:
    grupos, atual, n = [], [], 0
    for i, w in enumerate(palavras):
        txt = w["p"]
        gap = (w["inicio"] - atual[-1]["fim"]) if atual else 0
        if atual and (n + 1 + len(txt) > max_chars or gap > 0.6):
            grupos.append(atual)
            atual, n = [], 0
        atual.append(w)
        n += len(txt) + (1 if n else 0)
        if txt.endswith(FIM_FRASE):
            grupos.append(atual)
            atual, n = [], 0
    if atual:
        grupos.append(atual)
    return grupos


def gerar_ass(palavras: list[dict], estilo: dict, largura: int, altura: int, destino: Path,
              deslocamento: float = 0.0, ate: float | None = None) -> Path:
    vertical = altura > largura
    escala = min(largura, altura) / 1080
    tamanho = round(estilo["tamanho"] * escala)
    margem = round(altura * 0.24) if vertical else round(estilo["margem_vertical"] * escala)
    alinh = {"inferior": 2, "meio": 5, "superior": 8}.get(estilo.get("posicao", "inferior"), 2)
    borda = 3 if estilo.get("fundo_caixa") else 1
    cabecalho = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {largura}
PlayResY: {altura}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Padrao,{estilo['fonte']},{tamanho},{cor_ass(estilo['cor'])},{cor_ass(estilo['cor_destaque'])},{cor_ass(estilo['contorno'])},&H80000000,{-1 if estilo.get('negrito') else 0},0,0,0,100,100,0,0,{borda},{estilo['espessura_contorno']},{estilo.get('sombra', 0)},{alinh},{round(largura*0.08)},{round(largura*0.08)},{margem},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    max_chars = estilo["max_caracteres"] * max(1, estilo.get("max_linhas", 1))
    if vertical:
        max_chars = min(max_chars, 22)
    caixa = (lambda t: t.upper()) if estilo.get("maiusculas") else (lambda t: t)
    destaque = cor_ass(estilo["cor_destaque"])
    eventos = []
    pal = [{**w, "inicio": w["inicio"] + deslocamento, "fim": w["fim"] + deslocamento} for w in palavras]
    if ate is not None:
        pal = [w for w in pal if w["inicio"] < ate]
    grupos = agrupar(pal, max_chars)
    for gi, g in enumerate(grupos):
        fim_grupo = g[-1]["fim"]
        prox = grupos[gi + 1][0]["inicio"] if gi + 1 < len(grupos) else None
        if prox is not None and prox - fim_grupo < 0.35:
            fim_grupo = prox
        else:
            fim_grupo += 0.25
        if estilo.get("modo") == "palavra":
            for wi, w in enumerate(g):
                fim_w = g[wi + 1]["inicio"] if wi + 1 < len(g) else fim_grupo
                partes = []
                for k, x in enumerate(g):
                    t = _esc(caixa(x["p"]))
                    partes.append(f"{{\\c{destaque}}}{t}{{\\r}}" if k == wi else t)
                eventos.append(f"Dialogue: 0,{_ts(w['inicio'])},{_ts(fim_w)},Padrao,,0,0,0,,{' '.join(partes)}")
        else:
            texto = _esc(caixa(" ".join(x["p"] for x in g)))
            eventos.append(f"Dialogue: 0,{_ts(g[0]['inicio'])},{_ts(fim_grupo)},Padrao,,0,0,0,,{texto}")
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(cabecalho + "\n".join(eventos) + "\n", encoding="utf-8")
    return destino
