"""Shorts a partir do vídeo longo, com o método do yt-shorts (youtube-agent-skill, MIT):
um Short não é o melhor momento, é um trecho que sobrevive sem o resto do vídeo.

Regras aplicadas: começa num parágrafo inteiro (pensamento completo), termina no fim de um parágrafo (numa
frase, não no meio), dura de 20 a 58 s e é ranqueado pela nota do gancho da primeira frase. O vídeo vertical
(1080×1920, legendas para 9:16) é renderizado uma vez com o motor e cada Short é recortado dele, com um texto na
tela nos primeiros segundos. Saída: saida/short_1.mp4 … e a seção "Shorts" do publicacao.json / PUBLICAR.md.
"""
from __future__ import annotations

import re
from pathlib import Path

from .episodio import Episodio
from .util import ErroFluxo, exigir, gravar_json, ler_json, log, rodar_ffmpeg_com_progresso

FONTE = "C\\:/Windows/Fonts/impact.ttf"


def trechos_de_fala(ep: Episodio) -> list[dict]:
    """[{i, inicio, fim, texto, capitulo}] de cada parágrafo, no tempo do vídeo."""
    from .montagem import ler_roteiro
    from .narrador import tempos_validos
    pars = ler_roteiro(ep.roteiro)
    textos = [p["texto"] for p in pars]
    meta = ler_json(ep.trabalho / "narracao.json", {})
    caps = {}
    for i, p in enumerate(pars):
        for d in p["diretivas"]:
            if d["nome"] == "titulo" and d["args"]:
                caps[i] = d["args"][0]
    if tempos_validos(ep, textos) and meta.get("paragrafos"):
        return [{"i": k, "inicio": x["inicio"], "fim": x["fim"], "texto": textos[k], "capitulo": caps.get(k)}
                for k, x in enumerate(meta["paragrafos"])]
    tl = ler_json(ep.timeline)  # narração externa: usa os parágrafos da timeline
    inicio = {}
    for it in tl["video"]:
        if it.get("paragrafo"):
            inicio[it["paragrafo"] - 1] = min(inicio.get(it["paragrafo"] - 1, it["inicio"]), it["inicio"])
    ordem = sorted(inicio)
    return [{"i": k, "inicio": inicio[k], "fim": inicio[ordem[n + 1]] if n + 1 < len(ordem) else tl["duracao"],
             "texto": textos[k] if k < len(textos) else "", "capitulo": caps.get(k)} for n, k in enumerate(ordem)]


def candidatos(trechos: list[dict], min_s: float = 20, max_s: float = 58) -> list[dict]:
    from .ganchos import nota
    out = []
    for a in range(len(trechos)):
        for b in range(a, len(trechos)):
            ini = max(0.0, trechos[a]["inicio"] - 0.15)
            fim = trechos[b]["fim"] + 0.45
            dur = fim - ini
            if dur > max_s:
                break
            if dur < min_s:
                continue
            g = nota(trechos[a]["texto"])
            pontos = g["nota"] + (8 if 30 <= dur <= 50 else 0) + (4 if b > a else 0)
            out.append({"de": trechos[a]["i"], "ate": trechos[b]["i"], "inicio": round(ini, 2), "fim": round(fim, 2),
                        "duracao_s": round(dur, 2), "nota_gancho": g["nota"], "pontos": pontos,
                        "abertura": g["trecho"], "capitulo": trechos[a]["capitulo"]})
    return sorted(out, key=lambda c: -c["pontos"])


def escolher(cands: list[dict], n: int) -> list[dict]:
    escolhidos = []
    for c in cands:
        if all(c["fim"] <= e["inicio"] or c["inicio"] >= e["fim"] for e in escolhidos):
            escolhidos.append(c)
        if len(escolhidos) >= n:
            break
    return sorted(escolhidos, key=lambda c: c["inicio"])


def texto_tela(c: dict, dados: dict) -> str:
    """Texto dos 3 primeiros segundos: diferente da fala (o capítulo ou o texto da thumbnail), em até 2 linhas."""
    base = c.get("capitulo") or ""
    if not base and dados.get("titulos"):  # mesmo filtro da thumbnail: texto sem relação com o vídeo sai do título
        from .roteirista import texto_thumbnail
        base = texto_thumbnail((dados.get("thumbnail") or {}).get("texto") or "", dados["titulos"],
                               dados.get("paragrafos") or [])
    elif not base:
        base = (dados.get("thumbnail") or {}).get("texto") or ""
    palavras = base.replace("*", "").upper().split()[:6]
    if len(palavras) > 3:
        meio = (len(palavras) + 1) // 2
        return " ".join(palavras[:meio]) + "\n" + " ".join(palavras[meio:])
    return " ".join(palavras)


