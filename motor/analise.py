"""Análise com cache: transcrição (faster-whisper), cortes (PySceneDetect) e
embeddings visuais (CLIP). Cada etapa grava em trabalho/ e é pulada se a
entrada não mudou — trocar um take nunca exige analisar tudo de novo.
"""
from __future__ import annotations

from pathlib import Path

from .episodio import Episodio
from .util import ErroFluxo, assinatura_arquivo, gravar_json, hash_curto, ler_json, log, progresso


# ---------------------------------------------------------------- transcrição
def _dispositivo(pref: str) -> tuple[str, str]:
    if pref in ("cpu", "cuda"):
        return pref, ("int8" if pref == "cpu" else "float16")
    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count() > 0:
            return "cuda", "float16"
    except Exception:
        pass
    return "cpu", "int8"


def transcrever(audio: Path, idioma: str | None, modelo: str = "small", dispositivo: str = "auto",
                cache: Path | None = None) -> dict:
    chave = {"audio": assinatura_arquivo(audio), "idioma": idioma, "modelo": modelo}
    if cache and cache.exists():
        dados = ler_json(cache)
        if dados.get("chave") == chave:
            log(f"[transcrever] cache: {cache.name}")
            return dados
    from faster_whisper import WhisperModel
    dev, tipo = _dispositivo(dispositivo)
    log(f"[transcrever] faster-whisper '{modelo}' em {dev}/{tipo} ({audio.name})")
    m = WhisperModel(modelo, device=dev, compute_type=tipo)
    # Decodifica com o FFmpeg do sistema (evita incompatibilidades do PyAV com o faster-whisper)
    import numpy as np
    from .util import exigir, rodar
    import subprocess
    bruto = subprocess.run([exigir("ffmpeg"), "-v", "error", "-i", str(audio), "-ac", "1", "-ar", "16000",
                            "-f", "f32le", "-"], capture_output=True, check=True).stdout
    amostras = np.frombuffer(bruto, dtype=np.float32)
    segs, info = m.transcribe(amostras, language=idioma, word_timestamps=True, vad_filter=True, beam_size=5)
    segmentos, palavras = [], []
    for s in segs:
        segmentos.append({"inicio": round(s.start, 3), "fim": round(s.end, 3), "texto": s.text.strip()})
        for w in s.words or []:
            palavras.append({"p": w.word.strip(), "inicio": round(w.start, 3), "fim": round(w.end, 3),
                             "prob": round(w.probability, 3)})
    dados = {"chave": chave, "idioma": info.language, "duracao": info.duration, "dispositivo": dev,
             "segmentos": segmentos, "palavras": palavras}
    if cache:
        gravar_json(cache, dados)
    log(f"[transcrever] {len(palavras)} palavras, idioma detectado={info.language}")
    return dados


# ---------------------------------------------------------------- cenas
def detectar_cenas(video: Path, limiar: float, min_s: float, cache: Path) -> list[dict]:
    """Cortes secos (ContentDetector). Limitação conhecida: fusões/dissolves não viram corte,
    então um plano longo pode conter mais de uma cena (o take pode mostrar uma transição suave)."""
    chave = {"video": assinatura_arquivo(video), "limiar": limiar, "min_s": min_s}
    if cache.exists():
        d = ler_json(cache)
        if d.get("chave") == chave:
            return d["cenas"]
    from scenedetect import ContentDetector, detect
    log(f"[cenas] PySceneDetect em {video.name} (limiar {limiar})")
    lista = detect(str(video), ContentDetector(threshold=limiar, min_scene_len=max(1, int(min_s * 24))))
    cenas = [{"inicio": round(a.get_seconds(), 3), "fim": round(b.get_seconds(), 3)} for a, b in lista]
    if not cenas:  # vídeo sem cortes: um único plano
        from .util import duracao
        cenas = [{"inicio": 0.0, "fim": round(duracao(video), 3)}]
    gravar_json(cache, {"chave": chave, "cenas": cenas})
    log(f"[cenas] {video.name}: {len(cenas)} planos")
    return cenas


