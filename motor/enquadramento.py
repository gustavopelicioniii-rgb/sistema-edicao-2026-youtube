"""Enquadramento vertical que segue o rosto de quem está falando.

Para cada clipe da timeline:
  1. detecta rostos (YuNet, OpenCV) em ~10 quadros/s e os agrupa em trilhas (r1, r2…);
  2. mede o movimento da boca de cada trilha (diferença entre quadros na região
     dos cantos da boca, descontado o movimento da cabeça);
  3. usa o áudio da própria fonte só como porteiro (silêncio = mantém o plano);
  4. escolhe o falante com histerese (troca só depois de `min_troca_s` de vantagem)
     e gera trechos {inicio, fim, cx} — cx é o centro horizontal (0–1) do corte.

Sem rosto no clipe: usa o enquadramento de reserva (`sem_rosto`). Vários rostos sem
falante claro: centraliza o grupo se ele couber no quadro vertical.
O resultado é gravado em timeline.json (item["enquadramento"]) e pode ser editado;
trechos com "origem": "manual" nunca são recalculados.
"""
from __future__ import annotations

import subprocess
import urllib.request
from pathlib import Path

from .util import RAIZ, ErroFluxo, assinatura_arquivo, exigir, gravar_json, hash_curto, ler_json, log

MODELO = RAIZ / "modelos" / "face_detection_yunet_2023mar.onnx"
URL_MODELO = ("https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/"
              "face_detection_yunet_2023mar.onnx")
VERSAO = 2
LARGURA_ANALISE = 640


def _garantir_modelo() -> Path:
    if not MODELO.exists():
        MODELO.parent.mkdir(parents=True, exist_ok=True)
        log(f"[enquadrar] baixando detector de rosto YuNet (opencv_zoo) -> {MODELO}")
        tmp = MODELO.with_suffix(".tmp")
        urllib.request.urlretrieve(URL_MODELO, tmp)
        tmp.replace(MODELO)
    return MODELO


# ------------------------------------------------------------------ medições
def _energia_audio(video: Path, entrada: float, dur: float, passo: float) -> list[float] | None:
    """RMS (dBFS) por janela do áudio da própria fonte; None se a fonte não tiver áudio."""
    import numpy as np
    sr = 16000
    r = subprocess.run([exigir("ffmpeg"), "-v", "error", "-ss", f"{entrada:.3f}", "-t", f"{dur:.3f}", "-i", str(video),
                        "-vn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"], capture_output=True)
    if r.returncode or not r.stdout:
        return None
    a = np.frombuffer(r.stdout, dtype=np.float32)
    n = max(1, int(round(dur / passo)))
    out = []
    for i in range(n):
        s = a[int(i * passo * sr):int((i + 1) * passo * sr)]
        rms = float(np.sqrt(np.mean(s * s))) if len(s) else 0.0
        out.append(20 * np.log10(rms + 1e-9))
    return out


