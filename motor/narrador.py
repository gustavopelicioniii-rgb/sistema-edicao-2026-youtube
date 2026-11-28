"""Narração do roteiro.txt, parágrafo a parágrafo, com o tempo exato de cada parágrafo.

Provedores (perfil -> estudio.voz.provedor):
  piper       local (ONNX), sem custo; a voz é baixada do repositório oficial rhasspy/piper-voices na 1ª vez
  windows     voz do Windows (provisória, só para marcar o tempo)
  elevenlabs  API paga (ELEVENLABS_API_KEY + estudio.voz.elevenlabs_voz); cada parágrafo fica em cache

Saídas: narracao.wav (48 kHz, mono) e trabalho/narracao.json (início/fim de cada parágrafo, ppm medido).
Uma narracao.wav colocada por você (sem narracao.json) nunca é sobrescrita sem --forcar.
"""
from __future__ import annotations

import re
import subprocess
import wave
from pathlib import Path

from .episodio import Episodio
from .util import RAIZ, ErroFluxo, exigir, gravar_json, hash_curto, ler_json, log, progresso, rodar

SR = 48000
PASTA_PIPER = RAIZ / "modelos" / "piper"
VOZES_PIPER = {"pt": "pt_BR-faber-medium", "es": "es_MX-ald-medium", "en": "en_US-ryan-medium",
               "fr": "fr_FR-siwis-medium", "de": "de_DE-thorsten-medium", "it": "it_IT-riccardo-x_low"}
HF_PIPER = "https://huggingface.co/rhasspy/piper-voices/resolve/main"


def frases(texto: str) -> list[str]:
    partes = re.split(r"(?<=[.!?…])\s+", texto.strip())
    return [p.strip() for p in partes if p.strip()]


def url_piper(nome: str) -> str:
    """'pt_BR-faber-medium' -> URL do .onnx no repositório oficial."""
    try:
        codigo, voz, qualidade = nome.split("-", 2)
    except ValueError as e:
        raise ErroFluxo(f"nome de voz Piper inválido: {nome} (ex.: pt_BR-faber-medium)") from e
    return f"{HF_PIPER}/{codigo.split('_')[0]}/{codigo}/{voz}/{qualidade}/{nome}.onnx"


def modelo_piper(nome: str) -> Path:
    from .rede import baixar_arquivo
    onnx = PASTA_PIPER / f"{nome}.onnx"
    for arq, url in ((onnx, url_piper(nome)), (PASTA_PIPER / f"{nome}.onnx.json", url_piper(nome) + ".json")):
        if not arq.exists():
            log(f"[narrar] baixando a voz {arq.name} (repositório rhasspy/piper-voices)")
            baixar_arquivo(url, arq, max_mb=300)
    return onnx