# ---------------------------------------------------------------- CLIP
_CLIP = {}


def _clip():
    if "m" not in _CLIP:
        import clip
        import torch
        dev = "cuda" if torch.cuda.is_available() else "cpu"
        log(f"[clip] carregando ViT-B/32 em {dev}")
        m, pre = clip.load("ViT-B/32", device=dev)
        m.eval()
        _CLIP.update(m=m, pre=pre, dev=dev, clip=clip, torch=torch)
    return _CLIP


def dividir_planos(cenas: list[dict], max_s: float) -> list[dict]:
    """Planos longos (plano contínuo, ou fusões que o detector não vê) viram pedaços de até ~max_s,
    cada um com quadro e embedding próprios — assim a busca enxerga o plano inteiro e nenhum
    take repete a mesma imagem de outro."""
    import math
    out = []
    for c in cenas:
        d = c["fim"] - c["inicio"]
        if max_s <= 0 or d <= max_s * 1.5:
            out.append({**c, "corte_real": True})
            continue
        n = math.ceil(d / max_s)
        passo = d / n
        for k in range(n):
            out.append({"inicio": round(c["inicio"] + k * passo, 3), "fim": round(c["inicio"] + (k + 1) * passo, 3),
                        "corte_real": k == 0})
    return out


def quadros_dos_planos(video: Path, cenas: list[dict], pasta_quadros: Path):
    """Extrai o quadro do meio de cada plano (OpenCV) e mede luminância/saturação."""
    import cv2
    import numpy as np
    pasta_quadros.mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(str(video))
    imgs, stats = [], []
    for i, c in enumerate(cenas):
        t = (c["inicio"] + c["fim"]) / 2
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, frame = cap.read()
        if not ok:
            imgs.append(None)
            stats.append({"lum": 0.0, "sat": 0.0})
            continue
        peq = cv2.resize(frame, (320, int(320 * frame.shape[0] / frame.shape[1])))
        hsv = cv2.cvtColor(peq, cv2.COLOR_BGR2HSV)
        stats.append({"lum": round(float(hsv[..., 2].mean()), 1), "sat": round(float(hsv[..., 1].mean()), 1)})
        arq = pasta_quadros / f"{i:04d}.jpg"
        cv2.imwrite(str(arq), peq)
        imgs.append(arq)
    cap.release()
    return imgs, stats


def embeddings_planos(video: Path, cenas: list[dict], cache_npz: Path, pasta_quadros: Path, usar_clip: bool = True):
    import numpy as np
    chave = hash_curto({"video": assinatura_arquivo(video), "cenas": cenas, "clip": usar_clip})
    meta_p = cache_npz.with_suffix(".json")
    if cache_npz.exists() and meta_p.exists() and ler_json(meta_p).get("chave") == chave:
        return np.load(cache_npz)["emb"] if usar_clip else None, ler_json(meta_p)["stats"]
    imgs, stats = quadros_dos_planos(video, cenas, pasta_quadros)
    emb = None
    if usar_clip:
        from PIL import Image
        c = _clip()
        torch = c["torch"]
        vetores = []
        log(f"[clip] embeddings de {len(imgs)} planos de {video.name}")
        with torch.no_grad():
            for i in range(0, len(imgs), 32):
                lote = [c["pre"](Image.open(p).convert("RGB")) if p else c["pre"](Image.new("RGB", (224, 224)))
                        for p in imgs[i:i + 32]]
                x = torch.stack(lote).to(c["dev"])
                f = c["m"].encode_image(x).float()
                f = f / f.norm(dim=-1, keepdim=True)
                vetores.append(f.cpu().numpy())
        emb = np.concatenate(vetores) if vetores else np.zeros((0, 512), dtype="float32")
        np.savez_compressed(cache_npz, emb=emb)
    else:
        np.savez_compressed(cache_npz, emb=np.zeros((0, 512), dtype="float32"))
    gravar_json(meta_p, {"chave": chave, "stats": stats})
    return emb, stats


