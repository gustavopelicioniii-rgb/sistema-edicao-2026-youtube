"""Download (yt-dlp) e registro das fontes de um episódio.

As fontes originais nunca são alteradas: downloads vão para fontes/baixados/,
arquivos locais são apenas referenciados (fontes.txt) ou lidos de fontes/.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .episodio import Episodio
from .util import ErroFluxo, exigir, ffprobe, gravar_json, ler_json, log, rodar, slug

EXT_VIDEO = {".mp4", ".mkv", ".mov", ".webm", ".m4v", ".avi"}


def ler_links(ep: Episodio, com_trechos: bool = False) -> list:
    """Linhas de links.txt. Formato:  URL   ou   URL | 1:20-1:35, 3:02-3:10   (só esses trechos)."""
    if not ep.links.exists():
        return []
    from .youtube import seg
    out = []
    for linha in ep.links.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#"):
            continue
        url, _, resto = linha.partition("|")
        trechos = []
        for t in filter(None, (x.strip() for x in resto.split(","))):
            a, sep, b = t.partition("-")
            if not sep:
                raise ErroFluxo(f"trecho inválido em links.txt: '{t}' (use 1:20-1:35)")
            trechos.append((seg(a), seg(b)))
        out.append({"url": url.strip(), "trechos": trechos} if com_trechos else url.strip())
    return out


def baixar(ep: Episodio, limite: int | None = None, altura_max: int = 1080, margem: float = 0.0) -> list[Path]:
    """Baixa os links de links.txt. Com trechos, baixa só esses pedaços (o YouTube envia só o intervalo).
    Vídeos inteiros já baixados (arquivo de controle) e trechos já existentes são pulados."""
    ytdlp = exigir("yt-dlp")
    exigir("ffmpeg")
    ep.garantir_pastas()
    links = ler_links(ep, com_trechos=True)
    if not links:
        raise ErroFluxo(f"nenhum link em {ep.links}")
    if limite:
        links = links[:limite]
    controle = ep.trabalho / "baixados.txt"
    formato = f"bv*[height<={altura_max}][ext=mp4]+ba[ext=m4a]/bv*[height<={altura_max}]+ba/b[height<={altura_max}]/b"
    for i, lk in enumerate(links, 1):
        url, trechos = lk["url"], lk["trechos"]
        log(f"[baixar] {i}/{len(links)} {url}" + (f" ({len(trechos)} trecho(s))" if trechos else ""))
        cmd = [ytdlp, url, "-f", formato, "--merge-output-format", "mp4", "--write-info-json",
               "--no-playlist", "--no-overwrites", "--restrict-filenames"]
        if trechos:
            # um arquivo por trecho: <id>_<inicio>-<fim>.mp4 (segundos); corte exato nos tempos pedidos
            for a, b in trechos:
                cmd += ["--download-sections", f"*{max(0.0, a - margem):.2f}-{b + margem:.2f}"]
            cmd += ["--force-keyframes-at-cuts",
                    "-o", str(ep.baixados_dir / "%(id)s_%(section_start)d-%(section_end)d.%(ext)s")]
        else:
            cmd += ["-o", str(ep.baixados_dir / "%(id)s.%(ext)s"), "--download-archive", str(controle)]
        try:
            rodar(cmd, silencioso=False)
        except ErroFluxo as e:
            log(f"[baixar] FALHOU {url}: {e}")
            continue
    baixados = sorted(ep.baixados_dir.glob("*.mp4"))
    log(f"[baixar] {len(baixados)} arquivo(s) em {ep.baixados_dir}")
    return baixados


def registrar_fontes(ep: Episodio) -> dict:
    """Monta trabalho/fontes.json com id -> metadados de cada vídeo disponível."""
    ep.garantir_pastas()
    candidatos: list[tuple[str | None, Path, str]] = []
    # 1) referências locais (não copiadas)
    if ep.fontes_txt.exists():
        for linha in ep.fontes_txt.read_text(encoding="utf-8").splitlines():
            linha = linha.strip()
            if not linha or linha.startswith("#"):
                continue
            ident = None
            m = re.match(r"^([A-Za-z0-9_-]+)\s*=\s*(.+)$", linha)
            if m:  # formato id=caminho (caminhos relativos partem da pasta do episódio)
                ident, linha = m.group(1), m.group(2).strip()
            p = Path(linha)
            if not p.is_absolute():
                p = (ep.pasta / p).resolve()
            if not p.exists():
                log(f"[fontes] AVISO: não encontrado: {p}")
                continue
            candidatos.append((ident, p, "local"))
    # 2) arquivos dentro de fontes/ (exceto baixados)
    cadastrados = {p.resolve() for _,p,_ in candidatos}
    for f in sorted(ep.fontes_dir.glob("*")):
        if f.suffix.lower() in EXT_VIDEO and f.resolve() not in cadastrados:
            candidatos.append((None, f, "local"))
    # 3) downloads do yt-dlp
    for f in sorted(ep.baixados_dir.glob("*")):
        if f.suffix.lower() in EXT_VIDEO:
            candidatos.append((None, f, "youtube"))

    fontes = {}
    for ident, p, origem in candidatos:
        fid = ident or slug(p.stem)[:24]
        base, n = fid, 2
        while fid in fontes:
            fid = f"{base}_{n}"
            n += 1
        info = ffprobe(p)
        v = next((s for s in info["streams"] if s.get("codec_type") == "video"), None)
        if not v:
            log(f"[fontes] sem vídeo, ignorado: {p}")
            continue
        meta = {"caminho": str(p), "origem": origem, "duracao": float(info["format"]["duration"]),
                "largura": v.get("width"), "altura": v.get("height")}
        if origem == "youtube":
            info_json = p.with_suffix(".info.json")
            if info_json.exists():
                ij = json.loads(info_json.read_text(encoding="utf-8"))
                meta.update({"url": ij.get("webpage_url"), "titulo_original": ij.get("title"),
                             "canal": ij.get("uploader")})
                if ij.get("section_start") is not None:
                    meta["trecho_original"] = [ij.get("section_start"), ij.get("section_end")]
        fontes[fid] = meta
    if not fontes:
        raise ErroFluxo("nenhuma fonte de vídeo: use links.txt + 'baixar', coloque vídeos em fontes/ ou liste em fontes.txt")
    gravar_json(ep.trabalho / "fontes.json", fontes)
    log(f"[fontes] {len(fontes)} fonte(s): {', '.join(fontes)}")
    return fontes


def fontes_registradas(ep: Episodio) -> dict:
    return ler_json(ep.trabalho / "fontes.json")
