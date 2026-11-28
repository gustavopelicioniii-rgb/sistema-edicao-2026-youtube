"""Utilidades comuns: caminhos, JSON, execução de processos, ffprobe."""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
from collections import deque
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent          # fluxo-video/
PERFIS = RAIZ / "perfis"
EPISODIOS = RAIZ / "episodios"
MOTION = RAIZ / "motion"


class ErroFluxo(RuntimeError):
    """Erro esperado do fluxo, com mensagem pronta para o usuário."""


def log(msg: str) -> None:
    print(msg, flush=True)


def progresso(atual: int, total: int, msg: str = "", *, fase: str = "", arquivo: str = "") -> None:
    """Linha que o painel lê para o contador da etapa ("Nesta etapa 3 de 10"); não aparece no log."""
    metadados = {chave: valor for chave, valor in (("fase", fase), ("arquivo", arquivo)) if valor}
    extra = " | progresso=" + json.dumps(metadados, ensure_ascii=False) if metadados else ""
    print(f"[progresso] {int(atual)}/{max(1, int(total))} {msg}{extra}".rstrip(), flush=True)


def ler_json(p: Path, padrao=None):
    if not p.exists():
        if padrao is not None:
            return padrao
        raise ErroFluxo(f"arquivo não encontrado: {p}")
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def gravar_json(p: Path, dados) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)
    os.replace(tmp, p)


def mesclar(base: dict, extra: dict) -> dict:
    """Mescla dicionários recursivamente (extra vence)."""
    out = dict(base)
    for k, v in (extra or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = mesclar(out[k], v)
        else:
            out[k] = v
    return out


def slug(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    t = re.sub(r"[^A-Za-z0-9]+", "_", t).strip("_").lower()
    return t or "fonte"


def hash_curto(obj) -> str:
    return hashlib.sha1(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:10]


def assinatura_arquivo(p: Path) -> dict:
    st = p.stat()
    return {"caminho": str(p), "tamanho": st.st_size, "mtime": int(st.st_mtime)}


def exigir(binario: str) -> str:
    caminho = shutil.which(binario)
    if not caminho:
        raise ErroFluxo(f"'{binario}' não está no PATH. Rode ferramentas/instalar.ps1")
    return caminho


def rodar(cmd: list, cwd: Path | None = None, silencioso: bool = True) -> subprocess.CompletedProcess:
    cmd = [str(c) for c in cmd]
    r = subprocess.run(cmd, cwd=cwd, capture_output=silencioso, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        saida = (r.stderr or "") + (r.stdout or "") if silencioso else ""
        raise ErroFluxo(f"comando falhou ({r.returncode}): {' '.join(cmd[:6])} ...\n{saida[-3000:]}")
    return r


def _blocos_ffmpeg(linhas):
    """Um relatório por marca de progresso. Ambos os campos out_time_* usam microssegundos."""
    bloco = {}
    for linha in linhas:
        chave, _, valor = linha.strip().partition("=")
        bloco[chave] = valor.strip()
        if chave == "progress":
            yield bloco
            bloco = {}


def _tempo_ffmpeg(segundos: float) -> str:
    minutos, segundos = divmod(int(max(0, segundos)), 60)
    return f"{minutos:02d}:{segundos:02d}"


def rodar_ffmpeg_com_progresso(cmd: list, duracao_s: float, rotulo: str, cwd: Path | None = None) -> None:
    """Acompanha a exportação e só anuncia 100% após o FFmpeg finalizar com sucesso."""
    argv = [str(cmd[0]), "-nostdin", "-progress", "pipe:1", "-nostats", "-stats_period", "0.75",
            *(str(c) for c in cmd[1:])]
    total = max(1, math.ceil(duracao_s))
    inicio = time.monotonic()
    atual = 0
    amostras = deque(maxlen=6)
    progresso(0, total, rotulo, fase="exportacao")
    with tempfile.TemporaryFile() as erros:
        with subprocess.Popen(argv, cwd=cwd, stdout=subprocess.PIPE, stderr=erros, text=True,
                              encoding="utf-8", errors="replace", bufsize=1) as proc:
            try:
                for bloco in _blocos_ffmpeg(proc.stdout):
                    if bloco["progress"] == "end":
                        continue
                    try:
                        segundos = max(0, int(bloco.get("out_time_us", bloco.get("out_time_ms", "0"))) / 1e6)
                    except ValueError:
                        segundos = atual
                    atual = min(total - 1, max(atual, int(segundos)))
                    msg = rotulo
                    try:
                        velocidade = float(bloco.get("speed", "").rstrip("x"))
                    except ValueError:
                        velocidade = 0
                    if math.isfinite(velocidade) and velocidade > 0:
                        agora = time.monotonic()
                        amostras.append((agora, segundos))
                        msg += " · " + f"{velocidade:.2f}".rstrip("0").rstrip(".").replace(".", ",") + "x"
                        if agora - inicio >= 5:
                            t0, s0 = amostras[0]
                            recente = (segundos - s0) / (agora - t0) if agora > t0 else 0
                            eta = max(0, duracao_s - segundos) / (recente if recente > 0 else velocidade)
                            msg += f" · faltam ~{_tempo_ffmpeg(max(1, round(eta)))}"
                    progresso(atual, total, msg, fase="exportacao")
                retorno = proc.wait()
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
        if retorno:
            fim = erros.seek(0, os.SEEK_END)
            erros.seek(max(0, fim - 12000))
            saida = erros.read().decode("utf-8", errors="replace")
            raise ErroFluxo(f"comando falhou ({retorno}): {' '.join(map(str, cmd[:6]))} ...\n{saida[-3000:]}")
    progresso(total, total, rotulo + " · concluído", fase="exportacao")


def ffprobe(p: Path) -> dict:
    r = rodar([exigir("ffprobe"), "-v", "error", "-show_format", "-show_streams", "-of", "json", p])
    return json.loads(r.stdout)


def duracao(p: Path) -> float:
    return float(ffprobe(p)["format"]["duration"])


def cor_ass(hex_cor: str, alpha: int = 0) -> str:
    """#RRGGBB -> &HAABBGGRR (formato ASS)."""
    h = hex_cor.lstrip("#")
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def ler_imagem(caminho, flags: int = 1):
    """cv2.imread que funciona em pastas com acento (o OpenCV no Windows não abre esses caminhos). None se falhar."""
    import cv2
    import numpy as np
    try:
        dados = np.fromfile(str(caminho), dtype=np.uint8)
    except OSError:
        return None
    return cv2.imdecode(dados, flags) if dados.size else None


def gravar_imagem(caminho, imagem, qualidade: int = 90) -> bool:
    """cv2.imwrite que funciona em pastas com acento. Formato pela extensão do arquivo."""
    import cv2
    ext = Path(caminho).suffix.lower() or ".jpg"
    params = [cv2.IMWRITE_JPEG_QUALITY, qualidade] if ext in (".jpg", ".jpeg") else []
    ok, buf = cv2.imencode(ext, imagem, params)
    if ok:
        Path(caminho).write_bytes(buf.tobytes())
    return bool(ok)


def detector_de_rostos(modelo, tamanho: tuple[int, int], limiar: float, nms: float, topo: int):
    """cv2.FaceDetectorYN lendo o modelo pelos bytes (o caminho com acento falha no OpenCV)."""
    import cv2
    import numpy as np
    dados = np.fromfile(str(modelo), dtype=np.uint8)
    return cv2.FaceDetectorYN.create("onnx", dados, np.array([], dtype=np.uint8), tamanho, limiar, nms, topo)


def configurar_saida_utf8() -> None:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass
