"""Thumbnails 1280×720 a partir dos melhores quadros do próprio episódio.

Quadro: semelhança CLIP com 'thumbnail.busca' do roteiro.json + nitidez + cor + brilho; quadros com rosto
(YuNet) ganham bônus e o texto vai para o lado oposto ao rosto. Texto: 'thumbnail.texto' (2–4 palavras;
*palavra* = destaque) com contorno grosso e sombra, nas cores do perfil.
Saída: saida/thumbnail_1.jpg … _N.jpg (< 2 MB, exigência do YouTube) e saida/thumbnails.jpg (lado a lado).
"""
from __future__ import annotations

import math
from pathlib import Path

from .episodio import Episodio
from .util import ErroFluxo, exigir, gravar_json, ler_json, log, rodar

W, H = 1280, 720
LIMITE_BYTES = 2 * 1024 * 1024
PASTA_FONTES = Path(r"C:\Windows\Fonts")
FONTES = {"impact": "impact.ttf", "arial black": "ariblk.ttf", "arial": "arialbd.ttf", "segoe ui black": "seguibl.ttf",
          "segoe ui": "segoeuib.ttf", "georgia": "georgiab.ttf", "verdana": "verdanab.ttf",
          "bahnschrift": "bahnschrift.ttf", "calibri": "calibrib.ttf"}
LAYOUTS = ("esquerda", "direita", "inferior")


def achar_fonte(nome: str) -> str:
    for candidato in (FONTES.get((nome or "").lower()), nome, "impact.ttf", "arialbd.ttf"):
        if not candidato:
            continue
        p = Path(candidato)
        for q in (p, PASTA_FONTES / p.name):
            if q.exists():
                return str(q)
    raise ErroFluxo(f"fonte '{nome}' não encontrada em {PASTA_FONTES}")


def tokens(texto: str, maiusculas: bool = True) -> list[tuple[str, bool]]:
    """'O FIM DO *OURO*' -> [('O', False), ('FIM', False), ('DO', False), ('OURO', True)]."""
    out = []
    for w in texto.split():
        destaque = w.startswith("*") or w.endswith("*")
        w = w.strip("*")
        if w:
            out.append((w.upper() if maiusculas else w, destaque))
    if out and not any(d for _, d in out):
        i = max(range(len(out)), key=lambda k: len(out[k][0]))  # sem marcação: destaca a palavra mais longa
        out[i] = (out[i][0], True)
    return out


def quebrar(toks: list[tuple[str, bool]], medir, largura: float, max_linhas: int = 3) -> list[list] | None:
    """Quebra gulosa em linhas que caibam na largura; None se não couber em max_linhas."""
    linhas, atual = [], []
    for t in toks:
        tentativa = atual + [t]
        if atual and medir(" ".join(x for x, _ in tentativa)) > largura:
            linhas.append(atual)
            atual = [t]
        else:
            atual = tentativa
    if atual:
        linhas.append(atual)
    if len(linhas) > max_linhas or any(medir(" ".join(x for x, _ in l)) > largura for l in linhas):
        return None
    return linhas


def ajustar(toks, fonte_path: str, caixa_w: float, caixa_h: float, max_linhas: int = 3):
    from PIL import ImageFont
    for tam in range(200, 47, -6):
        f = ImageFont.truetype(fonte_path, tam)
        medir = lambda s, f=f: f.getlength(s)
        linhas = quebrar(toks, medir, caixa_w, max_linhas)
        if linhas and len(linhas) * tam * 1.02 <= caixa_h:
            return f, tam, linhas
    f = ImageFont.truetype(fonte_path, 48)
    return f, 48, quebrar(toks, lambda s: f.getlength(s), caixa_w, 6) or [toks]


def _cor_legivel(hex_cor: str, reserva: str = "#ffd400") -> str:
    h = (hex_cor or "").lstrip("#")
    if len(h) != 6:
        return reserva
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return hex_cor if max(r, g, b) >= 140 else reserva


def _rgb(hex_cor: str) -> tuple[int, int, int]:
    h = hex_cor.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def cobrir(img, foco_x: float | None = None):
    """Redimensiona para cobrir 1280×720 e recorta (centrado no foco horizontal, se houver)."""
    from PIL import Image
    esc = max(W / img.width, H / img.height)
    img = img.resize((max(W, round(img.width * esc)), max(H, round(img.height * esc))), Image.LANCZOS)
    cx = (foco_x if foco_x is not None else 0.5) * img.width
    x0 = int(min(max(0, cx - W / 2), img.width - W))
    y0 = (img.height - H) // 2
    return img.crop((x0, y0, x0 + W, y0 + H))


