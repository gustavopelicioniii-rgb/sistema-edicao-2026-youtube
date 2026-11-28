"""Efeitos por clipe: movimento de câmera (zoom/deriva), velocidade e flash de entrada.

Tudo é opcional e vem do perfil (seção "efeitos") ou da própria timeline:
  item["movimento"]  = "zoom_in" | "zoom_out" | "punch" | "deriva_esq" | "deriva_dir" | "nenhum"
  item["velocidade"] = 1.0 (normal), 1.5 (acelerado), 0.75 (câmera lenta)
  item["flash"]      = true  -> o clipe entra com um clarão branco curto
"""
from __future__ import annotations

MOVIMENTOS = ("nenhum", "zoom_in", "zoom_out", "punch", "deriva_esq", "deriva_dir")


def filtro_movimento(mov: str | None, W: int, H: int, dur_s: float, zoom: float = 1.12) -> str:
    """Filtro FFmpeg aplicado a um quadro já em W×H. '' quando não há movimento."""
    if not mov or mov == "nenhum":
        return ""
    if mov not in MOVIMENTOS:
        raise ValueError(f"movimento desconhecido: {mov}")
    z = max(1.01, float(zoom))
    d = max(0.1, float(dur_s))
    if mov == "zoom_in":
        s = f"(1+{z - 1:.4f}*min(t/{d:.3f},1))"
    elif mov == "zoom_out":
        s = f"({z:.4f}-{z - 1:.4f}*min(t/{d:.3f},1))"
    else:
        s = f"{z:.4f}"
    x = "(iw-ow)/2"
    if mov == "deriva_esq":
        x = f"(iw-ow)*(1-min(t/{d:.3f},1))"
    elif mov == "deriva_dir":
        x = f"(iw-ow)*min(t/{d:.3f},1)"
    # escala 2x antes do recorte para o zoom não "tremer" em pixels inteiros
    return (f"scale={2 * W}:{2 * H}:flags=bicubic,"
            f"crop=w='trunc(iw/{s}/2)*2':h='trunc(ih/{s}/2)*2':x='{x}':y='(ih-oh)/2':exact=1,"
            f"scale={W}:{H}:flags=lanczos,setsar=1")


def filtro_flash(dur_s: float, flash_s: float = 0.25) -> str:
    f = min(float(flash_s), float(dur_s) / 3)
    return f"fade=t=in:st=0:d={f:.3f}:color=white" if f > 0.02 else ""


def atempo(v: float) -> str:
    """Cadeia atempo para qualquer velocidade (cada atempo aceita 0.5–2.0)."""
    v = float(v)
    partes = []
    while v > 2.0:
        partes.append("atempo=2.0")
        v /= 2.0
    while v < 0.5:
        partes.append("atempo=0.5")
        v /= 0.5
    partes.append(f"atempo={v:.4f}")
    return ",".join(partes)


def atribuir(itens: list[dict], cfg: dict) -> None:
    """Preenche movimento/velocidade/flash dos clipes conforme o perfil (não sobrescreve o que já existe)."""
    movs = [m for m in (cfg.get("movimentos") or []) if m]
    vel = float(cfg.get("velocidade", 1.0) or 1.0)
    flash = bool(cfg.get("flash_apos_motion"))
    anterior_motion, k = False, 0
    for item in sorted(itens, key=lambda i: i["inicio"]):
        if item["tipo"] != "clipe":
            anterior_motion = item["tipo"] == "motion"
            continue
        if movs and "movimento" not in item:
            item["movimento"] = movs[k % len(movs)]
        k += 1
        if vel != 1.0 and "velocidade" not in item:
            item["velocidade"] = vel
        if flash and anterior_motion and "flash" not in item:
            item["flash"] = True
        anterior_motion = False
