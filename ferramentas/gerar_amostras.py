"""Gera mídia de TESTE claramente identificada (não é material real).

Uso: python ferramentas/gerar_amostras.py <pasta_do_episodio>
Cria:
  fontes/amostra_sintetica_a.mp4, _b.mp4  — vídeos 1080p com cortes internos e
                                            a marca "SYNTHETIC TEST FOOTAGE"
  musicas/teste-sintetico-pad.wav         — pad sintético discreto
"""
import subprocess
import sys
from pathlib import Path

FONTE = "C\\:/Windows/Fonts/arial.ttf"
MARCA = (f"drawtext=fontfile='{FONTE}':text='SYNTHETIC TEST FOOTAGE':x=40:y=40:fontsize=34:"
         "fontcolor=white@0.85:box=1:boxcolor=black@0.45:boxborderw=12")

PLANOS = {
    "a": [
        "gradients=s=1920x1080:r=30:c0=0x0b1d3a:c1=0x3a6ea5:c2=0xd9b25f:speed=0.015:d={d}",
        "mandelbrot=s=1920x1080:r=30:end_scale=0.3,trim=duration={d}",
        "gradients=s=1920x1080:r=30:c0=0x2b1a12:c1=0x8a5a2b:c2=0xf0e0c0:type=radial:speed=0.02:d={d}",
        "cellauto=s=1920x1080:r=30:rule=110,scale=1920:1080,trim=duration={d}",
    ],
    "b": [
        "life=s=480x270:r=30:mold=10:ratio=0.2:life_color=0xd9b25f:death_color=0x101820,scale=1920:1080:flags=neighbor,trim=duration={d}",
        "gradients=s=1920x1080:r=30:c0=0x000000:c1=0x1f3b5c:c2=0x9fb7c9:type=linear:speed=0.01:d={d}",
        "mandelbrot=s=1920x1080:r=30:start_x=-0.75:start_y=0.1:end_scale=0.05,trim=duration={d}",
        "gradients=s=1920x1080:r=30:c0=0x3d0c02:c1=0xc75b12:c2=0xffd27f:speed=0.03:d={d}",
    ],
}


def rodar(cmd):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(r.stderr[-2000:])


def main(ep: Path):
    (ep / "fontes").mkdir(parents=True, exist_ok=True)
    (ep / "musicas").mkdir(parents=True, exist_ok=True)
    for nome, planos in PLANOS.items():
        out = ep / "fontes" / f"amostra_sintetica_{nome}.mp4"
        if out.exists():
            continue
        cmd, partes = ["ffmpeg", "-y", "-v", "error"], []
        for i, src in enumerate(planos):
            cmd += ["-f", "lavfi", "-i", src.format(d=6)]
            partes.append(f"[{i}:v]format=yuv420p,setsar=1,fps=30[p{i}]")
        filtro = ";".join(partes) + ";" + "".join(f"[p{i}]" for i in range(len(planos))) + \
            f"concat=n={len(planos)}:v=1:a=0,{MARCA}[v]"
        cmd += ["-filter_complex", filtro, "-map", "[v]", "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p", out]
        rodar(cmd)
        print("gerado", out)
    pad = ep / "musicas" / "teste-sintetico-pad.wav"
    if not pad.exists():
        notas = [110.0, 164.81, 220.0, 277.18]
        cmd = ["ffmpeg", "-y", "-v", "error"]
        for f in notas:
            cmd += ["-f", "lavfi", "-i", f"sine=frequency={f}:duration=40:sample_rate=48000"]
        filtro = "".join(f"[{i}:a]" for i in range(len(notas))) + \
            f"amix=inputs={len(notas)},tremolo=f=0.2:d=0.4,aecho=0.8:0.7:120|300:0.3|0.2,lowpass=f=1800,volume=0.6[a]"
        rodar(cmd + ["-filter_complex", filtro, "-map", "[a]", "-ac", "2", pad])
        print("gerado", pad)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