def _gradiente(layout: str):
    import numpy as np
    from PIL import Image
    if layout == "inferior":
        y = np.linspace(0, 1, H)[:, None]
        a = np.clip((y - 0.45) / 0.55, 0, 1) ** 1.2 * 225
        a = np.repeat(a, W, axis=1)
    else:
        x = np.linspace(0, 1, W)[None, :]
        t = 1 - x if layout == "esquerda" else x
        a = np.clip((t - 0.35) / 0.65, 0, 1) ** 1.1 * 215
        a = np.repeat(a, H, axis=0)
    return Image.fromarray(a.astype("uint8"), "L")


def compor(img, texto: str, layout: str, estilo: int, cfg: dict, ident: dict, foco_x: float | None = None):
    """Monta uma thumbnail. estilo 0 = palavra destacada colorida; 1 = palavra em tarja colorida."""
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter
    base = cobrir(img.convert("RGB"), foco_x)
    base = ImageEnhance.Contrast(base).enhance(1.12)
    base = ImageEnhance.Color(base).enhance(1.22)
    base = ImageEnhance.Sharpness(base).enhance(1.3)
    preto = Image.new("RGB", (W, H), (0, 0, 0))
    base = Image.composite(preto, base, _gradiente(layout))
    toks = tokens(texto, bool(cfg.get("maiusculas", True)))
    if not toks:
        return base
    fonte = achar_fonte(cfg.get("fonte") or ident.get("fonte_titulo") or "Impact")
    margem = 52
    if layout == "inferior":
        caixa = (margem, H * 0.56, W - 2 * margem, H * 0.40)
    else:
        caixa = (margem if layout == "esquerda" else W * 0.42, H * 0.08, W * 0.58 - margem, H * 0.84)
    f, tam, linhas = ajustar(toks, fonte, caixa[2], caixa[3], 2 if layout == "inferior" else 3)
    cor_txt = _rgb(cfg.get("cor_texto") or "#ffffff")
    cor_dest = _rgb(_cor_legivel(cfg.get("cor_destaque") or ident.get("cor_primaria", "")))
    contorno = _rgb(cfg.get("contorno") or "#000000")
    altura_linha = tam * 1.02
    y = caixa[1] + (caixa[3] - altura_linha * len(linhas)) / 2
    if layout == "inferior":
        y = caixa[1] + caixa[3] - altura_linha * len(linhas)
    sombra = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    camada = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ds, dc = ImageDraw.Draw(sombra), ImageDraw.Draw(camada)
    traco = max(4, tam // 13)
    espaco = f.getlength(" ")
    for linha in linhas:
        larg = f.getlength(" ".join(x for x, _ in linha))
        if layout == "inferior":
            x = (W - larg) / 2
        elif layout == "esquerda":
            x = caixa[0]
        else:
            x = caixa[0] + caixa[2] - larg
        for palavra, dest in linha:
            lw = f.getlength(palavra)
            ds.text((x + 7, y + 7), palavra, font=f, fill=(0, 0, 0, 170))
            if dest and estilo == 1:
                pad = tam * 0.08
                dc.rounded_rectangle((x - pad, y + tam * 0.06, x + lw + pad, y + tam * 1.0), radius=int(tam * 0.12),
                                     fill=(*cor_dest, 255))
                dc.text((x, y), palavra, font=f, fill=(12, 12, 12, 255))
            else:
                dc.text((x, y), palavra, font=f, fill=(*(cor_dest if dest else cor_txt), 255),
                        stroke_width=traco, stroke_fill=(*contorno, 255))
            x += lw + espaco
        y += altura_linha
    sombra = sombra.filter(ImageFilter.GaussianBlur(6))
    final = base.convert("RGBA")
    final.alpha_composite(sombra)
    final.alpha_composite(camada)
    return final.convert("RGB")


# ------------------------------------------------------------------ escolha do quadro
def _nitidez(arq: Path) -> float:
    import cv2
    img = cv2.imread(str(arq), cv2.IMREAD_GRAYSCALE)
    if img is None:
        return 0.0
    return min(1.0, math.log10(float(cv2.Laplacian(img, cv2.CV_64F).var()) + 1) / 3)


def rostos(img_bgr) -> list[tuple[float, float, float]]:
    """(cx, cy, largura) relativos de cada rosto, via YuNet."""
    import cv2
    from .enquadramento import _garantir_modelo
    h, w = img_bgr.shape[:2]
    esc = 640 / w
    peq = cv2.resize(img_bgr, (640, int(h * esc)))
    det = cv2.FaceDetectorYN.create(str(_garantir_modelo()), "", (peq.shape[1], peq.shape[0]), 0.75, 0.3, 20)
    _, faces = det.detect(peq)
    if faces is None:
        return []
    return [((x + fw / 2) / peq.shape[1], (y + fh / 2) / peq.shape[0], fw / peq.shape[1])
            for x, y, fw, fh, *_ in faces if fw / peq.shape[1] >= 0.05]


def candidatos(ep: Episodio, busca: str, n: int = 9) -> list[dict]:
    from .analise import buscar
    usados = set()
    if ep.timeline.exists():
        for i in ler_json(ep.timeline)["video"]:
            if i["tipo"] == "clipe":
                usados.add(i["fonte"])
    rank = buscar(ep, busca, top=0)
    pasta_q = ep.trabalho / "analise" / "quadros"
    out = []
    for r in rank[: max(60, n * 6)]:
        q = pasta_q / r["fonte"] / f"{r['plano']:04d}.jpg"
        if not q.exists() or r["lum"] < 45:
            continue
        nota = r["score"] + 0.05 * _nitidez(q) + 0.03 * min(1.0, r["sat"] / 160) + (0.01 if r["fonte"] in usados else 0)
        nota -= 0.03 if r["lum"] > 215 else 0
        out.append({**r, "nota": round(nota, 4)})
    out.sort(key=lambda x: -x["nota"])
    escolhidos, por_fonte = [], {}
    for c in out:  # no máximo 2 quadros por fonte, para as variantes não ficarem iguais
        if por_fonte.get(c["fonte"], 0) >= 2:
            continue
        por_fonte[c["fonte"]] = por_fonte.get(c["fonte"], 0) + 1
        escolhidos.append(c)
        if len(escolhidos) >= n:
            break
    return escolhidos


def _extrair(fonte: str, t: float, destino: Path) -> Path:
    destino.parent.mkdir(parents=True, exist_ok=True)
    rodar([exigir("ffmpeg"), "-y", "-v", "error", "-ss", f"{t:.3f}", "-i", fonte, "-frames:v", "1", "-q:v", "2", destino])
    return destino


def gerar(ep: Episodio, *, pasta_saida: Path | None = None, usar_ia: bool = True,
          previa: tuple[Path, float] | None = None) -> list[Path]:
    import cv2
    from PIL import Image
    from .fontes import fontes_registradas
    perfil = ep.perfil()
    cfg = perfil["estudio"]["thumbnail"]
    rj = ep.pasta / "roteiro.json"
    dados = ler_json(rj) if rj.exists() else {}
    thumb = dados.get("thumbnail") or {}
    titulos = dados.get("titulos") or [ep.config.get("titulo") or ep.nome]
    from .roteirista import texto_thumbnail
    texto = texto_thumbnail(thumb.get("texto") or "", titulos, dados.get("paragrafos") or [])
    busca = thumb.get("busca") or texto.replace("*", "")
    tem_planos = (ep.trabalho / "planos.json").exists()
    if not tem_planos and not previa:
        raise ErroFluxo("rode 'analisar' antes da thumbnail (faltam os planos do episódio)")
    fontes = fontes_registradas(ep)
    cands = candidatos(ep, busca) if tem_planos else []
    if not cands and previa:
        arquivo_previa, duracao = previa
        fontes["previa"] = {"caminho": str(arquivo_previa)}
        cands = [{"fonte": "previa", "inicio": duracao * frac, "fim": duracao * frac,
                  "nota": 0, "origem": "quadro da abertura"} for frac in (0.22, 0.48, 0.75)]
    if not cands:
        raise ErroFluxo("nenhum quadro utilizável para a thumbnail")
    saida = pasta_saida or ep.saida
    pasta = (pasta_saida or ep.trabalho) / "thumbnail"
    for k, c in enumerate(cands):
        arq = _extrair(fontes[c["fonte"]]["caminho"], (c["inicio"] + c["fim"]) / 2, pasta / f"quadro_{k}.png")
        img = cv2.imread(str(arq))
        c["arquivo"], c["rostos"] = arq, rostos(img) if img is not None else []
        c["nota"] += 0.02 * min(2, len(c["rostos"]))
    cands.sort(key=lambda x: -x["nota"])
    n = max(1, int(cfg.get("variantes", 3)))
    # as últimas variantes usam fundos gerados por IA (ia_variantes, padrão 1); as outras, quadros do próprio vídeo
    n_ia = max(0, min(n - 1, int(cfg.get("ia_variantes", 1)))) if usar_ia and n >= 2 else 0
    cands_ia = []
    for k in range(n_ia):
        fundo_ia = _fundo_ia(cfg, busca, pasta, k, perfil, ep.nome)
        if not fundo_ia:
            break
        img_ia = cv2.imread(str(fundo_ia))
        cands_ia.append({"arquivo": fundo_ia, "rostos": rostos(img_ia) if img_ia is not None else [], "fonte": "ia",
                         "inicio": 0.0, "fim": 0.0, "origem": "ia"})
    saidas, registro = [], []
    saida.mkdir(parents=True, exist_ok=True)
    for v in range(n):
        k_ia = v - (n - len(cands_ia))
        c = cands_ia[k_ia] if k_ia >= 0 else cands[v % len(cands)]
        foco = None
        layout = LAYOUTS[v % len(LAYOUTS)]
        if c["rostos"]:
            maior = max(c["rostos"], key=lambda r: r[2])
            foco = maior[0]
            if layout != "inferior":
                layout = "direita" if maior[0] < 0.5 else "esquerda"
        img = compor(Image.open(c["arquivo"]), texto, layout, v % 2, cfg, perfil["identidade"], foco)
        destino = saida / f"thumbnail_{v + 1}.jpg"
        for q in (92, 86, 78):
            img.save(destino, "JPEG", quality=q, optimize=True)
            if destino.stat().st_size < LIMITE_BYTES:
                break
        saidas.append(destino)
        origem = c.get("origem", "quadro")
        registro.append({"arquivo": destino.name, "origem": origem, "fonte": c["fonte"],
                         "tempo": round((c["inicio"] + c["fim"]) / 2, 2), "layout": layout})
        quadro = "fundo gerado por IA" if origem == "ia" else f"quadro {c['fonte']}@{(c['inicio'] + c['fim']) / 2:.1f}s"
        log(f"[thumbnail] {destino.name}: {quadro}, texto à {layout}, {len(c['rostos'])} rosto(s)")
    folha = Image.new("RGB", (640 * len(saidas) + 16 * (len(saidas) - 1), 360), (20, 20, 20))
    for k, s in enumerate(saidas):
        folha.paste(Image.open(s).resize((640, 360)), (k * 656, 0))
    folha.save(saida / "thumbnails.jpg", "JPEG", quality=88)
    gravar_json(saida / "thumbnails.json", registro)
    return saidas


ESTILO_THUMB_IA = ("dramatic high-contrast photograph, vivid colors, cinematic lighting, one clear subject on the right "
                   "side, empty dark area on the left, no text, no letters, no watermark, no logo")


VARIACOES_THUMB = ("", "extreme close-up, emotional expression", "wide dramatic scene, strong contrast",
                   "surprising detail in the foreground", "bold color palette, high saturation")


def _fundo_ia(cfg: dict, busca: str, pasta: Path, k: int = 0, perfil: dict | None = None,
              episodio: str | None = None) -> Path | None:
    """Fundo gerado por IA para uma variante: Gemini API (com as referências do canal: rosto, personagem) quando houver
    GEMINI_API_KEY, senão Cloudflare Workers AI. cfg.ia=false desliga; cfg.ia_provedor força "gemini" ou "cloudflare"."""
    if cfg.get("ia") is False:
        return None
    from . import imagens_gemini, imagens_ia
    variacao = VARIACOES_THUMB[k % len(VARIACOES_THUMB)]
    prompt = ", ".join(x for x in (busca, variacao, cfg.get("ia_estilo") or ESTILO_THUMB_IA) if x)
    provedor = cfg.get("ia_provedor") or ("gemini" if imagens_gemini.disponivel() else "cloudflare")
    try:
        if provedor == "gemini" and imagens_gemini.disponivel():
            refs = list(cfg.get("referencias") or []) or list(
                ((((perfil or {}).get("estudio") or {}).get("midia") or {}).get("ia") or {}).get("referencias") or [])
            if refs:
                prompt += ", keep the same person or character as in the reference images"
            vertical = (perfil or {}).get("formato") == "vertical"
            return imagens_gemini.gerar_imagem(prompt, pasta / f"fundo_ia_{k}.jpg", "9:16" if vertical else "16:9",
                                               refs, episodio, "thumbnail")
        if not imagens_ia.disponivel():
            return None
        return imagens_ia.gerar_imagem(prompt, pasta / f"fundo_ia_{k}.jpg", passos=int(cfg.get("ia_passos", 6)))
    except ErroFluxo as e:
        log(f"[thumbnail] fundo por IA não gerado ({e}); seguem quadros do vídeo")
        return None