def _deteccoes(video: Path, entrada: float, dur: float, cfg: dict) -> tuple[list[dict], float]:
    """Quadros amostrados: [{t, rostos: [{cx, cy, w, h, boca}]}] e a razão largura/altura da fonte."""
    import os
    os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")
    import cv2
    import numpy as np
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise ErroFluxo(f"não consegui abrir {video}")
    fps_src = cap.get(cv2.CAP_PROP_FPS) or 30.0
    sw, sh = cap.get(cv2.CAP_PROP_FRAME_WIDTH), cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
    aspecto = sw / sh if sh else 16 / 9
    lw, lh = LARGURA_ANALISE, int(round(LARGURA_ANALISE / aspecto / 2) * 2)
    det = cv2.FaceDetectorYN.create(str(_garantir_modelo()), "", (lw, lh), float(cfg["limiar_deteccao"]), 0.3, 50)
    cap.set(cv2.CAP_PROP_POS_MSEC, entrada * 1000)
    passo_q = max(1, int(round(fps_src / float(cfg["amostras_por_s"]))))
    total_q = int(dur * fps_src)
    quadros, ant, i = [], None, 0
    while i < total_q:
        ok = cap.grab()
        if not ok:
            break
        if i % passo_q == 0:
            ok, img = cap.retrieve()
            if not ok:
                break
            img = cv2.resize(img, (lw, lh), interpolation=cv2.INTER_AREA)
            cinza = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            _, res = det.detect(img)
            rostos = []
            for r in (res if res is not None else []):
                x, y, w, h = (float(v) for v in r[:4])
                if w < lw * 0.03:  # rosto minúsculo (plateia, foto na parede)
                    continue
                bx0, bx1 = min(r[10], r[12]), max(r[10], r[12])
                by = (r[11] + r[13]) / 2
                boca = olhos = 0.0
                if ant is not None:
                    def dif(x0, y0, x1, y1):
                        x0, y0 = int(max(0, x0)), int(max(0, y0))
                        x1, y1 = int(min(lw, x1)), int(min(lh, y1))
                        if x1 - x0 < 3 or y1 - y0 < 3:
                            return 0.0
                        a, b = cinza[y0:y1, x0:x1].astype(np.float32), ant[y0:y1, x0:x1].astype(np.float32)
                        return float(np.mean(np.abs(a - b))) / (float(np.std(a)) + 8.0)
                    mx = (bx1 - bx0) * 0.35 + w * 0.05
                    boca = dif(bx0 - mx, by - h * 0.14, bx1 + mx, by + h * 0.18)
                    olhos = dif(x + w * 0.15, r[5] - h * 0.12, x + w * 0.85, r[5] + h * 0.10)
                rostos.append({"cx": (x + w / 2) / lw, "cy": (y + h / 2) / lh, "w": w / lw, "h": h / lh,
                               "boca": max(0.0, boca - 0.6 * olhos)})
            quadros.append({"t": i / fps_src, "rostos": rostos})
            ant = cinza
        i += 1
    cap.release()
    return quadros, aspecto


def _trilhas(quadros: list[dict]) -> dict[str, list[tuple[float, dict]]]:
    """Agrupa detecções em trilhas por proximidade (pessoas de podcast quase não se movem)."""
    trilhas: list[dict] = []
    for q in quadros:
        livres = list(range(len(trilhas)))
        for r in sorted(q["rostos"], key=lambda r: -r["w"]):
            melhor, dmin = None, None
            for k in livres:
                tr = trilhas[k]
                if q["t"] - tr["ult_t"] > 1.5:
                    continue
                d = abs(tr["cx"] - r["cx"]) + abs(tr["cy"] - r["cy"]) * 0.5
                if d < max(0.6 * r["w"], 0.04) and (dmin is None or d < dmin):
                    melhor, dmin = k, d
            if melhor is None:
                trilhas.append({"cx": r["cx"], "cy": r["cy"], "ult_t": q["t"], "pts": [(q["t"], r)]})
            else:
                tr = trilhas[melhor]
                tr["cx"], tr["cy"] = 0.7 * tr["cx"] + 0.3 * r["cx"], 0.7 * tr["cy"] + 0.3 * r["cy"]
                tr["ult_t"] = q["t"]
                tr["pts"].append((q["t"], r))
                livres.remove(melhor)
    n_q = max(1, len(quadros))
    validas = [t for t in trilhas if len(t["pts"]) >= max(3, 0.2 * n_q)]
    validas.sort(key=lambda t: sum(p[1]["cx"] for p in t["pts"]) / len(t["pts"]))  # r1 = mais à esquerda
    return {f"r{i + 1}": t["pts"] for i, t in enumerate(validas)}


