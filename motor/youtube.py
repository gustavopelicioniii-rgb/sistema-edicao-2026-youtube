"""Ler o YouTube sem baixar vídeo: pesquisa por visualizações e leitura de um vídeo
(metadados, capítulos, trechos mais repetidos e transcrição com tempos).

Nada aqui baixa imagem. O resultado serve para planejar o roteiro e escolher trechos,
que depois são baixados com `links.txt` no formato  URL | 1:20-1:35, 3:02-3:10.
"""
from __future__ import annotations

import json
import re
import urllib.parse
from pathlib import Path

from .episodio import Episodio
from .util import ErroFluxo, exigir, gravar_json, log, rodar

# filtros da busca do YouTube (parâmetro sp): ordenar por visualizações, só vídeos
SP_VIEWS_VIDEO = "CAMSAhAB"


def hms(s: float | None) -> str:
    if s is None:
        return "?"
    s = int(round(s))
    h, r = divmod(s, 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def seg(txt: str) -> float:
    """'1:02:03' | '2:05' | '125' | '125.5' -> segundos."""
    partes = txt.strip().split(":")
    try:
        v = 0.0
        for p in partes:
            v = v * 60 + float(p)
        return v
    except ValueError:
        raise ErroFluxo(f"tempo inválido: '{txt}' (use 1:20, 01:02:03 ou segundos)")


def _json(cmd: list) -> dict:
    r = rodar(cmd)
    return json.loads(r.stdout)


# ------------------------------------------------------------------ pesquisa
def pesquisar(termo: str, top: int = 20, ordem: str = "views") -> list[dict]:
    ytdlp = exigir("yt-dlp")
    if ordem == "views":
        url = f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(termo)}&sp={SP_VIEWS_VIDEO}"
    else:
        url = f"ytsearch{top}:{termo}"
    d = _json([ytdlp, url, "--flat-playlist", "-J", "--playlist-end", str(top), "--extractor-args",
               "youtube:lang=en"])
    out = []
    for e in d.get("entries") or []:
        if not e or e.get("ie_key", "Youtube") != "Youtube":
            continue
        out.append({"id": e.get("id"), "titulo": e.get("title"), "canal": e.get("channel") or e.get("uploader"),
                    "views": e.get("view_count"), "duracao": e.get("duration"),
                    "url": e.get("url") or f"https://www.youtube.com/watch?v={e.get('id')}"})
    return out


# ------------------------------------------------------------------ leitura de um vídeo
def _picos(heatmap: list[dict] | None, n: int = 8, largura: float = 20.0) -> list[dict]:
    """Janelas mais repetidas (heatmap do YouTube), sem sobreposição."""
    if not heatmap:
        return []
    pts = sorted(heatmap, key=lambda h: -h["value"])
    escolhidos = []
    for h in pts:
        c = (h["start_time"] + h["end_time"]) / 2
        if all(abs(c - e["centro"]) >= largura for e in escolhidos):
            escolhidos.append({"centro": c, "inicio": max(0.0, c - largura / 2), "fim": c + largura / 2,
                               "intensidade": round(h["value"], 3)})
        if len(escolhidos) >= n:
            break
    return sorted(escolhidos, key=lambda e: e["inicio"])


def _vtt(caminho: Path) -> list[dict]:
    """Legenda VTT (inclusive automática, que repete linhas) -> [{inicio, texto}] sem repetição."""
    linhas, ini, vistos = [], None, set()
    for bruta in caminho.read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"(\d+:\d+:\d+\.\d+|\d+:\d+\.\d+) -->", bruta)
        if m:
            ini = seg(m.group(1))
            continue
        t = re.sub(r"<[^>]+>", "", bruta).strip()
        if not t or ini is None or t in ("WEBVTT",) or t.startswith(("Kind:", "Language:")):
            continue
        if t in vistos:
            continue
        vistos.add(t)
        linhas.append({"inicio": round(ini, 2), "texto": t})
    return linhas


