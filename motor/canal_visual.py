"""Capa e avatar dos canais no Studio OS (cartões de "Meus canais" e da Visão geral).

As imagens ficam em painel/canal-<perfil>-capa.jpg e painel/canal-<perfil>-avatar.jpg (servidas em /estatico/,
fora do git) e o endereço é gravado no registro do canal (studio_os, recurso "canais").

- enviar: qualquer imagem vira capa 1280×440 (recorte central no formato do cartão) ou avatar 256×256;
- automático: a capa sai do melhor quadro SEM TEXTO dos vídeos do próprio canal (os quadros que a etapa de
  thumbnail guarda em trabalho/thumbnail/, ou um quadro do MP4); o avatar é um monograma com as iniciais
  na cor de destaque do perfil.
"""
from __future__ import annotations

import io
import re
from pathlib import Path

from .util import EPISODIOS, RAIZ, ErroFluxo, exigir, ler_json, rodar

PASTA = RAIZ / "painel"
TAMANHOS = {"capa": (1280, 440), "avatar": (256, 256)}
PERFIL_OK = re.compile(r"^[A-Za-z0-9_-]{1,80}$")


def _arquivo(perfil: str, tipo: str) -> Path:
    if not PERFIL_OK.match(perfil or "") or tipo not in TAMANHOS:
        raise ErroFluxo("canal ou tipo de imagem inválido")
    return PASTA / f"canal-{perfil}-{tipo}.jpg"


def _cobrir(img, w: int, h: int):
    from PIL import Image
    esc = max(w / img.width, h / img.height)
    img = img.resize((max(w, round(img.width * esc)), max(h, round(img.height * esc))), Image.LANCZOS)
    x, y = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((x, y, x + w, y + h))


def _gravar(perfil: str, tipo: str, img) -> str:
    destino = _arquivo(perfil, tipo)
    _cobrir(img.convert("RGB"), *TAMANHOS[tipo]).save(destino, "JPEG", quality=90, optimize=True)
    from .studio_os import post
    url = f"/estatico/{destino.name}"
    post("canais", {"acao": "salvar", "perfil": perfil, f"{tipo}_url": url})
    return url


def salvar_upload(perfil: str, tipo: str, dados: bytes) -> str:
    from PIL import Image, UnidentifiedImageError
    try:
        img = Image.open(io.BytesIO(dados))
        img.load()
    except (UnidentifiedImageError, OSError) as e:
        raise ErroFluxo("não consegui abrir essa imagem (use JPG, PNG ou WebP)") from e
    return _gravar(perfil, tipo, img)


def _nota(img) -> float:
    """Nitidez × cor × brilho razoável: boa capa é nítida, colorida e nem escura nem estourada."""
    import cv2
    import numpy as np
    p = img.convert("RGB").resize((480, 270))
    hsv = np.asarray(p.convert("HSV"), dtype=float)
    sat, lum = hsv[..., 1].mean() / 255, hsv[..., 2].mean() / 255
    cinza = np.asarray(p.convert("L"), dtype=np.uint8)
    # detalhe = fração da imagem com bordas: degradê, tela lisa ou quadro desfocado ficam perto de zero,
    # e uma etiqueta de texto num canto não engana (ao contrário da variância, dominada por poucas bordas)
    detalhe = min(1.0, float((cv2.Canny(cinza, 60, 160) > 0).mean()) / 0.08)
    brilho = 1 - min(1.0, abs(lum - 0.5) * 2)
    return (0.3 + sat) * detalhe ** 2 * (0.3 + brilho)


def _quadros_do_canal(perfil: str) -> list[Path]:
    out = []
    for cfg in EPISODIOS.glob("*/episodio.json"):
        try:
            if ler_json(cfg).get("perfil") != perfil:
                continue
        except (ErroFluxo, ValueError):
            continue
        out += sorted((cfg.parent / "trabalho" / "thumbnail").glob("quadro_*.png"))
        if not out:  # episódio antigo, sem quadros guardados: um quadro do MP4
            mp4 = sorted((cfg.parent / "saida").glob("*_horizontal.mp4"))
            if mp4:
                alvo = cfg.parent / "trabalho" / "capa_canal_quadro.png"
                if not alvo.exists():
                    from .util import duracao
                    t = duracao(mp4[0]) * 0.3
                    rodar([exigir("ffmpeg"), "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", mp4[0], "-frames:v", "1", alvo])
                out.append(alvo)
    return out


def _cor(perfil: str) -> tuple[int, int, int]:
    from .episodio import carregar_perfil
    h = (carregar_perfil(perfil)["identidade"].get("cor_primaria") or "#fa443a").lstrip("#")
    try:
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return (250, 68, 58)


def iniciais(nome: str) -> str:
    palavras = [p for p in re.split(r"[\s_-]+", nome) if p and p.lower() not in ("de", "do", "da", "e", "the")]
    return "".join(p[0] for p in palavras[:2]).upper() or "?"


def monograma(nome: str, cor: tuple[int, int, int]):
    from PIL import Image, ImageDraw, ImageFont
    w = 512
    img = Image.new("RGB", (w, w), (14, 15, 18))
    d = ImageDraw.Draw(img)
    escura = tuple(int(c * 0.28) for c in cor)
    d.ellipse((10, 10, w - 10, w - 10), fill=escura, outline=cor, width=18)
    texto = iniciais(nome)
    from .thumbnail import achar_fonte
    fonte = ImageFont.truetype(achar_fonte("Arial Black"), 250 if len(texto) == 1 else 190)
    caixa = d.textbbox((0, 0), texto, font=fonte)
    x = (w - (caixa[2] - caixa[0])) / 2 - caixa[0]
    y = (w - (caixa[3] - caixa[1])) / 2 - caixa[1]
    d.text((x, y), texto, font=fonte, fill=tuple(min(255, int(c * 0.6 + 110)) for c in cor))
    return img


def gerar_automatico(perfil: str, capa: bool = True, avatar: bool = True, nome: str | None = None) -> dict:
    from PIL import Image
    _arquivo(perfil, "capa")  # valida o nome
    out = {}
    if capa:
        quadros = _quadros_do_canal(perfil)
        if not quadros:
            raise ErroFluxo("esse canal ainda não tem vídeo produzido para tirar a capa; envie uma imagem")
        melhor = max(quadros, key=lambda q: _nota(Image.open(q)))
        out["capa_url"] = _gravar(perfil, "capa", Image.open(melhor))
        out["capa_origem"] = str(melhor.relative_to(RAIZ)).replace("\\", "/")
    if avatar:
        out["avatar_url"] = _gravar(perfil, "avatar", monograma(nome or perfil, _cor(perfil)))
    return out


def remover(perfil: str, tipo: str) -> None:
    _arquivo(perfil, tipo).unlink(missing_ok=True)
    from .studio_os import post
    post("canais", {"acao": "salvar", "perfil": perfil, f"{tipo}_url": None})

