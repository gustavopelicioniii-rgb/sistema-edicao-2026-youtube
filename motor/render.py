"""Renderiza a partir de timeline.json (sem baixar nem analisar nada).

Cada item vira um segmento em cache (trabalho/segmentos/<formato>/<id>_<hash>.mp4).
O hash inclui fonte, entrada, duração, formato e estilo: trocar um take
re-renderiza só aquele segmento. Depois: concat -> legendas -> mixagem -> MP4.
"""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from .episodio import FORMATOS, Episodio
from .fontes import fontes_registradas
from .legendas import gerar_ass
from .util import (MOTION, ErroFluxo, assinatura_arquivo, exigir, ffprobe, gravar_json, hash_curto, ler_json, log,
                   progresso, rodar, rodar_ffmpeg_com_progresso)

CODEC_SEG = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p",
             "-video_track_timescale", "15360", "-an"]


def _filtro_quadro(W: int, H: int, fps: int, enquadramento: str) -> str:
    if H > W and enquadramento == "fundo_desfocado":
        return (f"split[a][b];[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                f"boxblur=24:2,eq=brightness=-0.12[bg];[b]scale={W}:-2[fg];"
                f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1,fps={fps},format=yuv420p")
    return f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps={fps},format=yuv420p"


def _enquadramento_item(ep, item, fonte, n, fps, perfil) -> dict:
    """Enquadramento do item: o da timeline (editável) ou calculado agora (com cache)."""
    from . import enquadramento
    e = item.get("enquadramento")
    if e and e.get("trechos") and (e.get("origem") == "manual" or enquadramento.vale_para(e, item)):
        return e
    cfg = perfil["vertical"]["rosto"]
    calc = enquadramento.calcular(Path(fonte["caminho"]), float(item["entrada"]), n / fps, cfg,
                                  ep.trabalho / "enquadramento")
    return {**calc, **enquadramento.marca(item)}


def _filtro_rosto(ep, item, fonte, n, W, H, fps, perfil) -> tuple[str, dict]:
    from . import enquadramento
    from .util import ffprobe
    info = ffprobe(Path(fonte["caminho"]))
    v = next((s for s in info["streams"] if s.get("codec_type") == "video"), {})
    sw, sh = int(v.get("width", 1920)), int(v.get("height", 1080))
    larg = int(round(sw * H / sh / 2) * 2)
    cfg = perfil["vertical"]["rosto"]
    e = _enquadramento_item(ep, item, fonte, n, fps, perfil)
    expr = enquadramento.expressao_x(e["trechos"], larg, W, cfg["transicao"], float(cfg["transicao_s"]))
    if expr is None or larg < W:
        return _filtro_quadro(W, H, fps, cfg["sem_rosto"]), e
    return (f"setpts=PTS-STARTPTS,scale={larg}:{H},crop=w={W}:h={H}:x='{expr}':y=0,"
            f"setsar=1,fps={fps},format=yuv420p"), e


def _seg_clipe(ep, item, fonte, n, W, H, fps, perfil, efeitos, pasta) -> Path:
    trans = efeitos.get("transicao", "corte")
    ts = float(efeitos.get("transicao_s", 0) or 0)
    enq = perfil["vertical"]["enquadramento"] if H > W else "horizontal"
    vf_base, extra = None, None
    if enq == "rosto_falante":
        vf_base, extra = _filtro_rosto(ep, item, fonte, n, W, H, fps, perfil)
    from .efeitos import filtro_flash, filtro_movimento
    cfg_ef = perfil.get("efeitos", {})
    mov, vel, flash = item.get("movimento"), float(item.get("velocidade", 1.0) or 1.0), bool(item.get("flash"))
    chave = {"fonte": assinatura_arquivo(Path(fonte["caminho"])), "entrada": item["entrada"], "n": n,
             "W": W, "H": H, "fps": fps, "trans": trans, "ts": ts, "enq": enq, "rosto": extra, "v": 2}
    if mov or vel != 1.0 or flash:  # chave antiga intacta quando não há efeito (cache continua valendo)
        chave["ef"] = {"mov": mov, "vel": vel, "flash": flash, "zoom": cfg_ef.get("zoom", 1.12),
                       "fs": cfg_ef.get("flash_s", 0.25)}
    out = pasta / f"{item['id']}_{hash_curto(chave)}.mp4"
    if out.exists():
        log(f"[render] {item['id']} recuperado do cache")
        return out
    vf = vf_base or _filtro_quadro(W, H, fps, enq)
    if vel != 1.0:
        vf = f"setpts=(PTS-STARTPTS)/{vel:.4f}," + vf
    fm = filtro_movimento(mov, W, H, n / fps, cfg_ef.get("zoom", 1.12))
    if fm:
        vf += "," + fm
    vf += ",tpad=stop_mode=clone:stop_duration=5"
    if flash:
        vf += "," + filtro_flash(n / fps, cfg_ef.get("flash_s", 0.25))
    if trans == "fade" and ts > 0 and n / fps > 2 * ts:
        vf += f",fade=t=in:st=0:d={ts},fade=t=out:st={n / fps - ts:.3f}:d={ts}"
    tmp = out.with_suffix(".tmp.mp4")
    rodar([exigir("ffmpeg"), "-y", "-v", "error", "-ss", f"{item['entrada']:.3f}", "-i", fonte["caminho"],
           "-filter_complex", vf, "-frames:v", n, "-r", fps, *CODEC_SEG, tmp])
    tmp.replace(out)
    return out


def _seg_preto(n, W, H, fps, pasta, cor="black") -> Path:
    out = pasta / f"preto_{n}_{W}x{H}_{fps}.mp4"
    if not out.exists():
        rodar([exigir("ffmpeg"), "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c={cor}:s={W}x{H}:r={fps}",
               "-frames:v", n, *CODEC_SEG, out])
    return out


def _remotion(template: str, props_json: Path, public_dir: Path, out: Path) -> None:
    cli = MOTION / "node_modules" / "@remotion" / "cli" / "remotion-cli.js"
    if not cli.exists():
        raise ErroFluxo("Remotion não instalado: rode 'npm install' em fluxo-video/motion")
    rodar([exigir("node"), cli, "render", "src/index.ts", template, out, f"--props={props_json}",
           f"--public-dir={public_dir}", "--muted", "--log=error", "--concurrency=50%"], cwd=MOTION)


def _hash_templates() -> str:
    """Muda quando o código dos templates muda, invalidando o cache de motion."""
    arquivos = sorted(p for p in (MOTION / "src").rglob("*") if p.is_file())
    return hash_curto({p.relative_to(MOTION).as_posix(): assinatura_arquivo(p) | {"ns": p.stat().st_mtime_ns}
                       for p in arquivos})


def _seg_motion(ep, item, fontes, n, W, H, fps, perfil, pasta) -> Path:
    from .habilidades import preparar_item
    if "habilidade" in item:
        item = preparar_item(item, fontes)
    midias = item.get("midias", {})
    assinaturas = {}
    for slot, ref in midias.items():
        fonte = fontes.get(ref["fonte"])
        if not fonte or not Path(fonte["caminho"]).is_file():
            raise ErroFluxo(f"{item['id']}: fonte '{ref['fonte']}' indisponível")
        arquivo = Path(fonte["caminho"])
        assinaturas[slot] = {**ref, "arquivo": assinatura_arquivo(arquivo), "ns": arquivo.stat().st_mtime_ns}
    lut = None
    if item.get("habilidade") == "cor":
        nome = item["props"]["arquivo"]
        lut = MOTION / "luts" / nome
        if Path(nome).name != nome or not lut.is_file():
            raise ErroFluxo("LUT não disponível no catálogo local")
    chave = {"template": item["template"], "codigo": _hash_templates(), "props": item.get("props", {}),
             "n": n, "W": W, "H": H, "fps": fps, "tema": perfil["identidade"], "midias": assinaturas,
             "lut": lut.read_text() if lut else None}
    out = pasta / f"{item['id']}_{hash_curto(chave)}.mp4"
    if out.exists():
        log(f"[render] {item['id']} recuperado do cache")
        return out
    dur = n / fps
    props = {**item.get("props", {}), "largura": W, "altura": H, "fps": fps,
             "duracao_s": dur, "tema": perfil["identidade"]}
    with tempfile.TemporaryDirectory(dir=pasta) as tmp:
        trabalho = Path(tmp)
        pub = trabalho / "public"
        pub.mkdir()
        for nome, ref in midias.items():
            fonte = Path(fontes[ref["fonte"]]["caminho"])
            # Nomes internos independem do texto da timeline.
            arq = pub / f"midia-{len(list(pub.iterdir()))}.mp4"
            if nome == "primeiro_plano" and item.get("habilidade") == "parallax_foto":
                arq = arq.with_suffix(".png")
                rodar([exigir("ffmpeg"), "-v", "error", "-i", fonte, "-frames:v", 1, arq])
            else:
                rodar([exigir("ffmpeg"), "-v", "error", "-ss", ref.get("entrada", 0), "-i", fonte,
                       "-vf", f"scale=1280:-2,fps={fps},tpad=stop_mode=clone:stop={n + fps}",
                       "-t", f"{dur + 0.5:.3f}", "-an", "-c:v", "libx264", "-preset", "veryfast",
                       "-pix_fmt", "yuv420p", arq])
            props[nome] = {"arquivo": arq.name}
        props_json = trabalho / "props.json"
        gravar_json(props_json, props)
        bruto = trabalho / "remotion.mp4"
        log(f"[render] Remotion {item['template']} ({item['id']}, {dur:.2f}s)")
        _remotion(item["template"], props_json, pub, bruto)
        vf = f"scale={W}:{H},setsar=1,fps={fps},format=yuv420p,tpad=stop_mode=clone:stop_duration=2"
        if lut:
            shutil.copyfile(lut, trabalho / "cor.cube")
            vf = "lut3d=file=cor.cube," + vf
        final = trabalho / "segmento.mp4"
        rodar([exigir("ffmpeg"), "-v", "error", "-i", bruto, "-vf", vf, "-frames:v", n,
               "-r", fps, *CODEC_SEG, final], cwd=trabalho)
        final.replace(out)
    return out


def _audio_das_fontes(partes, fps, pasta: Path, volume_db: float) -> Path:
    """Som original de cada clipe, no mesmo tempo do vídeo (silêncio em motion/preto).
    Cada pedaço tem exatamente n/fps s (cache por pedaço); bordas com fade de 15 ms contra estalos."""
    pasta.mkdir(parents=True, exist_ok=True)
    arquivos = []
    from .efeitos import atempo
    for fonte, entrada, n, vol_item, *resto in partes:
        vel = float(resto[0]) if resto and resto[0] else 1.0
        d = n / fps
        vol = volume_db if vol_item is None else float(vol_item)
        if fonte is None:
            chave = {"silencio": n, "fps": fps}
        else:
            chave = {"f": assinatura_arquivo(Path(fonte)), "e": round(entrada, 3), "n": n, "fps": fps, "v": vol}
            if vel != 1.0:
                chave["vel"] = vel
        out = pasta / f"a_{hash_curto(chave)}.wav"
        if not out.exists():
            amostras = int(round(d * 48000))
            if fonte is None:
                cmd = [exigir("ffmpeg"), "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
                af = "anull"
            else:
                cmd = [exigir("ffmpeg"), "-y", "-v", "error", "-ss", f"{entrada:.3f}", "-i", fonte, "-vn"]
                fd = min(0.015, d / 4)
                af = (("" if vel == 1.0 else atempo(vel) + ",") +
                      f"aresample=48000,aformat=channel_layouts=stereo,volume={vol:.2f}dB,"
                      f"afade=t=in:st=0:d={fd:.3f},afade=t=out:st={max(0.0, d - fd):.3f}:d={fd:.3f}")
            cmd += ["-af", f"{af},apad,atrim=end_sample={amostras}", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", out]
            try:
                rodar(cmd)
            except ErroFluxo:  # fonte sem áudio: silêncio do mesmo tamanho
                rodar([exigir("ffmpeg"), "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                       "-af", f"atrim=end_sample={amostras}", "-c:a", "pcm_s16le", out])
        arquivos.append(out)
    lista = pasta / "lista.txt"
    lista.write_text("".join(f"file '{a.as_posix()}'\n" for a in arquivos), encoding="utf-8")
    final = pasta / "fontes_mix.wav"
    rodar([exigir("ffmpeg"), "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lista, "-c", "copy", final])
    return final


def _db(x) -> str:
    return f"{float(x):.2f}dB"


def render(ep: Episodio, formato: str | None = None, ate: float | None = None, nome_saida: str | None = None,
           enquadramento: str | None = None, *, timeline: dict | None = None,
           destino_previa: Path | None = None, intermediarios: Path | None = None, inicio: float = 0.0) -> Path:
    if timeline is None:
        if not ep.timeline.exists():
            raise ErroFluxo("timeline.json não existe: rode 'fv timeline' antes")
        timeline = ler_json(ep.timeline)
    tl = timeline
    trabalho = intermediarios or ep.trabalho
    perfil = ep.perfil(tl["perfil"])
    if enquadramento:
        perfil["vertical"]["enquadramento"] = enquadramento
    formato = formato or perfil["formato"]
    if formato not in FORMATOS:
        raise ErroFluxo(f"formato '{formato}' inválido ({', '.join(FORMATOS)})")
    W, H = FORMATOS[formato]
    fps = int(tl["fps"])
    fontes = fontes_registradas(ep)
    fim = min(tl["duracao"], ate) if ate else tl["duracao"]
    primeiro_frame = round(inicio * fps)
    ultimo_frame = round(fim * fps)
    if primeiro_frame < 0 or ultimo_frame <= primeiro_frame:
        raise ErroFluxo("O intervalo precisa conter ao menos um quadro.")
    inicio, fim = primeiro_frame / fps, ultimo_frame / fps
    dur = (ultimo_frame - primeiro_frame) / fps
    pasta = ep.trabalho / "segmentos" / formato
    pasta.mkdir(parents=True, exist_ok=True)

    # ---------- vídeo
    itens = sorted((i for i in tl["video"]
                    if round(i["inicio"] * fps) < ultimo_frame and round(i["fim"] * fps) > primeiro_frame),
                   key=lambda i: i["inicio"])
    # Renderiza as cenas das bordas inteiras para preservar a fase de zoom, motion e fades.
    # O corte acontece após concatenar, sem afetar a chave de cache dessas cenas.
    inicio_video = min(primeiro_frame, round(itens[0]["inicio"] * fps)) if itens else primeiro_frame
    segs, cursor = [], inicio_video
    partes_audio = []
    progresso(0, len(itens), f"renderizando takes ({formato})", fase="takes")
    for k_item, item in enumerate(itens, 1):
        f0 = max(round(item["inicio"] * fps), cursor)
        f1 = round(item["fim"] * fps)
        if not destino_previa:
            f1 = min(f1, ultimo_frame)
        if f0 >= ultimo_frame:
            break
        if f0 > cursor:
            log(f"[render] AVISO: buraco de {(f0 - cursor) / fps:.2f}s antes de {item['id']} — preenchido com preto")
            segs.append(_seg_preto(f0 - cursor, W, H, fps, pasta))
            partes_audio.append((None, 0.0, f0 - cursor, None))
        n = f1 - f0
        if n <= 0:
            continue
        if item["tipo"] == "clipe":
            if item["fonte"] not in fontes:
                raise ErroFluxo(f"{item['id']}: fonte '{item['fonte']}' não registrada (veja trabalho/fontes.json)")
            segs.append(_seg_clipe(ep, item, fontes[item["fonte"]], n, W, H, fps, perfil, tl.get("efeitos", {}), pasta))
            partes_audio.append((fontes[item["fonte"]]["caminho"], float(item["entrada"]), n, item.get("audio_db"),
                                 item.get("velocidade")))
        elif item["tipo"] == "motion":
            segs.append(_seg_motion(ep, item, fontes, n, W, H, fps, perfil, pasta))
            partes_audio.append((None, 0.0, n, None))
        else:
            raise ErroFluxo(f"tipo desconhecido em {item['id']}: {item['tipo']}")
        progresso(k_item, len(itens), f"take {item['id']} pronto ({formato})", fase="takes",
                  arquivo=segs[-1].relative_to(ep.pasta).as_posix())
        cursor = f1
    if cursor < ultimo_frame:
        segs.append(_seg_preto(ultimo_frame - cursor, W, H, fps, pasta))
        partes_audio.append((None, 0.0, ultimo_frame - cursor, None))
    lista = trabalho / f"concat_{formato}.txt"
    lista.write_text("".join(f"file '{s.as_posix()}'\n" for s in segs), encoding="utf-8")
    mudo = trabalho / f"video_mudo_{formato}.mp4"
    juntar = [exigir("ffmpeg"), "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lista]
    envolve_motion = any(i["tipo"] == "motion" for i in itens)
    mistura_formatos = envolve_motion and (len(itens) < len(segs) or any(i["tipo"] == "clipe" for i in itens))
    if destino_previa or mistura_formatos:
        # Takes de vídeo e de motion podem sinalizar faixas de cor diferentes.
        # Normaliza antes do corte para a troca de parâmetros não reiniciar os filtros de PTS e áudio.
        filtro = ("scale=out_range=tv:out_color_matrix=bt709,format=yuv420p,setsar=1,"
                  "setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709")
        rodar([*juntar, "-vf", filtro, "-r", fps, *CODEC_SEG, "-preset", "ultrafast", mudo])
    else:
        rodar([*juntar, "-c", "copy", mudo])
    log(f"[render] {len(segs)} segmentos concatenados")

    # ---------- legendas
    perfil_leg = perfil["legendas"]
    ass_nome = None
    trans_p = ep.trabalho / "transcricao.json"
    if tl.get("legendas", {}).get("ativas") and trans_p.exists():
        desloc = (tl.get("narracao") or {}).get("inicio", 0.0)
        ass_nome = f"legendas_{formato}.ass"
        palavras = ler_json(trans_p)["palavras"]
        if tl["legendas"].get("texto_do_roteiro", True) and ep.roteiro.exists():
            from .legendas import alinhar_ao_roteiro
            from .montagem import ler_roteiro
            texto = " ".join(p["texto"] for p in ler_roteiro(ep.roteiro))
            palavras, frac = alinhar_ao_roteiro(palavras, texto)
            log(f"[legendas] {frac:.0%} das palavras alinhadas à grafia do roteiro")
        gerar_ass(palavras, perfil_leg, W, H, trabalho / ass_nome, desloc, None if destino_previa else fim)

    # ---------- áudio + exportação
    ff = [exigir("ffmpeg"), "-y", "-v", "error", "-i", mudo.name]
    filtros, idx = [], 1
    vlabel = "0:v"
    vf = []
    if inicio_video:
        vf.append(f"setpts=PTS+{inicio_video}/{fps}/TB")
    if ass_nome:
        vf.append(f"subtitles={ass_nome}")
    if destino_previa:
        vf.extend((f"trim=start={inicio:.6f}:end={fim:.6f}", "setpts=PTS-STARTPTS"))
    if vf:
        filtros.append("[0:v]" + ",".join(vf) + "[v]")
        vlabel = "[v]"
    nar = tl.get("narracao")
    nar_label = None
    if nar and (ep.pasta / nar["arquivo"]).exists():
        ff += ["-i", str(ep.pasta / nar["arquivo"])]
        ms = int(nar.get("inicio", 0) * 1000)
        filtros.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,volume={_db(nar.get('volume_db', 0))},"
                       f"adelay={ms}|{ms}[nar]")
        nar_label, idx = "[nar]", idx + 1
    mus = []
    duck = False
    for k, t in enumerate(tl.get("trilha", [])):
        if t["inicio"] >= fim:
            continue
        # A prévia mantém o fade original da trilha, inclusive quando termina no meio da faixa.
        L = (t["fim"] if destino_previa else min(t["fim"], fim)) - t["inicio"]
        ff += ["-ss", f"{t.get('entrada', 0):.3f}", "-t", f"{L:.3f}", "-i", str(ep.pasta / t["arquivo"])]
        padrao = float(t.get("fade_s", 1.0))
        entrada = min(float(t.get("fade_in_s", padrao)), L / 3)
        saida = min(float(t.get("fade_out_s", padrao)), L / 3)
        ms = int(t["inicio"] * 1000)
        fades = (f"afade=t=in:st=0:d={entrada:.3f}," if entrada > 0 else "") + (
            f"afade=t=out:st={L - saida:.3f}:d={saida:.3f}," if saida > 0 else "")
        filtros.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,volume={_db(t['volume_db'])},"
                       f"{fades}adelay={ms}|{ms}[m{k}]")
        mus.append(f"[m{k}]")
        duck = duck or t.get("ducking", False)
        idx += 1
    aud = perfil["audio"]
    camadas = []  # (rótulo, ducking)
    if mus:
        filtros.append(f"{''.join(mus)}amix=inputs={len(mus)}:normalize=0:duration=longest[mus]")
        camadas.append(("[mus]", duck))
    af = tl.get("audio_fontes")
    if af and af.get("volume_db") is not None:
        fa = _audio_das_fontes(partes_audio, fps, trabalho / "audio_fontes", float(af["volume_db"]))
        ff += ["-i", str(fa)]
        atraso_fonte = round(inicio_video / fps * 48000)
        atraso = f",adelay={atraso_fonte}S:all=1" if atraso_fonte else ""
        filtros.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo{atraso}[fa]")
        camadas.append(("[fa]", af.get("ducking", True)))
        idx += 1
    if nar_label and camadas:
        com_duck = [c for c, d in camadas if d]
        if com_duck:
            filtros.append(f"{nar_label}asplit={len(com_duck) + 1}[narA]" + "".join(f"[narK{k}]" for k in range(len(com_duck))))
            nar_label = "[narA]"
        rotulos, k = [nar_label], 0
        for c, d in camadas:
            if d:
                intensidade = (tl.get("audio_trilha") or {}).get("ducking_intensidade", aud["ducking_intensidade"]) if c == "[mus]" else aud["ducking_intensidade"]
                filtros.append(f"{c}[narK{k}]sidechaincompress=threshold=0.02:ratio={intensidade}:"
                               f"attack=30:release=450[d{k}]")
                rotulos.append(f"[d{k}]")
                k += 1
            else:
                rotulos.append(c)
        filtros.append(f"{''.join(rotulos)}amix=inputs={len(rotulos)}:normalize=0:duration=longest[mix]")
    elif nar_label:
        filtros.append(f"{nar_label}anull[mix]")
    elif camadas:
        rot = "".join(c for c, _ in camadas)
        filtros.append(f"{rot}amix=inputs={len(camadas)}:normalize=0:duration=longest[mix]")
    else:
        ff += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
        filtros.append(f"[{idx}:a]anull[mix]")
    filtros.append(f"[mix]apad,atrim=start={inicio:.6f}:end={fim:.6f},asetpts=PTS-STARTPTS,"
                   f"loudnorm=I={aud['loudness_lufs']}:TP=-1.5:LRA=11,"
                   f"aresample=48000[a]")
    ex = perfil["exportacao"]
    nome = nome_saida or f"{ep.nome}_{perfil['nome']}_{formato}.mp4"
    destino = destino_previa or ep.saida / nome
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = trabalho / f"_export_{formato}.mp4"
    preset = "veryfast" if destino_previa else ex["preset"]
    rotulo = "Exportando a prévia" if destino_previa else "Exportando o vídeo final"
    ff += ["-filter_complex", ";".join(filtros), "-map", vlabel, "-map", "[a]",
           "-c:v", "libx264", "-preset", preset, "-crf", str(ex["crf"]), "-profile:v", "high",
           "-pix_fmt", "yuv420p", "-r", str(fps), "-c:a", "aac", "-b:a", f"{ex['audio_kbps']}k", "-ar", "48000",
           "-movflags", "+faststart", "-t", f"{dur:.3f}", tmp.name]
    log(f"[render] exportando {W}x{H} {dur:.2f}s -> {destino}")
    rodar_ffmpeg_com_progresso(ff, dur, f"{rotulo} ({formato})", cwd=trabalho)
    if destino_previa or mistura_formatos:
        faixas = {s["codec_type"]: float(s.get("duration", 0)) for s in ffprobe(tmp)["streams"]}
        tolerancia = max(.035, 1 / fps)
        if any(abs(faixas.get(tipo, 0) - dur) > tolerancia for tipo in ("video", "audio")):
            raise ErroFluxo("A exportação ficou com duração diferente da timeline. Gere o vídeo novamente.")
    shutil.move(str(tmp), destino)
    return destino