def ler_video(url: str, pasta: Path, idiomas: str = "en,en-orig,en-US,pt,pt-BR,pt-orig") -> dict:
    ytdlp = exigir("yt-dlp")
    pasta.mkdir(parents=True, exist_ok=True)
    info = _json([ytdlp, url, "-J", "--skip-download", "--no-playlist"])
    vid = info["id"]
    # idiomas exatos: curingas (pt.*) pedem dezenas de traduções automáticas e o YouTube responde 429
    try:
        rodar([ytdlp, url, "--skip-download", "--no-playlist", "--write-subs", "--write-auto-subs",
               "--sub-langs", idiomas, "--sub-format", "vtt", "--sleep-subtitles", "1",
               "-o", str(pasta / f"{vid}.%(ext)s")])
    except ErroFluxo as e:
        log(f"[ler] legenda incompleta para {vid} (segue com o que veio): {str(e)[-160:]}")
    legendas = sorted(pasta.glob(f"{vid}*.vtt"), key=lambda p: (".orig" in p.name, "-" in p.stem.split(".")[-1], p.name))
    transcricao = _vtt(legendas[0]) if legendas else []
    res = {
        "id": vid, "url": info.get("webpage_url"), "titulo": info.get("title"), "canal": info.get("channel"),
        "views": info.get("view_count"), "likes": info.get("like_count"), "duracao": info.get("duration"),
        "publicado": info.get("upload_date"), "idioma": info.get("language"),
        "descricao": (info.get("description") or "")[:1500],
        "capitulos": [{"inicio": c["start_time"], "fim": c["end_time"], "titulo": c["title"]}
                      for c in info.get("chapters") or []],
        "mais_repetidos": _picos(info.get("heatmap")),
        "legenda_arquivo": legendas[0].name if legendas else None,
        "transcricao": transcricao,
    }
    gravar_json(pasta / f"{vid}.leitura.json", res)
    (pasta / f"{vid}.leitura.md").write_text(resumo_md(res), encoding="utf-8")
    return res


def resumo_md(r: dict, max_linhas: int = 400) -> str:
    out = [f"# {r['titulo']}", "",
           f"- canal: {r['canal']} · views: {r['views']:,} · duração: {hms(r['duracao'])} · publicado: {r['publicado']}"
           if r.get("views") is not None else f"- canal: {r['canal']} · duração: {hms(r['duracao'])}",
           f"- url: {r['url']}", ""]
    if r["capitulos"]:
        out += ["## Capítulos", *[f"- {hms(c['inicio'])}–{hms(c['fim'])} {c['titulo']}" for c in r["capitulos"]], ""]
    if r["mais_repetidos"]:
        out += ["## Mais repetidos (heatmap do YouTube)",
                *[f"- {hms(p['inicio'])}–{hms(p['fim'])} (intensidade {p['intensidade']})" for p in r["mais_repetidos"]], ""]
    else:
        out += ["## Mais repetidos", "- o YouTube não publicou o gráfico para este vídeo", ""]
    if r["transcricao"]:
        out += [f"## Transcrição ({r['legenda_arquivo']})"]
        bloco, ini = [], None
        for ln in r["transcricao"][:max_linhas * 3]:
            if ini is None:
                ini = ln["inicio"]
            bloco.append(ln["texto"])
            if ln["inicio"] - ini >= 15:
                out.append(f"- [{hms(ini)}] {' '.join(bloco)}")
                bloco, ini = [], None
        if bloco:
            out.append(f"- [{hms(ini)}] {' '.join(bloco)}")
    else:
        out += ["## Transcrição", "- sem legenda disponível (vídeo sem fala ou sem legenda automática)"]
    return "\n".join(out) + "\n"


def ler(ep: Episodio, url: str | None = None) -> list[dict]:
    from .fontes import ler_links
    alvos = [url] if url else [lk["url"] for lk in ler_links(ep, com_trechos=True)]
    if not alvos:
        raise ErroFluxo(f"nenhum link em {ep.links} (ou passe --url)")
    pasta = ep.trabalho / "leitura"
    res = []
    for u in alvos:
        log(f"[ler] {u}")
        try:
            r = ler_video(u, pasta)
        except ErroFluxo as e:
            log(f"[ler] FALHOU {u}: {e}")
            continue
        log(f"[ler] {r['titulo']} — {hms(r['duracao'])}, {len(r['capitulos'])} capítulos, "
            f"{len(r['mais_repetidos'])} picos, {len(r['transcricao'])} linhas -> trabalho/leitura/{r['id']}.leitura.md")
        res.append(r)
    return res
