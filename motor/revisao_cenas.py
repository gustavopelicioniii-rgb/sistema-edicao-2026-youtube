"""Revisar cenas: entre a montagem e o render, você vê cada cena (a frase dita + a imagem) e corrige as fracas.

- `substituir_fracas`: logo depois da montagem, as cenas com semelhança baixa (CLIP abaixo do limiar) ganham uma
  imagem gerada por IA (Gemini, se houver chave; senão Cloudflare), em vez de ficarem com uma imagem errada do banco.
  Liga/desliga em estudio.midia.ia_automatica do perfil; no máximo `ia_automatica_max` cenas por vídeo.
- `estado`: as cenas da timeline com quadro, frase, origem e o sinal de "fraca".
- `alternativas` / `trocar`: outras opções do próprio material do episódio (busca CLIP) e a troca do take.
- `gerar_ia` / `usar_imagem`: imagem nova para uma cena (IA ou enviada por você), registrada como fonte.
- `aprovar`: grava a assinatura da timeline aprovada; a produção segue do render.

Com a revisão ligada (`fv produzir ... --revisar-cenas` ou a opção na Nova produção), a produção para depois da
montagem até você aprovar.
"""
from __future__ import annotations

import hashlib
import io
import shutil
from datetime import datetime
from pathlib import Path

from .episodio import FORMATOS, Episodio
from .util import ErroFluxo, exigir, gravar_json, hash_curto, ler_json, log, rodar

ARQ = "revisao_cenas.json"
MAX_IA_PADRAO = 12
LIMITE_IMAGEM_MB = 25


# ------------------------------------------------------------------ liga/desliga e aprovação
def ativa(ep: Episodio) -> bool:
    return bool((ep.config.get("estudio") or {}).get("revisar_cenas"))


def ativar(ep: Episodio, valor: bool = True) -> None:
    cfg = ep.config
    cfg.setdefault("estudio", {})["revisar_cenas"] = bool(valor)
    gravar_json(ep.pasta / "episodio.json", cfg)


def _assinatura(ep: Episodio) -> str | None:
    return hashlib.sha1(ep.timeline.read_bytes()).hexdigest() if ep.timeline.exists() else None


def aprovada(ep: Episodio) -> bool:
    a = _assinatura(ep)
    return bool(a) and ler_json(ep.trabalho / ARQ, {}).get("aprovada") == a


def aprovar(ep: Episodio) -> dict:
    a = _assinatura(ep)
    if not a:
        raise ErroFluxo("o episódio ainda não tem montagem para aprovar")
    gravar_json(ep.trabalho / ARQ, {"aprovada": a, "quando": datetime.now().isoformat(timespec="seconds")})
    return {"aprovada": True}


# ------------------------------------------------------------------ leitura das cenas
def _quadro(ep: Episodio, fonte: str, tempo: float, fontes: dict) -> str | None:
    """JPG pequeno do instante `tempo` da fonte (cache em trabalho/revisao/)."""
    meta = fontes.get(fonte) or {}
    arq = Path(meta.get("caminho") or "")
    if not arq.is_file():
        return None
    t = max(0.0, min(float(tempo), float(meta.get("duracao") or tempo) - 0.05))
    destino = ep.trabalho / "revisao" / f"{fonte}_{int(t * 1000)}.jpg"
    if not destino.exists():
        destino.parent.mkdir(parents=True, exist_ok=True)
        try:
            rodar([exigir("ffmpeg"), "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", str(arq), "-frames:v", "1",
                   "-vf", "scale=480:-2", str(destino)])
        except ErroFluxo:
            return None
    return destino.relative_to(ep.pasta).as_posix() if destino.exists() else None


def _palavras(ep: Episodio) -> list[dict]:
    """Palavras com tempo, na grafia do roteiro (como as legendas), não como o reconhecimento de voz ouviu."""
    palavras = ler_json(ep.trabalho / "transcricao.json", {}).get("palavras") or []
    if palavras and ep.roteiro.exists():
        try:
            from .legendas import alinhar_ao_roteiro
            from .montagem import ler_roteiro
            palavras, _ = alinhar_ao_roteiro(palavras, " ".join(p["texto"] for p in ler_roteiro(ep.roteiro)))
        except Exception:  # noqa: BLE001 - sem alinhamento, fica o texto ouvido
            pass
    return palavras


