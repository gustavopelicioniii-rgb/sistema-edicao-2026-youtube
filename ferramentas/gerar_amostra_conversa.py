"""Gera uma AMOSTRA MONTADA de "conversa" para testar o enquadramento rosto_falante.

Uso: python ferramentas/gerar_amostra_conversa.py <video_com_uma_pessoa> <inicio_s> <cx_rosto> <saida.mp4>

Coloca a mesma pessoa duas vezes lado a lado (1920x1080). Em cada bloco de 4 s um lado
está em movimento (falando) e o outro congelado:  E | D | E  (gabarito: 0–4 s esquerda,
4–8 s direita, 8–12 s esquerda). O áudio é o original contínuo. Marca "AMOSTRA MONTADA
(TESTE)" em cada metade — não é uma conversa real.
"""
import subprocess
import sys

FONTE = "C\\:/Windows/Fonts/arial.ttf"
MARCA = (f"drawtext=fontfile='{FONTE}':text='AMOSTRA MONTADA (TESTE)':x=(w-tw)/2:y=30:fontsize=30:"
         "fontcolor=white@0.85:box=1:boxcolor=black@0.5:boxborderw=10")


def main(video, inicio, cx, saida):
    inicio, cx = float(inicio), float(cx)
    x = int(min(max(cx * 1920 - 480, 0), 960))
    meia = f"scale=1920:1080,crop=960:1080:{x}:0,setsar=1,fps=30"
    # blocos: (lado vivo, deslocamento do trecho vivo)
    blocos = [("E", 0.0), ("D", 1.0), ("E", 2.0)]
    filtros, ins = [], []
    for k, (vivo, desl) in enumerate(blocos):
        ins += ["-ss", f"{inicio + desl:.3f}", "-t", "4", "-i", video]
        filtros.append(f"[{k}:v]{meia},split[v{k}][f{k}]")
        filtros.append(f"[f{k}]trim=end_frame=1,loop=loop=119:size=1:start=0,setpts=N/30/TB[c{k}]")
        esq, dire = (f"[v{k}]", f"[c{k}]") if vivo == "E" else (f"[c{k}]", f"[v{k}]")
        filtros.append(f"{esq}{MARCA}[e{k}];{dire}{MARCA}[d{k}];[e{k}][d{k}]hstack,trim=duration=4,setpts=PTS-STARTPTS[b{k}]")
    filtros.append("".join(f"[b{k}]" for k in range(len(blocos))) + f"concat=n={len(blocos)}:v=1:a=0[v]")
    subprocess.run(["ffmpeg", "-y", "-v", "error", *ins, "-ss", f"{inicio:.3f}", "-t", "12", "-i", video,
                    "-filter_complex", ";".join(filtros), "-map", "[v]", "-map", f"{len(blocos)}:a",
                    "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", saida],
                   check=True)
    print("gerado", saida)


if __name__ == "__main__":
    main(*sys.argv[1:5])