def _decodificar(arq: Path):
    """Qualquer áudio -> numpy float32 mono 48 kHz (FFmpeg)."""
    import numpy as np
    r = subprocess.run([exigir("ffmpeg"), "-v", "error", "-i", str(arq), "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
                       capture_output=True)
    if r.returncode != 0:
        raise ErroFluxo(f"não consegui decodificar {arq.name}: {r.stderr.decode('utf-8', 'replace')[-300:]}")
    return np.frombuffer(r.stdout, dtype=np.float32)


def _gravar_wav(destino: Path, amostras, sr: int = SR) -> None:
    import numpy as np
    destino.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(amostras, -1.0, 1.0) * 32767).astype("<i2")
    tmp = destino.with_name(destino.name + ".tmp")
    with wave.open(str(tmp), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    tmp.replace(destino)


def _duracao_wav(arq: Path) -> float:
    with wave.open(str(arq), "rb") as w:
        return w.getnframes() / float(w.getframerate())


# ------------------------------------------------------------------ provedores
class _Piper:
    def __init__(self, cfg: dict, idioma: str):
        try:
            from piper import PiperVoice, SynthesisConfig
        except ImportError as e:
            raise ErroFluxo("piper-tts não instalado: .venv\\Scripts\\python -m pip install piper-tts") from e
        self.nome = cfg.get("piper_modelo") or VOZES_PIPER.get(idioma)
        if not self.nome:
            raise ErroFluxo(f"sem voz Piper padrão para '{idioma}': defina estudio.voz.piper_modelo no perfil")
        self.voz = PiperVoice.load(str(modelo_piper(self.nome)))
        self.sr = self.voz.config.sample_rate
        self.Config = SynthesisConfig
        self.pausa_frase = float(cfg.get("pausa_frase_s", 0.2))
        self.escala = 1.0

    def _sintetizar(self, texto: str, escala: float):
        import numpy as np
        cfg = self.Config(length_scale=escala, noise_scale=0.62, noise_w_scale=0.8)
        pedacos = []
        for i, f in enumerate(frases(texto)):
            if i:
                pedacos.append(np.zeros(int(self.pausa_frase * self.sr), np.int16))
            pedacos += [c.audio_int16_array for c in self.voz.synthesize(f, syn_config=cfg)]
        return np.concatenate(pedacos) if pedacos else np.zeros(1, np.int16)

    def calibrar(self, textos: list[str], ppm_alvo: float | None, velocidade: float, cache: Path | None = None) -> None:
        """Mede a velocidade natural da voz nos 2 primeiros parágrafos e ajusta length_scale ao ppm do canal."""
        escala = 1.0
        if ppm_alvo:
            amostra = " ".join(textos[:2])
            chave = {"voz": self.nome, "amostra": hash_curto(amostra), "pf": self.pausa_frase}
            salvo = ler_json(cache, {}) if cache else {}
            if salvo.get("chave") == chave:
                ppm_voz = salvo["ppm_voz"]
            else:
                audio = self._sintetizar(amostra, 1.0)
                ppm_voz = round(len(amostra.split()) / (len(audio) / self.sr / 60), 1)
                if cache:
                    gravar_json(cache, {"chave": chave, "ppm_voz": ppm_voz})
            escala = max(0.75, min(1.35, ppm_voz / float(ppm_alvo)))
            log(f"[narrar] voz {self.nome}: {ppm_voz:.0f} ppm natural; alvo {ppm_alvo:.0f} ppm -> length_scale {escala:.2f}")
        self.escala = round(escala / max(0.5, float(velocidade or 1.0)), 3)

    def assinatura(self) -> dict:
        return {"p": "piper", "voz": self.nome, "escala": self.escala, "pf": self.pausa_frase}

    def paragrafo(self, texto: str, destino: Path) -> None:
        import numpy as np
        audio = self._sintetizar(texto, self.escala).astype(np.float32) / 32767.0
        _gravar_wav(destino, audio, self.sr)


class _ElevenLabs:
    def __init__(self, cfg: dict):
        from .config import chave
        self.key = chave("ELEVENLABS_API_KEY")
        self.voz = cfg.get("elevenlabs_voz") or ""
        self.modelo = cfg.get("elevenlabs_modelo") or "eleven_multilingual_v2"
        if not self.key or not self.voz:
            raise ErroFluxo("ElevenLabs precisa de ELEVENLABS_API_KEY (.env) e estudio.voz.elevenlabs_voz (id da voz)")
        self.escala = 1.0

    def calibrar(self, *_):
        pass

    def assinatura(self) -> dict:
        return {"p": "elevenlabs", "voz": self.voz, "modelo": self.modelo}

    def paragrafo(self, texto: str, destino: Path) -> None:
        from .rede import post_bytes
        mp3 = post_bytes(f"https://api.elevenlabs.io/v1/text-to-speech/{self.voz}?output_format=mp3_44100_128",
                         {"text": texto, "model_id": self.modelo},
                         headers={"xi-api-key": self.key, "Accept": "audio/mpeg"})
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(mp3)


# ------------------------------------------------------------------ montagem
def textos_do_roteiro(ep: Episodio) -> list[str]:
    from .montagem import ler_roteiro
    pars = [p["texto"] for p in ler_roteiro(ep.roteiro)]
    if not pars:
        raise ErroFluxo(f"roteiro vazio: {ep.roteiro}")
    return pars


def tempos_validos(ep: Episodio, textos: list[str]) -> list[float] | None:
    """Início de cada parágrafo gravado pela narração, se ela foi gerada deste mesmo texto."""
    p = ep.trabalho / "narracao.json"
    if not p.exists() or not ep.narracao.exists():
        return None
    d = ler_json(p)
    if d.get("textos") != hash_curto(textos) or len(d.get("paragrafos", [])) != len(textos):
        return None
    return [x["inicio"] for x in d["paragrafos"]]


def narrar(ep: Episodio, provedor: str | None = None, forcar: bool = False) -> dict:
    import numpy as np
    perfil = ep.perfil()
    cfg = dict(perfil["estudio"]["voz"])
    if provedor:
        cfg["provedor"] = provedor
    prov = cfg.get("provedor", "piper")
    textos = textos_do_roteiro(ep)
    meta_p = ep.trabalho / "narracao.json"
    anterior = ler_json(meta_p) if meta_p.exists() else None
    if ep.narracao.exists() and anterior is None and not forcar:
        log("[narrar] narracao.wav colocada por você: mantida (use --forcar para gerar uma nova)")
        return {"provedor": "externa", "paragrafos": []}
    if prov == "windows":
        return _narrar_windows(ep, cfg, textos, anterior, forcar)
    if prov == "piper":
        motor = _Piper(cfg, perfil["idioma"])
        if cfg.get("ajustar_ao_ritmo", True):
            motor.calibrar(textos, perfil["estudio"].get("palavras_por_minuto"), cfg.get("velocidade", 1.0),
                           ep.trabalho / "tts" / "calibracao.json")
        else:
            motor.escala = round(1.0 / max(0.5, float(cfg.get("velocidade", 1.0))), 3)
    elif prov == "elevenlabs":
        motor = _ElevenLabs(cfg)
    else:
        raise ErroFluxo(f"provedor de voz desconhecido: {prov} (piper, windows ou elevenlabs)")
    pausa_par = float(cfg.get("pausa_paragrafo_s", 0.5))
    chave = {"assinatura": motor.assinatura(), "textos": hash_curto(textos), "pausa": pausa_par}
    if anterior and anterior.get("chave") == chave and ep.narracao.exists() and not forcar:
        log(f"[narrar] narração em cache ({anterior['duracao']:.1f}s)")
        return anterior
    cache = ep.trabalho / "tts"
    sufixo = ".mp3" if prov == "elevenlabs" else ".wav"
    trechos = []
    for i, t in enumerate(textos, 1):
        arq = cache / f"{prov}_{hash_curto({'a': motor.assinatura(), 't': t})}{sufixo}"
        progresso(i, len(textos), f"voz do parágrafo {i}")
        if not arq.exists():
            log(f"[narrar] parágrafo {i}/{len(textos)} ({len(t.split())} palavras)")
            motor.paragrafo(t, arq)
        trechos.append(_decodificar(arq))
    silencio = np.zeros(int(pausa_par * SR), np.float32)
    partes, pars, cursor = [np.zeros(int(0.25 * SR), np.float32)], [], 0.25
    for i, (t, a) in enumerate(zip(textos, trechos), 1):
        d = len(a) / SR
        pars.append({"i": i, "inicio": round(cursor, 3), "fim": round(cursor + d, 3), "palavras": len(t.split())})
        partes += [a, silencio]
        cursor += d + pausa_par
    if ep.narracao.exists() and anterior:
        ep.narracao.replace(ep.trabalho / "narracao.anterior.wav")
    _gravar_wav(ep.narracao, np.concatenate(partes))
    dur = round(cursor, 3)
    total_pal = sum(p["palavras"] for p in pars)
    meta = {"chave": chave, "provedor": prov, "voz": motor.assinatura(), "textos": hash_curto(textos),
            "duracao": dur, "ppm": round(total_pal / (dur / 60), 1), "paragrafos": pars}
    gravar_json(meta_p, meta)
    log(f"[narrar] {ep.narracao.name}: {dur:.1f}s, {len(pars)} parágrafos, {meta['ppm']:.0f} palavras/min ({prov})")
    return meta


def _narrar_windows(ep: Episodio, cfg: dict, textos: list[str], anterior: dict | None, forcar: bool) -> dict:
    """Usa ferramentas/tts_provisorio.ps1 (voz OneCore) e lê a duração de cada parágrafo gerado."""
    pausa = float(cfg.get("pausa_paragrafo_s", 0.5))
    vel = float(cfg.get("velocidade", 1.0)) * 1.1
    chave = {"assinatura": {"p": "windows", "voz": cfg.get("windows_voz", "Daniel"), "vel": vel},
             "textos": hash_curto(textos), "pausa": pausa}
    if anterior and anterior.get("chave") == chave and ep.narracao.exists() and not forcar:
        log("[narrar] narração em cache (voz do Windows)")
        return anterior
    script = RAIZ / "ferramentas" / "tts_provisorio.ps1"
    rodar(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script, "-Episodio", ep.pasta,
           "-Voz", cfg.get("windows_voz", "Daniel"), "-Velocidade", f"{vel:.2f}", "-Pausa", f"{pausa:.2f}"])
    arquivos = sorted((ep.trabalho / "tts").glob("p[0-9][0-9][0-9].wav"))
    pars, cursor = [], 0.0
    for i, (t, a) in enumerate(zip(textos, arquivos), 1):
        d = _duracao_wav(a)
        pars.append({"i": i, "inicio": round(cursor, 3), "fim": round(cursor + d, 3), "palavras": len(t.split())})
        cursor += d + pausa
    from .util import duracao
    dur = round(duracao(ep.narracao), 3)
    meta = {"chave": chave, "provedor": "windows", "voz": chave["assinatura"], "textos": hash_curto(textos),
            "duracao": dur, "ppm": round(sum(p["palavras"] for p in pars) / (dur / 60), 1),
            "paragrafos": pars if len(pars) == len(textos) else []}
    gravar_json(ep.trabalho / "narracao.json", meta)
    log(f"[narrar] {ep.narracao.name}: {dur:.1f}s (voz do Windows, provisória)")
    return meta