def _frase(palavras: list[dict], inicio: float, fim: float) -> str:
    return " ".join(w["p"] for w in palavras if inicio - 0.05 <= float(w["inicio"]) < fim).strip()


def _origem(fid: str, info: dict) -> str:
    if info.get("gerada_por_ia") or fid.startswith("ia_"):
        return "ia"
    if fid.startswith("us_"):
        return "sua"
    return "banco"


def _limiar(perfil: dict) -> float:
    return float((perfil.get("selecao") or {}).get("clip_limiar") or 0.25)


def fraca(item: dict, limiar: float) -> bool:
    if item.get("tipo") != "clipe" or item.get("selecao") == "manual" or item.get("aprovada"):
        return False
    c = item.get("confianca")
    return bool(item.get("revisar")) or (isinstance(c, (int, float)) and c < limiar)


def estado(ep: Episodio) -> dict:
    base = {"ativa": ativa(ep), "cenas": [], "fracas": 0}
    if not ep.timeline.exists():
        return {**base, "estado": "aguardando"}
    tl = ler_json(ep.timeline)
    fontes = ler_json(ep.trabalho / "fontes.json", {})
    midia = ler_json(ep.trabalho / "midia.json", {}).get("itens", {})
    palavras = _palavras(ep)
    limiar = _limiar(ep.perfil())
    cenas = []
    for item in sorted(tl["video"], key=lambda i: i["inicio"]):
        dur = item["fim"] - item["inicio"]
        cena = {"id": item["id"], "inicio": round(item["inicio"], 2), "fim": round(item["fim"], 2),
                "paragrafo": item.get("paragrafo"), "tipo": item.get("tipo"),
                "frase": _frase(palavras, item["inicio"], item["fim"]), "busca": item.get("busca") or ""}
        if item.get("tipo") == "clipe":
            fid = item.get("fonte") or ""
            vel = item.get("velocidade") or 1
            cena.update(fonte=fid, origem=_origem(fid, midia.get(fid) or {}), confianca=item.get("confianca"),
                        fraca=fraca(item, limiar), ia_automatica=bool(item.get("ia_automatica")),
                        manual=item.get("selecao") == "manual",
                        quadro=_quadro(ep, fid, (item.get("entrada") or 0) + dur * vel / 2, fontes))
        else:
            cena.update(animacao=item.get("habilidade") or item.get("template"), fraca=False)
            fundo = ((item.get("midias") or {}).get("fundo") or {}).get("fonte")
            cena["quadro"] = _quadro(ep, fundo, ((item.get("midias") or {}).get("fundo") or {}).get("entrada") or 0,
                                     fontes) if fundo else None
        cenas.append(cena)
    fracas = sum(1 for c in cenas if c.get("fraca"))
    return {**base, "estado": "aprovada" if aprovada(ep) else "pronta", "cenas": cenas, "fracas": fracas,
            "ia_disponivel": _ia_disponivel()}


# ------------------------------------------------------------------ alterar uma cena
def _item(tl: dict, ident: str) -> dict:
    item = next((i for i in tl["video"] if i["id"] == ident), None)
    if not item:
        raise ErroFluxo("cena não encontrada")
    if item.get("tipo") != "clipe":
        raise ErroFluxo("esta cena é uma animação: ajuste no editor da timeline")
    return item


def _alterar(ep: Episodio, ident: str, mudancas: dict) -> dict:
    """Troca a fonte/entrada de um take com as mesmas regras do editor e grava (sem render)."""
    from . import edicao
    with edicao.ESCRITA:
        bruto = ep.timeline.read_bytes()
        tl = ler_json(ep.timeline)
        _item(tl, ident)
        novo = edicao._alterar(tl, {ident: {**mudancas, "revisar": False}})
        fontes = ler_json(ep.trabalho / "fontes.json", {})
        edicao.validar_timeline(novo, fontes, ep, tl)
        (ep.trabalho / edicao.ANTERIOR).write_bytes(bruto)
        gravar_json(ep.timeline, novo)
    return next(i for i in novo["video"] if i["id"] == ident)


