"""Corte sincronizado: um trecho de uma fonte vira o episódio inteiro (podcast, entrevista, vídeo falado).

`fv recortar <ep> --fonte ID --de S --ate S`:
  - recodifica o trecho em fontes/corte.mp4 (o original não é tocado);
  - extrai o áudio desse trecho para narracao.wav (a fala da própria fonte é a narração);
  - marca o episódio como "sincronizado": a timeline usa o vídeo no mesmo tempo do áudio,
    um item por plano (câmera), e as legendas vêm da transcrição, não do roteiro.
"""
from __future__ import annotations

from .episodio import Episodio
from .fontes import registrar_fontes
from .util import ErroFluxo, exigir, gravar_json, log, rodar

ID_CORTE = "corte"


def recortar(ep: Episodio, fonte: str, de: float, ate: float, forcar: bool = False) -> None:
    fontes = registrar_fontes(ep)
    if fonte not in fontes:
        raise ErroFluxo(f"fonte '{fonte}' não registrada. Disponíveis: {', '.join(fontes)}")
    if fonte == ID_CORTE:
        raise ErroFluxo("escolha a fonte original, não o corte já gerado")
    meta = fontes[fonte]
    if not (0 <= de < ate):
        raise ErroFluxo("intervalo inválido: use --de menor que --ate")
    ate = min(ate, meta["duracao"])
    destino = ep.fontes_dir / f"{ID_CORTE}.mp4"
    if (destino.exists() or ep.narracao.exists()) and not forcar:
        raise ErroFluxo(f"{destino.name} ou narracao.wav já existem neste episódio. Use --forcar para substituir "
                        "(o vídeo original não é afetado)")
    dur = ate - de
    log(f"[recortar] {fonte} {de:.2f}s → {ate:.2f}s ({dur:.2f}s) -> {destino}")
    rodar([exigir("ffmpeg"), "-y", "-v", "error", "-ss", f"{de:.3f}", "-i", meta["caminho"], "-t", f"{dur:.3f}",
           "-map", "0:v:0", "-map", "0:a:0?", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", destino])
    rodar([exigir("ffmpeg"), "-y", "-v", "error", "-i", destino, "-vn", "-ac", "2", "-ar", "48000",
           "-c:a", "pcm_s16le", ep.narracao])
    cfg = ep.config
    cfg["sincronizado"] = {"fonte": ID_CORTE, "origem": {"fonte": fonte, "de": round(de, 3), "ate": round(ate, 3),
                                                         "url": meta.get("url"), "titulo": meta.get("titulo_original")}}
    gravar_json(ep.pasta / "episodio.json", cfg)
    log("[recortar] pronto. Próximo: fv analisar → fv timeline → fv render")