# ------------------------------------------------------------------ decisão
def decidir(trilhas: dict, dur: float, audio_db: list[float] | None, cfg: dict, frac_corte: float) -> list[dict]:
    """Trechos [{inicio, fim, cx, rosto, motivo}] relativos ao início do clipe. Função pura (testável)."""
    passo = float(cfg["janela_s"])
    n = max(1, int(round(dur / passo)))
    # rostos pequenos (miniaturas, picture-in-picture, plateia) não definem o quadro
    minimo_w = float(cfg.get("rosto_min_largura", 0.0))
    pequenos = [k for k, pts in trilhas.items() if sorted(r["w"] for _, r in pts)[len(pts) // 2] < minimo_w]
    trilhas = {k: v for k, v in trilhas.items() if k not in pequenos}
    if not trilhas:
        motivo = "só rostos pequenos (gráfico/miniatura)" if pequenos else "sem rosto"
        return [{"inicio": 0.0, "fim": round(dur, 3), "cx": None, "rosto": None, "motivo": motivo}]

    # médias por janela
    visiveis, boca, centro = [], [], []
    for i in range(n):
        a, b = i * passo, (i + 1) * passo
        v, s, c = {}, {}, {}
        for nome, pts in trilhas.items():
            dentro = [r for t, r in pts if a <= t < b]
            if dentro:
                v[nome] = max(r["w"] for r in dentro)
                s[nome] = sum(r["boca"] for r in dentro) / len(dentro)
                c[nome] = sorted(r["cx"] for r in dentro)[len(dentro) // 2]
        visiveis.append(v)
        boca.append(s)
        centro.append(c)
    # normaliza a boca de cada trilha pela própria mediana (rostos maiores/mais nítidos mexem "mais")
    base = {}
    for nome in trilhas:
        vals = sorted(s[nome] for s in boca if nome in s)
        base[nome] = max(vals[len(vals) // 2] if vals else 0.0, 0.02)
    if audio_db:
        ref = sorted(audio_db)[int(len(audio_db) * 0.9)] if audio_db else -20
        silencio = [db < max(ref - float(cfg["silencio_db_abaixo"]), -55) for db in audio_db]
    else:
        silencio = [False] * n

    atual, vantagem, escolhas = None, {}, []
    for i in range(n):
        v = visiveis[i]
        if not v:
            escolhas.append((None, "sem rosto"))
            continue
        if atual not in v:
            atual = max(v, key=v.get)  # maior rosto visível
            vantagem = {}
            escolhas.append((atual, "maior rosto"))
            continue
        if len(v) == 1 or (i < len(silencio) and silencio[i]):
            vantagem = {}
            escolhas.append((atual, "único rosto" if len(v) == 1 else "silêncio: mantém"))
            continue
        score = {k: boca[i].get(k, 0.0) / base[k] for k in v}
        melhor = max(score, key=score.get)
        if melhor != atual and score[melhor] > float(cfg["margem_troca"]) * max(score[atual], 0.3):
            vantagem = {melhor: vantagem.get(melhor, 0) + 1}
            if vantagem[melhor] * passo >= float(cfg["min_troca_s"]):
                # confirmada: o corte volta para quando a vantagem começou (sem atraso de reação)
                k = vantagem[melhor] - 1
                for j in range(len(escolhas) - k, len(escolhas)):
                    escolhas[j] = (melhor, "fala (boca)")
                atual, vantagem = melhor, {}
                escolhas.append((atual, "fala (boca)"))
                continue
        else:
            vantagem = {}
        escolhas.append((atual, "fala (boca)" if melhor == atual else "mantém"))

    # trechos contínuos por rosto
    trechos = []
    for i, (r, motivo) in enumerate(escolhas):
        a, b = round(i * passo, 3), round(min(dur, (i + 1) * passo), 3)
        if trechos and trechos[-1]["rosto"] == r:
            trechos[-1]["fim"] = b
            trechos[-1]["_cx"].append(centro[i].get(r))
        else:
            trechos.append({"inicio": a, "fim": b, "rosto": r, "motivo": motivo, "_cx": [centro[i].get(r)]})
    if trechos:
        trechos[-1]["fim"] = round(dur, 3)
    # absorve trechos curtos demais no anterior
    minimo = float(cfg["min_plano_s"])
    limpos = []
    for t in trechos:
        if limpos and t["fim"] - t["inicio"] < minimo:
            limpos[-1]["fim"] = t["fim"]
            continue
        limpos.append(t)
    if len(limpos) > 1 and limpos[0]["fim"] - limpos[0]["inicio"] < minimo:
        limpos[1]["inicio"] = 0.0
        limpos.pop(0)
    for t in limpos:
        xs = sorted(x for x in t.pop("_cx") if x is not None)
        t["cx"] = round(xs[len(xs) // 2], 4) if xs else None
    # grupo: se todos os rostos cabem no corte e não houve falante claro, centraliza o grupo
    todos = [sum(r["cx"] for _, r in pts) / len(pts) for pts in trilhas.values()]
    if len(todos) > 1 and max(todos) - min(todos) < frac_corte * 0.8:
        for t in limpos:
            if t["motivo"] in ("maior rosto", "silêncio: mantém"):
                t["cx"], t["motivo"] = round((max(todos) + min(todos)) / 2, 4), "grupo cabe no quadro"
    return limpos


# ------------------------------------------------------------------ API
def marca(item: dict) -> dict:
    """Identifica para qual take o enquadramento automático foi calculado."""
    return {"para": {"fonte": item["fonte"], "entrada": round(float(item["entrada"]), 3),
                     "dur": round(float(item["fim"]) - float(item["inicio"]), 3)}}


def vale_para(e: dict, item: dict) -> bool:
    return e.get("para") == marca(item)["para"]


def calcular(fonte: Path, entrada: float, dur: float, cfg: dict, cache_dir: Path) -> dict:
    chave = {"f": assinatura_arquivo(fonte), "e": round(entrada, 3), "d": round(dur, 3), "cfg": cfg, "v": VERSAO}
    cache = cache_dir / f"{hash_curto(chave)}.json"
    if cache.exists():
        return ler_json(cache)
    quadros, aspecto = _deteccoes(fonte, entrada, dur, cfg)
    trilhas = _trilhas(quadros)
    audio = _energia_audio(fonte, entrada, dur, float(cfg["janela_s"]))
    frac = (9 / 16) / aspecto if aspecto > 9 / 16 else 1.0
    trechos = decidir(trilhas, dur, audio, cfg, frac)
    res = {"modo": "rosto_falante", "origem": "auto", "rostos": len(trilhas), "trechos": trechos}
    cache_dir.mkdir(parents=True, exist_ok=True)
    gravar_json(cache, res)
    return res


def expressao_x(trechos: list[dict], larg_escalada: int, W: int, transicao: str, ts: float) -> str | None:
    """Expressão FFmpeg para o x do crop. None = nenhum trecho com rosto (usar reserva)."""
    cxs = [t["cx"] for t in trechos]
    if all(c is None for c in cxs):
        return None
    # trechos sem rosto herdam o vizinho com rosto (o plano não "pula" para o centro)
    ult = next(c for c in cxs if c is not None)
    preenchidos = []
    for c in cxs:
        ult = c if c is not None else ult
        preenchidos.append(ult)
    xs = [int(round(min(max(c * larg_escalada - W / 2, 0), larg_escalada - W))) for c in preenchidos]
    expr = str(xs[-1])
    for k in range(len(trechos) - 1, 0, -1):
        t0 = trechos[k]["inicio"]
        a, b = xs[k - 1], xs[k]
        if transicao == "suave" and ts > 0 and a != b:
            rampa = f"{a}+({b - a})*(t-{t0:.3f})/{ts:.3f}"
            expr = f"if(lt(t,{t0:.3f}),{xs[k - 1]},if(lt(t,{t0 + ts:.3f}),{rampa},{expr}))"
        else:
            expr = f"if(lt(t,{t0:.3f}),{a},{expr})"
    # a cadeia é reavaliada da esquerda: o primeiro if decide o trecho 0
    return expr