def alternativas(ep: Episodio, ident: str, n: int = 8) -> list[dict]:
    """Outros trechos do material já baixado deste episódio, pela semelhança com a busca/frase da cena."""
    from .analise import buscar
    tl = ler_json(ep.timeline)
    item = _item(tl, ident)
    fontes = ler_json(ep.trabalho / "fontes.json", {})
    palavras = _palavras(ep)
    consulta = item.get("busca") or _frase(palavras, item["inicio"], item["fim"])
    if not consulta:
        raise ErroFluxo("a cena não tem busca nem frase para comparar")
    dur = (item["fim"] - item["inicio"]) * (item.get("velocidade") or 1)
    out = []
    for p in buscar(ep, consulta, top=0):
        if p["fonte"] == item.get("fonte") and abs(p["inicio"] - (item.get("entrada") or 0)) < 1:
            continue
        duracao = float((fontes.get(p["fonte"]) or {}).get("duracao") or 0)
        entrada = round(min(p["inicio"], max(0.0, duracao - dur - 0.05)), 3)
        if duracao < dur + 0.05:
            continue
        out.append({"fonte": p["fonte"], "entrada": entrada, "score": p["score"],
                    "quadro": _quadro(ep, p["fonte"], entrada + dur / 2, fontes)})
        if len(out) >= n:
            break
    return out


def trocar(ep: Episodio, ident: str, fonte: str, entrada: float) -> dict:
    if not isinstance(fonte, str) or type(entrada) not in (int, float):
        raise ErroFluxo("escolha uma alternativa")
    return _alterar(ep, ident, {"fonte": fonte, "entrada": round(float(entrada), 3)})


# ------------------------------------------------------------------ imagem nova (IA ou sua)
def _ia_disponivel() -> str | None:
    from . import imagens_gemini, imagens_ia
    if imagens_gemini.disponivel():
        return "gemini"
    if imagens_ia.disponivel():
        return "cloudflare"
    return None


def _prompt(perfil: dict, consulta: str) -> str:
    from .imagens_ia import ESTILO_PADRAO
    estilo = ((((perfil.get("estudio") or {}).get("midia") or {}).get("ia") or {}).get("estilo")) or ESTILO_PADRAO
    vertical = perfil.get("formato") == "vertical"
    return f"{consulta}, {estilo}" + (", vertical 9:16 composition" if vertical else "")


def _gerar_imagem(ep: Episodio, perfil: dict, consulta: str, destino: Path) -> tuple[Path, str]:
    from . import imagens_gemini, imagens_ia
    prov = _ia_disponivel()
    if not prov:
        raise ErroFluxo("sem gerador de imagens: configure a Cloudflare ou a Gemini API no .env")
    prompt = _prompt(perfil, consulta)
    if prov == "gemini":
        img = imagens_gemini.gerar_imagem(prompt, destino, "9:16" if perfil.get("formato") == "vertical" else "16:9",
                                          episodio=ep.nome, uso="cena")
        return img, "gerada por IA (Gemini API)"
    limite = float((((perfil.get("estudio") or {}).get("midia") or {}).get("ia") or {}).get(
        "limite_diario_neurons", imagens_ia.COTA_GRATIS * 0.95))
    return imagens_ia.gerar_imagem(prompt, destino, limite_diario=limite), "gerada por IA (Cloudflare Workers AI)"


