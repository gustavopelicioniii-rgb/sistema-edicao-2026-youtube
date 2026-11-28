"""Verificação de exportação: ffprobe + decodificação completa + folha de quadros."""
from __future__ import annotations

from pathlib import Path

from .util import exigir, ffprobe, gravar_json, log, rodar


def verificar_arquivo(video: Path, tempos_quadros: list[float] | None = None, esperado: dict | None = None) -> dict:
    info = ffprobe(video)
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    r = rodar([exigir("ffmpeg"), "-v", "error", "-i", video, "-f", "null", "-"])
    erros = (r.stderr or "").strip()
    rel = {
        "arquivo": str(video),
        "duracao_s": round(float(info["format"]["duration"]), 3),
        "tamanho_mb": round(int(info["format"]["size"]) / 1e6, 2),
        "video": {"codec": v and v["codec_name"], "perfil": v and v.get("profile"), "largura": v and v["width"],
                  "altura": v and v["height"], "fps": v and v["r_frame_rate"], "pix_fmt": v and v.get("pix_fmt")},
        "audio": {"codec": a and a["codec_name"], "canais": a and a.get("channels"),
                  "taxa": a and a.get("sample_rate")} if a else None,
        "decodificacao_sem_erros": erros == "",
        "erros_decodificacao": erros[:2000],
    }
    checks = {
        "tem_video": v is not None,
        "tem_audio": a is not None,
        "h264": bool(v and v["codec_name"] == "h264"),
        "aac": bool(a and a["codec_name"] == "aac"),
        "decodifica": erros == "",
    }
    if esperado:
        if "largura" in esperado:
            checks["resolucao"] = bool(v and v["width"] == esperado["largura"] and v["height"] == esperado["altura"])
        if "duracao_max" in esperado:
            checks["duracao_max"] = rel["duracao_s"] <= esperado["duracao_max"] + 0.05
        if "duracao_min" in esperado:
            checks["duracao_min"] = rel["duracao_s"] >= esperado["duracao_min"] - 0.05
    rel["checks"] = checks
    rel["ok"] = all(checks.values())

    if tempos_quadros:
        folha = video.with_name(video.stem + "_quadros.jpg")
        _folha(video, tempos_quadros, folha)
        rel["folha_de_quadros"] = str(folha)
    gravar_json(video.with_name(video.stem + "_verificacao.json"), rel)
    estado = "OK" if rel["ok"] else "FALHOU"
    log(f"[verificar] {estado} {video.name}: {rel['duracao_s']}s {rel['video']['largura']}x{rel['video']['altura']} "
        f"{rel['video']['codec']}/{rel['audio'] and rel['audio']['codec']} checks={checks}")
    return rel


def verificar_episodio(ep, formato: str | None = None, arquivo: str | None = None) -> dict:
    """Verifica a exportação do episódio, com folha de quadros nos cartões e em alguns clipes."""
    from .episodio import FORMATOS
    from .util import duracao, ler_json
    tl = ler_json(ep.timeline)
    perfil = ep.perfil(tl["perfil"])
    formato = formato or perfil["formato"]
    alvo = Path(arquivo) if arquivo else ep.saida / f"{ep.nome}_{perfil['nome']}_{formato}.mp4"
    W, H = FORMATOS[formato]
    tempos = [(i["inicio"] + i["fim"]) / 2 for i in tl["video"] if i["tipo"] == "motion"]
    clipes = [i for i in tl["video"] if i["tipo"] == "clipe"]
    passo = max(1, len(clipes) // 8)
    tempos += [(i["inicio"] + i["fim"]) / 2 for i in clipes[::passo]][:8]
    d = duracao(alvo)
    tempos = sorted(t for t in tempos if t < d)
    return verificar_arquivo(alvo, tempos, {"largura": W, "altura": H})


def _folha(video: Path, tempos: list[float], destino: Path) -> None:
    from PIL import Image, ImageDraw
    import tempfile
    imgs = []
    with tempfile.TemporaryDirectory() as d:
        for i, t in enumerate(tempos):
            p = Path(d) / f"{i}.jpg"
            rodar([exigir("ffmpeg"), "-y", "-v", "error", "-ss", f"{t:.3f}", "-i", video, "-frames:v", "1",
                   "-vf", "scale=480:-2", p])
            im = Image.open(p).convert("RGB")
            ImageDraw.Draw(im).text((8, 8), f"{t:.1f}s", fill=(255, 255, 0))
            imgs.append(im)
    if not imgs:
        return
    cols = 4
    w, h = imgs[0].size
    rows = (len(imgs) + cols - 1) // cols
    folha = Image.new("RGB", (cols * w, rows * h), (20, 20, 20))
    for i, im in enumerate(imgs):
        folha.paste(im.resize((w, h)), ((i % cols) * w, (i // cols) * h))
    folha.save(destino, quality=88)