def titulo_short(c: dict, dados: dict) -> str:
    frase = re.split(r"(?<=[.!?…])\s+", c["abertura"].strip())[0].rstrip(".")
    if len(frase) > 70:
        frase = frase[:70].rsplit(" ", 1)[0] + "…"
    return f"{frase} #shorts"


def recortar(vertical: Path, c: dict, texto: str, destino: Path, pasta: Path, rotulo="Exportando Short") -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    d = c["duracao_s"]
    vf = "fade=t=in:st=0:d=0.15,fade=t=out:st={:.2f}:d=0.3".format(max(0.0, d - 0.3))
    for k, linha in enumerate(l for l in texto.split("\n") if l.strip()):  # uma linha por drawtext: cada uma centrada
        arq = pasta / f"{destino.stem}_{k}.txt"
        arq.write_text(linha.strip(), encoding="utf-8")
        vf += (f",drawtext=fontfile='{FONTE}':textfile='{arq.name}':fontsize=92:fontcolor=white:borderw=7:"
               f"bordercolor=black:x=(w-text_w)/2:y=h*0.10+{k * 104}:enable='lt(t,3)'")
    af = "afade=t=in:st=0:d=0.1,afade=t=out:st={:.2f}:d=0.3".format(max(0.0, d - 0.3))
    tmp = pasta / f"{destino.stem}.tmp.mp4"
    rodar_ffmpeg_com_progresso([exigir("ffmpeg"), "-y", "-v", "error", "-ss", f"{c['inicio']:.3f}", "-i", str(vertical), "-t", f"{d:.3f}",
           "-vf", vf, "-af", af, "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(tmp)], d, rotulo, cwd=pasta)
    tmp.replace(destino)


def gerar(ep: Episodio) -> list[dict]:
    from .publicacao import publicar_md
    from .render import render
    from .verificar import verificar_arquivo
    perfil = ep.perfil()
    cfg = {"quantidade": 2, "min_s": 20, "max_s": 58, **(perfil["estudio"].get("shorts") or {})}
    n = int(cfg["quantidade"])
    if n <= 0:
        log("[shorts] desligado no perfil (estudio.shorts.quantidade = 0)")
        return []
    dados = ler_json(ep.pasta / "roteiro.json", {}) if (ep.pasta / "roteiro.json").exists() else {}
    escolhidos = escolher(candidatos(trechos_de_fala(ep), float(cfg["min_s"]), float(cfg["max_s"])), n)
    if not escolhidos:
        log("[shorts] nenhum trecho de parágrafos inteiros cabe entre "
            f"{cfg['min_s']} e {cfg['max_s']} s: sem Shorts neste vídeo")
        return []
    log(f"[shorts] {len(escolhidos)} trecho(s): renderizando a versão vertical (reaproveita o cache de segmentos)")
    vertical = render(ep, "vertical")
    saidas = []
    for k, c in enumerate(escolhidos, 1):
        destino = ep.saida / f"short_{k}.mp4"
        recortar(vertical, c, texto_tela(c, dados), destino, ep.trabalho / "shorts",
                 f"Exportando (Short {k} de {len(escolhidos)})")
        rel = verificar_arquivo(destino, None, {"largura": 1080, "altura": 1920, "duracao_max": 60})
        if not rel["ok"]:
            raise ErroFluxo(f"{destino.name} falhou na verificação: {rel['checks']}")
        saidas.append({"arquivo": str(destino), "inicio": c["inicio"], "fim": c["fim"], "duracao_s": c["duracao_s"],
                       "paragrafos": [c["de"] + 1, c["ate"] + 1], "nota_gancho": c["nota_gancho"],
                       "titulo": titulo_short(c, dados), "texto_tela": texto_tela(c, dados).replace("\n", " ")})
        log(f"[shorts] {destino.name}: {c['inicio']:.1f}–{c['fim']:.1f}s ({c['duracao_s']:.0f}s), gancho {c['nota_gancho']}")
    p_json = ep.saida / "publicacao.json"
    if p_json.exists():
        p = ler_json(p_json)
        p["shorts"] = saidas
        gravar_json(p_json, p)
        (ep.saida / "PUBLICAR.md").write_text(publicar_md(p), encoding="utf-8")
    return saidas