def _registrar_fonte(ep: Episodio, fid: str, imagem: Path, dur: float, item_midia: dict, paragrafo: int | None) -> None:
    """Clipe da imagem + registro em fontes.json, planos/quadros (para a busca e as miniaturas) e midia.json."""
    from .imagens_ia import imagem_para_clipe
    perfil = ep.perfil()
    W, H = FORMATOS[perfil["formato"]]
    ep.garantir_pastas()
    clipe = ep.fontes_dir / f"{fid}.mp4"
    imagem_para_clipe(imagem, clipe, dur, W, H, int(perfil["fps"]), None)
    fontes = ler_json(ep.trabalho / "fontes.json", {})
    fontes[fid] = {"caminho": str(clipe), "origem": "local", "duracao": round(dur, 3), "largura": W, "altura": H}
    gravar_json(ep.trabalho / "fontes.json", fontes)
    try:  # a busca por semelhança exige um vetor CLIP por plano; sem CLIP, a fonte só não entra na busca
        import numpy as np
        from .analise import _clip
        from PIL import Image
        c = _clip()
        with c["torch"].no_grad():
            x = c["pre"](Image.open(imagem).convert("RGB")).unsqueeze(0).to(c["dev"])
            f = c["m"].encode_image(x).float()
            vet = (f / f.norm(dim=-1, keepdim=True)).cpu().numpy()
        planos = [p for p in ler_json(ep.trabalho / "planos.json", []) if p.get("fonte") != fid]
        planos.append({"fonte": fid, "plano": 0, "inicio": 0.0, "fim": round(dur, 3), "dur": round(dur, 3),
                       "lum": 100.0, "sat": 40.0})
        pasta_q = ep.trabalho / "analise" / "quadros" / fid
        pasta_q.mkdir(parents=True, exist_ok=True)
        Image.open(imagem).convert("RGB").resize((480, 270)).save(pasta_q / "0000.jpg", "JPEG", quality=85)
        np.savez(ep.trabalho / "analise" / f"{fid}.clip.npz", emb=vet)
        gravar_json(ep.trabalho / "planos.json", planos)
    except Exception as erro:  # noqa: BLE001 - a troca funciona mesmo sem a busca
        log(f"[cenas] {fid} sem vetor CLIP ({erro}); a imagem entra na cena, mas não aparece nas buscas")
    midia = ler_json(ep.trabalho / "midia.json", {"itens": {}, "paragrafos": {}})
    midia.setdefault("itens", {})[fid] = {"id": fid, "arquivo": f"fontes/{fid}.mp4", "paragrafo": paragrafo,
                                          **item_midia}
    gravar_json(ep.trabalho / "midia.json", midia)


def _duracao_clipe(item: dict) -> float:
    dur = (item["fim"] - item["inicio"]) * (item.get("velocidade") or 1)
    return round(min(20.0, max(3.0, dur + 0.6)), 2)


def gerar_ia(ep: Episodio, ident: str, consulta: str | None = None) -> dict:
    tl = ler_json(ep.timeline)
    item = _item(tl, ident)
    palavras = _palavras(ep)
    consulta = (consulta or item.get("busca") or _frase(palavras, item["inicio"], item["fim"])).strip()
    if not consulta:
        raise ErroFluxo("a cena não tem busca nem frase para gerar a imagem")
    perfil = ep.perfil()
    fid = f"ia_{hash_curto({'c': consulta, 'id': ident, 'ep': ep.nome})}"
    img, licenca = _gerar_imagem(ep, perfil, consulta, ep.trabalho / "imagens_ia" / f"{fid}.jpg")
    dur = _duracao_clipe(item)
    _registrar_fonte(ep, fid, img, dur, {"provedor": "ia", "gerada_por_ia": True, "licenca": licenca,
                                          "prompt": consulta, "imagem": img.relative_to(ep.pasta).as_posix()},
                     item.get("paragrafo"))
    return _alterar(ep, ident, {"fonte": fid, "entrada": 0.0})


