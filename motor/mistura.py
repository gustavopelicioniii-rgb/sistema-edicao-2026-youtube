"""Mistura de vídeo e imagem: quanto do tempo de tela vai para imagens (as suas e/ou geradas por IA).

Configuração (perfil do canal, ou só de um episódio em episodio.json > sobrescrever_perfil):
    "estudio": {"midia": {"mistura": {"imagens_pct": 50, "origem_imagens": "usuario_e_ia"}}}

- imagens_pct: 0 a 100 = parte do tempo de tela em imagens; null = automático (o comportamento antigo:
  vídeos de banco primeiro, IA só completa o que faltou);
- origem_imagens: "usuario_e_ia" (suas imagens primeiro, a IA completa), "usuario" (só as suas) ou "ia" (só IA).

Duas etapas usam a mistura:
- mídia (banco.preparar): reparte o material de cada parágrafo entre imagens e vídeos na proporção pedida;
- montagem (montagem.montar): cada take escolhe imagem ou vídeo para manter o tempo de tela perto da %.
Se faltar um dos tipos (sem cota de IA, poucas imagens suas, banco sem resultado), o outro completa.
"""
from __future__ import annotations

from .util import ErroFluxo

ORIGENS = ("usuario_e_ia", "usuario", "ia")
PREFIXOS_IMAGEM = ("us_", "ia_")


def config(perfil: dict) -> dict | None:
    """{'pct': 0..1, 'origem': ...} ou None (automático)."""
    m = ((perfil.get("estudio") or {}).get("midia") or {}).get("mistura") or {}
    pct = m.get("imagens_pct")
    if pct is None or pct == "":
        return None
    try:
        pct = float(pct)
    except (TypeError, ValueError) as e:
        raise ErroFluxo(f"mistura.imagens_pct inválido: {pct!r} (use 0 a 100)") from e
    origem = m.get("origem_imagens") or "usuario_e_ia"
    if origem not in ORIGENS:
        raise ErroFluxo(f"mistura.origem_imagens inválido: {origem!r} ({', '.join(ORIGENS)})")
    return {"pct": max(0.0, min(100.0, pct)) / 100, "origem": origem}


def assinatura(m: dict | None) -> str | None:
    return None if m is None else f"{round(m['pct'] * 100)}:{m['origem']}"


def eh_imagem(fonte: str) -> bool:
    return fonte.startswith(PREFIXOS_IMAGEM)


def usa_ia(m: dict | None) -> bool:
    return m is None or m["origem"] in ("usuario_e_ia", "ia")


def usa_usuario(m: dict | None) -> bool:
    return m is None or m["origem"] in ("usuario_e_ia", "usuario")


def distribuir(precisas: dict[int, int], pct: float) -> dict[int, int]:
    """Quantas imagens cada parágrafo recebe, somando ~pct do total (o resto fracionário passa adiante)."""
    out, sobra = {}, 0.0
    for i in sorted(precisas):
        alvo = precisas[i] * pct + sobra
        n = max(0, min(precisas[i], int(alvo + 0.5)))
        sobra = alvo - n
        out[i] = n
    return out


def quer_imagem(t_img: float, t_total: float, dur: float, pct: float) -> bool:
    """O próximo take (dur s) deve ser imagem? Escolhe o que deixa a fração de imagens mais perto de pct."""
    if pct <= 0:
        return False
    if pct >= 1:
        return True
    tot = t_total + dur
    return abs((t_img + dur) / tot - pct) <= abs(t_img / tot - pct)


def resumo(itens: list[dict], m: dict | None) -> dict:
    """Tempo de tela real de imagens × vídeos nos clipes da timeline."""
    t_img = sum(i["fim"] - i["inicio"] for i in itens if i.get("tipo") == "clipe" and eh_imagem(i.get("fonte", "")))
    t_tot = sum(i["fim"] - i["inicio"] for i in itens if i.get("tipo") == "clipe")
    return {"alvo_imagens_pct": None if m is None else round(m["pct"] * 100),
            "origem_imagens": None if m is None else m["origem"],
            "imagens_pct": round(100 * t_img / t_tot, 1) if t_tot else 0.0,
            "imagens_s": round(t_img, 2), "clipes_s": round(t_tot, 2)}