def texto_para_vetor(texto: str):
    c = _clip()
    torch = c["torch"]
    with torch.no_grad():
        t = c["clip"].tokenize([texto], truncate=True).to(c["dev"])
        f = c["m"].encode_text(t).float()
        f = f / f.norm(dim=-1, keepdim=True)
    return f.cpu().numpy()[0]


# ---------------------------------------------------------------- orquestração
def analisar(ep: Episodio, perfil: dict, usar_clip: bool = True) -> dict:
    from .fontes import registrar_fontes
    fontes = registrar_fontes(ep)
    sinc = ep.config.get("sincronizado")
    if sinc:  # corte sincronizado: só o trecho recortado importa e não há busca por descrição
        if sinc["fonte"] not in fontes:
            raise ErroFluxo(f"episódio sincronizado, mas a fonte '{sinc['fonte']}' sumiu: rode 'fv recortar' de novo")
        fontes = {sinc["fonte"]: fontes[sinc["fonte"]]}
        usar_clip = False
    pasta = ep.trabalho / "analise"
    pasta.mkdir(parents=True, exist_ok=True)
    sel = perfil["selecao"]
    planos = []
    progresso(0, len(fontes), "preparando a leitura das cenas (o modelo de visão leva alguns segundos para carregar)")
    for k, (fid, meta) in enumerate(fontes.items(), 1):
        video = Path(meta["caminho"])
        progresso(k, len(fontes), f"lendo as cenas de {fid}")
        cenas = detectar_cenas(video, sel["cena_limiar"], sel["cena_min_s"], pasta / f"{fid}.cenas.json")
        cenas = dividir_planos(cenas, float(sel.get("plano_max_s", 6.0)))
        emb, stats = embeddings_planos(video, cenas, pasta / f"{fid}.clip.npz", pasta / "quadros" / fid, usar_clip)
        for i, (c, st) in enumerate(zip(cenas, stats)):
            planos.append({"fonte": fid, "plano": i, "inicio": c["inicio"], "fim": c["fim"],
                           "dur": round(c["fim"] - c["inicio"], 3), **st})
    gravar_json(ep.trabalho / "planos.json", planos)
    log(f"[analisar] {len(planos)} planos no total")

    trans = None
    if ep.narracao.exists():
        w = perfil["whisper"]
        try:
            trans = transcrever(ep.narracao, perfil["idioma"], w["modelo"], w["dispositivo"],
                                ep.trabalho / "transcricao.json")
        except Exception as e:  # registra e segue: timeline cai para divisão proporcional
            log(f"[transcrever] ERRO: {e}. A timeline usará divisão proporcional do roteiro.")
    else:
        log("[analisar] sem narracao.wav — a duração será estimada pelo roteiro")
    return {"fontes": fontes, "planos": planos, "transcricao": trans}


def buscar(ep: Episodio, consulta: str, top: int = 5, fontes_permitidas: list[str] | None = None):
    """Ranqueia planos por similaridade CLIP com a descrição. É triagem, não identificação."""
    import numpy as np
    planos = ler_json(ep.trabalho / "planos.json")
    vet = texto_para_vetor(consulta)
    res = []
    por_fonte: dict[str, list] = {}
    for p in planos:
        por_fonte.setdefault(p["fonte"], []).append(p)
    for fid, lst in por_fonte.items():
        if fontes_permitidas and fid not in fontes_permitidas:
            continue
        npz = ep.trabalho / "analise" / f"{fid}.clip.npz"
        if not npz.exists():
            raise ErroFluxo("rode 'analisar' antes de 'buscar'")
        emb = np.load(npz)["emb"]
        if len(emb) != len(lst):
            raise ErroFluxo(f"embeddings desatualizados para {fid}; rode 'analisar' de novo")
        sims = emb @ vet
        for p, s in zip(lst, sims):
            res.append({**p, "score": round(float(s), 4)})
    res.sort(key=lambda x: -x["score"])
    return res[:top] if top else res