def usar_imagem(ep: Episodio, ident: str, dados: bytes, nome_arquivo: str = "", extra: dict | None = None) -> dict:
    from PIL import Image, UnidentifiedImageError
    if not dados or len(dados) > LIMITE_IMAGEM_MB * 1024 * 1024:
        raise ErroFluxo(f"a imagem precisa ter até {LIMITE_IMAGEM_MB} MB")
    try:
        img = Image.open(io.BytesIO(dados))
        img.load()
    except (UnidentifiedImageError, OSError) as e:
        raise ErroFluxo("não consegui abrir essa imagem (use JPG, PNG ou WEBP)") from e
    tl = ler_json(ep.timeline)
    item = _item(tl, ident)
    fid = f"us_{hashlib.sha1(dados).hexdigest()[:10]}"
    pasta = ep.fontes_dir / "imagens"
    pasta.mkdir(parents=True, exist_ok=True)
    original = pasta / f"{fid}.jpg"
    img.convert("RGB").save(original, "JPEG", quality=93)
    _registrar_fonte(ep, fid, original, _duracao_clipe(item),
                     {"provedor": "usuario", "licenca": "imagem própria", "imagem": f"fontes/imagens/{fid}.jpg",
                      "nome_original": (nome_arquivo or "")[:120], **(extra or {})}, item.get("paragrafo"))
    return _alterar(ep, ident, {"fonte": fid, "entrada": 0.0})


# ------------------------------------------------------------------ automático, logo depois da montagem
def substituir_fracas(ep: Episodio, perfil: dict, tl: dict) -> dict:
    """Troca por imagem de IA as cenas que o banco não conseguiu cobrir bem (antes de gravar a timeline)."""
    from .mistura import config as mistura_config
    midia_cfg = (perfil.get("estudio") or {}).get("midia") or {}
    if midia_cfg.get("ia_automatica") is False or tl.get("sincronizado"):
        return tl
    m = mistura_config(perfil)
    if m and m.get("origem") == "usuario":
        return tl
    prov = _ia_disponivel()
    limiar = _limiar(perfil)
    fracas = [i for i in tl["video"] if fraca(i, limiar) and not str(i.get("fonte", "")).startswith("us_")]
    if not fracas:
        return tl
    if not prov:
        log(f"[cenas] {len(fracas)} cena(s) fraca(s), mas não há gerador de imagens configurado")
        return tl
    maximo = int(midia_cfg.get("ia_automatica_max", MAX_IA_PADRAO))
    palavras = _palavras(ep)
    trocadas = 0
    for item in sorted(fracas, key=lambda i: i.get("confianca") or 0)[:maximo]:
        consulta = (item.get("busca") or _frase(palavras, item["inicio"], item["fim"])).strip()
        if not consulta:
            continue
        fid = f"ia_{hash_curto({'c': consulta, 'id': item['id'], 'ep': ep.nome})}"
        try:
            img, licenca = _gerar_imagem(ep, perfil, consulta, ep.trabalho / "imagens_ia" / f"{fid}.jpg")
            dur = _duracao_clipe(item)
            _registrar_fonte(ep, fid, img, dur, {"provedor": "ia", "gerada_por_ia": True, "licenca": licenca,
                                                  "prompt": consulta,
                                                  "imagem": img.relative_to(ep.pasta).as_posix()},
                             item.get("paragrafo"))
        except ErroFluxo as erro:
            log(f"[cenas] parei de gerar imagens: {erro}")
            break
        vel = item.get("velocidade") or 1
        item.update(fonte=fid, entrada=0.0, saida=round((item["fim"] - item["inicio"]) * vel, 3), selecao="ia",
                    revisar=False, ia_automatica=True, confianca=None, candidatos=[],
                    motivo=f"imagem gerada por IA: o banco não tinha uma boa opção para '{consulta[:60]}'")
        item.pop("enquadramento", None)
        trocadas += 1
    if trocadas:
        tl["para_revisar"] = [i["id"] for i in tl["video"] if i.get("revisar") and not i.get("aprovada")]
        log(f"[cenas] {trocadas} cena(s) fraca(s) trocada(s) por imagem gerada por IA ({prov})")
    return tl


def descartar_quadros(ep: Episodio) -> None:
    shutil.rmtree(ep.trabalho / "revisao", ignore_errors=True)
