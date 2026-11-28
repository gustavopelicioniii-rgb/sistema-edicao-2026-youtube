"""Vídeos de banco por parágrafo: Pexels, Pixabay e acervo local (escolhido por CLIP).

Para cada parágrafo do roteiro (diretiva @busca), calcula quantos clipes ele precisa pelo tempo dele na
narração, busca nos provedores na ordem do perfil (estudio.midia.provedores), baixa para fontes/ (ou só
referencia o arquivo do acervo em fontes.txt) e grava os créditos em trabalho/midia.json. Por fim escreve
@fontes no roteiro.txt: cada parágrafo usa o material buscado para ele e o CLIP escolhe o trecho.

Um @fontes que você escreveu à mão (sem o comentário "// fv midia" acima) é respeitado e não é buscado.
"""
from __future__ import annotations

import math
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .config import chave
from .episodio import Episodio
from .util import RAIZ, ErroFluxo, gravar_json, hash_curto, ler_json, log, progresso, slug

MARCA = "// fv midia"
INICIO_ACERVO = "# >>> acervo (gerado por fv midia; não edite entre as marcas)"
FIM_ACERVO = "# <<< acervo"
EXT_VIDEO = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}


class Indisponivel(Exception):
    """Provedor sem chave ou sem material configurado (é pulado, não é erro)."""


def clipes_necessarios(dur_s: float, take_medio_s: float, cfg: dict) -> int:
    takes = max(1, math.ceil(dur_s / max(0.5, take_medio_s)))
    n = math.ceil(takes * float(cfg.get("clipes_por_take", 0.5)))
    return int(max(int(cfg.get("min_por_paragrafo", 2)), min(int(cfg.get("max_por_paragrafo", 6)), n)))


def _cache_json(pasta: Path, nome: str, params: dict, buscar, validade_h: float = 24):
    """Respostas de API guardadas por 24 h (exigência do Pixabay; poupa a cota do Pexels)."""
    arq = pasta / f"{nome}_{hash_curto(params)}.json"
    if arq.exists() and time.time() - arq.stat().st_mtime < validade_h * 3600:
        return ler_json(arq)
    dados = buscar()
    gravar_json(arq, dados)
    return dados


# ------------------------------------------------------------------ Pexels
def escolher_arquivo_pexels(arquivos: list[dict], alvo: int = 1080, vertical: bool = False) -> dict | None:
    ok = [f for f in arquivos if f.get("file_type") == "video/mp4" and f.get("width") and f.get("height")
          and f.get("link") and ((f["height"] > f["width"]) == vertical)]
    if not ok:
        return None
    lado = (lambda f: f["width"]) if vertical else (lambda f: f["height"])
    bons = [f for f in ok if 720 <= lado(f) <= alvo] or [f for f in ok if lado(f) >= 720] or ok
    return min(bons, key=lambda f: (abs(lado(f) - alvo), (f.get("fps") or 30) > 31))


class Pexels:
    nome, prefixo = "pexels", "px"
    URL = "https://api.pexels.com/v1/videos/search"

    def __init__(self, cfg: dict, vertical: bool, cache: Path):
        self.key = chave("PEXELS_API_KEY")
        if not self.key:
            raise Indisponivel("sem PEXELS_API_KEY")
        self.cfg, self.vertical, self.cache = cfg, vertical, cache

    def buscar(self, consulta: str, n: int) -> list[dict]:
        from .rede import get_json
        params = {"query": consulta, "orientation": "portrait" if self.vertical else "landscape", "size": "medium",
                  "per_page": 30, "locale": "en-US"}
        d = _cache_json(self.cache, "pexels", params,
                        lambda: get_json(self.URL, params, headers={"Authorization": self.key}))
        out = []
        for v in d.get("videos") or []:
            dur = v.get("duration") or 0
            if not self.cfg["duracao_min_s"] <= dur <= self.cfg["duracao_max_s"]:
                continue
            f = escolher_arquivo_pexels(v.get("video_files") or [], int(self.cfg["altura_alvo"]), self.vertical)
            if not f:
                continue
            u = v.get("user") or {}
            out.append({"provedor": self.nome, "id": f"{self.prefixo}_{v['id']}", "url": f["link"],
                        "largura": f["width"], "altura": f["height"], "duracao": dur, "pagina": v.get("url"),
                        "autor": u.get("name"), "autor_url": u.get("url"), "licenca": "Licença Pexels"})
        return out


# ------------------------------------------------------------------ Pixabay
def escolher_arquivo_pixabay(videos: dict, alvo: int = 1080, vertical: bool = False) -> dict | None:
    ordem = ("medium", "small", "large", "tiny") if alvo >= 1080 else ("small", "medium", "tiny", "large")
    for k in ordem:
        f = videos.get(k) or {}
        if f.get("url") and f.get("width") and f.get("height") and (f["height"] > f["width"]) == vertical:
            return f
    return None


class Pixabay:
    nome, prefixo = "pixabay", "pb"
    URL = "https://pixabay.com/api/videos/"

    def __init__(self, cfg: dict, vertical: bool, cache: Path):
        self.key = chave("PIXABAY_API_KEY")
        if not self.key:
            raise Indisponivel("sem PIXABAY_API_KEY")
        self.cfg, self.vertical, self.cache = cfg, vertical, cache

    def buscar(self, consulta: str, n: int) -> list[dict]:
        from .rede import get_json
        params = {"q": consulta[:100], "video_type": "film", "per_page": 30, "safesearch": "true", "lang": "en"}
        d = _cache_json(self.cache, "pixabay", params, lambda: get_json(self.URL, {**params, "key": self.key}))
        out = []
        for h in d.get("hits") or []:
            dur = h.get("duration") or 0
            if not self.cfg["duracao_min_s"] <= dur <= self.cfg["duracao_max_s"]:
                continue
            f = escolher_arquivo_pixabay(h.get("videos") or {}, int(self.cfg["altura_alvo"]), self.vertical)
            if not f:
                continue
            out.append({"provedor": self.nome, "id": f"{self.prefixo}_{h['id']}", "url": f["url"],
                        "largura": f["width"], "altura": f["height"], "duracao": dur, "pagina": h.get("pageURL"),
                        "autor": h.get("user"),
                        "autor_url": f"https://pixabay.com/users/{h.get('user')}-{h.get('user_id')}/",
                        "licenca": "Licença de conteúdo Pixabay"})
        return out


# ------------------------------------------------------------------ acervo local
ARQ_LICENCA = "_licenca.json"
_PALAVRAS_VAZIAS = {"the", "and", "with", "for", "from", "into", "onto", "over", "under", "near", "its", "his", "her",
                    "their", "this", "that", "mixkit", "ready", "full", "free", "stock", "video", "footage", "clip",
                    "1080p", "720p", "2160p"}


def licenca_de(arq: Path, raizes: list[Path]) -> dict:
    """_licenca.json mais próximo do arquivo (subindo até a raiz do acervo/trilhas). {} = acervo próprio."""
    for pasta in [arq.parent, *arq.parent.parents]:
        p = pasta / ARQ_LICENCA
        if p.exists():
            try:
                return ler_json(p)
            except (ErroFluxo, ValueError):
                return {}
        if pasta in raizes:
            break
    return {}


def palavras(texto: str) -> set[str]:
    import re
    return {w for w in re.findall(r"[a-z]+", texto.lower()) if len(w) >= 3 and w not in _PALAVRAS_VAZIAS}


def bonus_nome(consulta: str, arq: Path) -> float:
    """Nomes descritivos (ex.: mixkit-aerial-view-of-a-city-at-night-4567-hd-ready.mp4) reforçam o CLIP."""
    comum = palavras(consulta) & palavras(arq.stem.replace("-", " ").replace("_", " "))
    return min(0.04, 0.015 * len(comum))


def pasta_indice(arq: Path) -> Path:
    return RAIZ / "acervo_indice" / f"{slug(arq.stem)[:30]}_{hash_curto(str(Path(arq)))}"


def semear_cache(ep: Episodio, fid: str, arq: Path) -> bool:
    """Copia planos, embeddings e quadros já calculados no índice do acervo para a análise do episódio.
    As chaves de cache são as mesmas (mesmo arquivo, mesmos parâmetros); se não baterem, o analisar refaz."""
    import shutil
    origem = pasta_indice(arq)
    pares = [(origem / "cenas.json", f"{fid}.cenas.json"), (origem / "clip.npz", f"{fid}.clip.npz"),
             (origem / "clip.json", f"{fid}.clip.json")]
    if not all(o.exists() for o, _ in pares):
        return False
    destino = ep.trabalho / "analise"
    destino.mkdir(parents=True, exist_ok=True)
    for o, nome in pares:
        if not (destino / nome).exists():
            shutil.copy2(o, destino / nome)
    if (origem / "quadros").exists() and not (destino / "quadros" / fid).exists():
        shutil.copytree(origem / "quadros", destino / "quadros" / fid)
    return True


def pastas_da_lista(lista: list[str]) -> list[Path]:
    out = []
    for p in lista or []:
        q = Path(p)
        q = q if q.is_absolute() else RAIZ / q
        if q.exists():
            out.append(q.resolve())
    return out


class Acervo:
    """Pastas de vídeos (seus ou baixados à mão de bancos como a Mixkit). Indexadas uma vez (planos + CLIP,
    cache em acervo_indice/). Um _licenca.json na pasta diz a origem e a licença; com "uso_comercial": false
    os arquivos ficam fora de canais monetizados (estudio.monetizado)."""
    nome, prefixo = "acervo", "ac"

    def __init__(self, cfg: dict, perfil: dict):
        self.raizes = pastas_da_lista(cfg.get("acervo"))
        todos = sorted({a for q in self.raizes for a in q.rglob("*") if a.suffix.lower() in EXT_VIDEO
                        and not a.name.endswith(".part")})
        monetizado = bool(perfil["estudio"].get("monetizado", True))
        self.licencas = {a: licenca_de(a, self.raizes) for a in todos}
        self.arquivos = [a for a in todos if not (monetizado and self.licencas[a].get("uso_comercial") is False)]
        if len(self.arquivos) < len(todos):
            log(f"[midia] acervo: {len(todos) - len(self.arquivos)} vídeo(s) fora (licença sem uso comercial)")
        if not self.arquivos:
            raise Indisponivel("acervo vazio (coloque vídeos em fluxo-video/acervo ou ajuste estudio.midia.acervo)")
        self.sel = perfil["selecao"]
        self.limiar = float(cfg.get("acervo_limiar", 0.22))
        self._indice = None

    def _indexar(self):
        from .analise import detectar_cenas, dividir_planos, embeddings_planos
        if self._indice is not None:
            return self._indice
        indice = []
        for arq in self.arquivos:
            pasta = pasta_indice(arq)
            pasta.mkdir(parents=True, exist_ok=True)
            cenas = detectar_cenas(arq, self.sel["cena_limiar"], self.sel["cena_min_s"], pasta / "cenas.json")
            cenas = dividir_planos(cenas, float(self.sel.get("plano_max_s", 6.0)))
            emb, stats = embeddings_planos(arq, cenas, pasta / "clip.npz", pasta / "quadros")
            indice.append((arq, cenas, emb, stats))
        self._indice = indice
        log(f"[midia] acervo: {len(indice)} vídeo(s) indexados")
        return indice

    def buscar(self, consulta: str, n: int) -> list[dict]:
        from .analise import texto_para_vetor
        vet = texto_para_vetor(consulta)
        out = []
        for arq, cenas, emb, stats in self._indexar():
            if emb is None or not len(emb):
                continue
            sims = emb @ vet
            validos = [(float(s), c) for s, c, st in zip(sims, cenas, stats) if st["lum"] >= self.sel["luminancia_minima"]]
            if not validos:
                continue
            score, c = max(validos, key=lambda x: x[0])
            score += bonus_nome(consulta, arq)
            if score >= self.limiar:
                lic = self.licencas.get(arq) or {}
                out.append({"provedor": self.nome, "id": f"{self.prefixo}_{slug(arq.stem)[:18]}_{hash_curto(str(arq))[:4]}",
                            "caminho": str(arq), "score": round(score, 4), "pagina": None, "autor": None,
                            "origem": lic.get("origem"), "site": lic.get("site"),
                            "licenca": lic.get("licenca") or "acervo próprio"})
        return sorted(out, key=lambda x: -x["score"])


# ------------------------------------------------------------------ imagens geradas por IA (Cloudflare)
class ImagensIA:
    """Imagens da Cloudflare Workers AI (FLUX.1 schnell, cota grátis diária) quando o banco de vídeos não basta.
    Ficam por último na lista de provedores: só completam o que faltou. Cada imagem vira fontes/ia_<hash>.mp4
    (imagem parada do tamanho do vídeo, com movimento quando o perfil não define movimentos)."""
    nome, prefixo = "ia", "ia"

    def __init__(self, cfg: dict, perfil: dict):
        from . import imagens_ia
        if not imagens_ia.disponivel():
            raise Indisponivel(imagens_ia.problema_chaves() or "sem CLOUDFLARE_ACCOUNT_ID e CLOUDFLARE_API_TOKEN no .env")
        self.cfg = {"modelo": imagens_ia.MODELO_PADRAO, "passos": 4, "estilo": "", **(cfg.get("ia") or {})}

    def buscar(self, consulta: str, n: int) -> list[dict]:
        from . import imagens_ia
        out = []
        for k in range(n):
            prompt = imagens_ia.prompt_de_cena(consulta, self.cfg.get("estilo"), k)
            out.append({"provedor": self.nome, "id": f"{self.prefixo}_{hash_curto({'p': prompt, 'm': self.cfg['modelo']})}",
                        "prompt": prompt, "modelo": self.cfg["modelo"], "passos": int(self.cfg["passos"]),
                        "pagina": None, "autor": None, "gerada_por_ia": True,
                        "licenca": "imagem gerada por IA (Cloudflare Workers AI, FLUX.1 schnell — Apache 2.0)"})
        return out


def gerar_clipe_ia(ep: Episodio, perfil: dict, c: dict, k: int) -> None:
    from . import imagens_ia
    from .episodio import FORMATOS
    W, H = FORMATOS[perfil["formato"]]
    img = imagens_ia.gerar_imagem(c["prompt"], ep.trabalho / "imagens_ia" / f"{c['id']}.jpg", c["modelo"], c["passos"],
                                  limite_diario=float((perfil["estudio"]["midia"].get("ia") or {}).get(
                                      "limite_diario_neurons", imagens_ia.COTA_GRATIS * 0.95)))
    dur = max(4.0, min(8.0, float(perfil["ritmo"]["take_max_s"]) + 0.5))
    movimento = None
    if not (perfil.get("efeitos") or {}).get("movimentos"):  # sem movimento no perfil, imagem parada fica sem vida
        movimento = ("zoom_in", "deriva_esq", "zoom_out", "deriva_dir")[k % 4]
    imagens_ia.imagem_para_clipe(img, ep.pasta / c["arquivo"], dur, W, H, int(perfil["fps"]), movimento)


# ------------------------------------------------------------------ roteiro.txt
def _blocos(linhas: list[str]) -> list[tuple[list[str], list[str]]]:
    """Divide o roteiro em (linhas antes do parágrafo: diretivas/comentários/vazias, linhas do parágrafo).
    Mesma regra do ler_roteiro: o parágrafo termina em linha vazia ou diretiva."""
    out, bloco, i = [], [], 0
    while i < len(linhas):
        s = linhas[i].strip()
        if not s or s.startswith("@") or s.startswith("//"):
            bloco.append(linhas[i])
            i += 1
            continue
        texto = []
        while i < len(linhas) and linhas[i].strip() and not linhas[i].strip().startswith("@"):
            texto.append(linhas[i])
            i += 1
        out.append((bloco, texto))
        bloco = []
    if bloco:
        out.append((bloco, []))
    return out


def fontes_manuais(roteiro: str) -> dict[int, bool]:
    """Parágrafos (1..n) que já têm @fontes escrito à mão."""
    out, n = {}, 0
    for bloco, texto in _blocos(roteiro.splitlines()):
        if not texto:
            continue
        n += 1
        for k, l in enumerate(bloco):
            if l.strip().startswith("@fontes") and not (k and bloco[k - 1].strip().startswith(MARCA)):
                out[n] = True
    return out


def aplicar_fontes(roteiro: str, fontes_por_par: dict[int, list[str]]) -> str:
    """Troca os @fontes gerados por fv midia (marcados) pelos novos; os manuais ficam como estão."""
    saida, n = [], 0
    for bloco, texto in _blocos(roteiro.splitlines()):
        limpo, k = [], 0
        while k < len(bloco):
            l = bloco[k].strip()
            if l.startswith(MARCA) and k + 1 < len(bloco) and bloco[k + 1].strip().startswith("@fontes"):
                k += 2
                continue
            limpo.append(bloco[k])
            k += 1
        if texto:
            n += 1
            ids = fontes_por_par.get(n)
            manual = any(l.strip().startswith("@fontes") for l in limpo)
            if ids and not manual:
                pos = next((j for j, l in enumerate(limpo) if l.strip().startswith("@busca")), len(limpo))
                limpo[pos:pos] = [MARCA, f"@fontes: {', '.join(ids)}"]
        saida += limpo + texto
    return "\n".join(saida) + "\n"


def _gravar_bloco_acervo(ep: Episodio, itens: dict[str, str]) -> None:
    linhas = ep.fontes_txt.read_text(encoding="utf-8").splitlines() if ep.fontes_txt.exists() else []
    if INICIO_ACERVO in linhas:
        a = linhas.index(INICIO_ACERVO)
        b = linhas.index(FIM_ACERVO, a) if FIM_ACERVO in linhas[a:] else len(linhas) - 1
        linhas = linhas[:a] + linhas[b + 1:]
    if itens:
        linhas += [INICIO_ACERVO, *[f"{k}={Path(v).as_posix()}" for k, v in itens.items()], FIM_ACERVO]
    ep.fontes_txt.write_text("\n".join(linhas) + "\n", encoding="utf-8")


# ------------------------------------------------------------------ orquestração
def _duracoes_paragrafos(ep: Episodio, textos: list[str], ppm: float) -> list[float]:
    from .narrador import tempos_validos
    from .util import duracao
    inicios = tempos_validos(ep, textos)
    if inicios:
        meta = ler_json(ep.trabalho / "narracao.json")
        return [p["fim"] - p["inicio"] + 0.5 for p in meta["paragrafos"]]
    palavras = [len(t.split()) for t in textos]
    total = sum(palavras) or 1
    dur = duracao(ep.narracao) if ep.narracao.exists() else total / ppm * 60
    return [dur * p / total for p in palavras]


def provedores(perfil: dict, cache: Path) -> list:
    cfg = perfil["estudio"]["midia"]
    vertical = perfil["formato"] == "vertical"
    fabricas = {"pexels": lambda: Pexels(cfg, vertical, cache), "pixabay": lambda: Pixabay(cfg, vertical, cache),
                "acervo": lambda: Acervo(cfg, perfil), "ia": lambda: ImagensIA(cfg, perfil)}
    ativos = []
    for nome in cfg.get("provedores") or []:
        if nome not in fabricas:
            raise ErroFluxo(f"provedor de mídia desconhecido: {nome} (pexels, pixabay, acervo, ia)")
        try:
            ativos.append(fabricas[nome]())
        except Indisponivel as e:
            log(f"[midia] {nome} indisponível: {e}")
    if not ativos:
        raise ErroFluxo("nenhum provedor de mídia disponível: coloque PEXELS_API_KEY ou PIXABAY_API_KEY (vídeos) "
                        "ou CLOUDFLARE_ACCOUNT_ID + CLOUDFLARE_API_TOKEN (imagens por IA) no .env do projeto, "
                        "ou vídeos seus em fluxo-video/acervo")
    return ativos


def preparar(ep: Episodio, forcar: bool = False) -> dict:
    from .montagem import ler_roteiro
    from .rede import baixar_arquivo
    perfil = ep.perfil()
    cfg = perfil["estudio"]["midia"]
    pars = ler_roteiro(ep.roteiro)
    if not pars:
        raise ErroFluxo(f"roteiro vazio: {ep.roteiro}")
    texto_roteiro = ep.roteiro.read_text(encoding="utf-8")
    manuais = fontes_manuais(texto_roteiro)
    textos = [p["texto"] for p in pars]
    alternativas = {}
    rj = ep.pasta / "roteiro.json"
    if rj.exists():
        rp = ler_json(rj).get("paragrafos") or []
        if len(rp) == len(pars):
            alternativas = {i + 1: p.get("busca_alternativa", "") for i, p in enumerate(rp)}
    buscas = {}
    for i, p in enumerate(pars, 1):
        b = next((" | ".join(d["args"]) or d["kv"].get("texto", "") for d in p["diretivas"] if d["nome"] == "busca"), "")
        buscas[i] = b
    duracoes = _duracoes_paragrafos(ep, textos, float(perfil["estudio"]["palavras_por_minuto"]))
    meta_p = ep.trabalho / "midia.json"
    meta = ler_json(meta_p, {"itens": {}, "paragrafos": {}})
    if forcar:
        meta["paragrafos"] = {}
    ep.garantir_pastas()
    cache_api = ep.trabalho / "banco_cache"
    ativos = None
    usados = {fid for p in meta["paragrafos"].values() for fid in p.get("fontes", [])}
    novos_downloads = []
    from . import mistura
    mist = mistura.config(perfil)
    assin = mistura.assinatura(mist)
    precisas = {i: clipes_necessarios(duracoes[i - 1], perfil["ritmo"]["take_medio_s"], cfg)
                for i in range(1, len(textos) + 1) if buscas[i] and not manuais.get(i)}
    alvo_img = mistura.distribuir(precisas, mist["pct"]) if mist else {}
    if mist:
        log(f"[midia] mistura: {round(mist['pct'] * 100)}% imagens ({mist['origem']}) — "
            f"{sum(alvo_img.values())} de {sum(precisas.values())} clipe(s) como imagem")
    ia_prov, sem_ia = None, False

    def provedor_ia():
        nonlocal ia_prov, sem_ia
        if ia_prov is None and not sem_ia:
            ia_prov = next((p for p in ativos if p.nome == "ia"), None)
            if ia_prov is None:
                try:
                    ia_prov = ImagensIA(cfg, perfil)
                except Indisponivel as e:
                    log(f"[midia] imagens por IA indisponíveis: {e}")
                    sem_ia = True
        return ia_prov

    def completar(escolhidos, consultas, provs, ate):
        for consulta in consultas:
            if not consulta or len(escolhidos) >= ate:
                continue
            for prov in provs:
                if len(escolhidos) >= ate:
                    break
                try:
                    cands = prov.buscar(consulta, ate - len(escolhidos))
                except ErroFluxo as e:
                    log(f"[midia] {prov.nome} falhou para '{consulta}': {e}")
                    continue
                for c in cands:
                    if c["id"] in usados or any(c["id"] == e["id"] for e in escolhidos):
                        continue
                    escolhidos.append({**c, "busca": consulta})
                    if len(escolhidos) >= ate:
                        break

    for i, txt in enumerate(textos, 1):
        progresso(i, len(textos), f"buscando mídia do parágrafo {i}")
        if manuais.get(i):
            log(f"[midia] parágrafo {i}: @fontes manual mantido")
            meta["paragrafos"].pop(str(i), None)
            continue
        busca = buscas[i]
        if not busca:
            continue
        precisa = precisas[i]
        atual = meta["paragrafos"].get(str(i))
        if (atual and atual.get("busca") == busca and atual.get("mistura") == assin
                and len(atual.get("fontes", [])) >= min(precisa, atual.get("precisa", 0))
                and all(_existe(ep, meta["itens"].get(f)) for f in atual["fontes"])):
            continue
        if atual:
            usados -= set(atual.get("fontes", []))
        if ativos is None:
            ativos = provedores(perfil, cache_api)
        consultas = [busca, alternativas.get(i, "")]
        # imagens enviadas por você para este parágrafo continuam nele (e contam como material já escolhido)
        escolhidos = [{**meta["itens"][f], "busca": busca} for f in (atual or {}).get("fontes", [])
                      if f.startswith("us_") and f in meta["itens"] and _existe(ep, meta["itens"][f])
                      and mistura.usa_usuario(mist)]
        if mist is None:
            completar(escolhidos, consultas, ativos, precisa)
        else:
            n_img = alvo_img.get(i, 0)
            if n_img > len(escolhidos) and mistura.usa_ia(mist) and provedor_ia():
                completar(escolhidos, consultas, [ia_prov], n_img)
            videos = [p for p in ativos if p.nome != "ia"]
            completar(escolhidos, consultas, videos, max(precisa, len(escolhidos) + precisa - n_img))
            # faltou vídeo (ou imagem): o outro tipo completa, para o parágrafo não ficar sem material
            if len(escolhidos) < precisa and mist["pct"] > 0 and mistura.usa_ia(mist) and provedor_ia():
                completar(escolhidos, consultas, [ia_prov], precisa)
            if not escolhidos and provedor_ia():
                completar(escolhidos, consultas, [ia_prov], 1)
        for c in escolhidos:
            usados.add(c["id"])
            if c["provedor"] != "acervo":
                c["arquivo"] = f"fontes/{c['id']}.mp4"
                if not (ep.pasta / c["arquivo"]).exists() and not c["id"].startswith("us_"):
                    novos_downloads.append(c)
            meta["itens"][c["id"]] = dict(c)
        meta["paragrafos"][str(i)] = {"busca": busca, "precisa": precisa, "mistura": assin,
                                      "fontes": [c["id"] for c in escolhidos]}
        falta = precisa - len(escolhidos)
        n_im = sum(1 for c in escolhidos if mistura.eh_imagem(c["id"]))
        log(f"[midia] parágrafo {i}: {len(escolhidos)}/{precisa} clipe(s) para '{busca}'"
            + (f" ({n_im} imagem(ns))" if n_im else "")
            + (f" — faltaram {falta} (o CLIP reaproveita o material)" if falta > 0 else ""))
    if novos_downloads:
        n_ia = sum(1 for c in novos_downloads if c["provedor"] == "ia")
        log(f"[midia] {len(novos_downloads) - n_ia} clipe(s) para baixar" + (f", {n_ia} imagem(ns) para gerar por IA" if n_ia else ""))

        def baixar(c, k):
            if c["provedor"] == "ia":
                gerar_clipe_ia(ep, perfil, c, k)
            else:
                baixar_arquivo(c["url"], ep.pasta / c["arquivo"], max_mb=float(cfg.get("max_mb", 200)))
            return c["id"]

        falhas, sem_cota = [], False
        with ThreadPoolExecutor(max_workers=4) as pool:
            for n, (c, fut) in enumerate([(c, pool.submit(baixar, c, k)) for k, c in enumerate(novos_downloads)], 1):
                try:
                    fut.result()
                    progresso(n, len(novos_downloads), "gerando imagem por IA" if c["provedor"] == "ia" else "baixando vídeo")
                except ErroFluxo as e:
                    falhas.append(c["id"])
                    from .imagens_ia import SemCota
                    if isinstance(e, SemCota):
                        if not sem_cota:
                            log(f"[midia] imagens por IA paradas: {e}")
                        sem_cota = True
                    else:
                        log(f"[midia] {'geração' if c['provedor'] == 'ia' else 'download'} falhou ({c['id']}): {e}")
        if n_ia:
            from .imagens_ia import resumo_uso
            log(f"[midia] Cloudflare: {resumo_uso()}")
        for fid in falhas:
            for p in meta["paragrafos"].values():
                if fid in p["fontes"]:
                    p["fontes"].remove(fid)
            meta["itens"].pop(fid, None)
    # acervo: referenciado em fontes.txt (o arquivo original não é copiado)
    em_uso = {fid for p in meta["paragrafos"].values() for fid in p["fontes"]}
    acervo = {fid: it["caminho"] for fid, it in meta["itens"].items() if it["provedor"] == "acervo" and fid in em_uso}
    _gravar_bloco_acervo(ep, acervo)
    semeados = sum(semear_cache(ep, fid, Path(c)) for fid, c in acervo.items())
    if semeados:
        log(f"[midia] análise de {semeados} clipe(s) do acervo reaproveitada do índice")
    fontes_por_par = {int(k): v["fontes"] for k, v in meta["paragrafos"].items() if v["fontes"]}
    novo = aplicar_fontes(texto_roteiro, fontes_por_par)
    if novo != texto_roteiro:
        ep.roteiro.write_text(novo, encoding="utf-8")
    meta["trilhas"] = preparar_trilhas(ep, perfil)
    meta["creditos"] = creditos(meta, em_uso)
    gravar_json(meta_p, meta)
    total = len(em_uso)
    log(f"[midia] {total} clipe(s) em uso; @fontes atualizado no roteiro.txt")
    return meta


EXT_AUDIO = {".wav", ".mp3", ".m4a", ".flac", ".ogg"}


def preparar_trilhas(ep: Episodio, perfil: dict, maximo: int = 3) -> list[dict]:
    """Se musicas/ do episódio está vazia, copia até 3 trilhas da biblioteca do canal (estudio.trilhas).
    A escolha varia por episódio (rodízio pelo nome) para os vídeos não terem sempre a mesma música.
    Trilhas com "uso_comercial": false no _licenca.json ficam fora de canais monetizados."""
    import shutil
    ep.musicas_dir.mkdir(parents=True, exist_ok=True)
    registro = ep.trabalho / "trilhas.json"
    existentes = sorted(p.name for p in ep.musicas_dir.iterdir() if p.suffix.lower() in EXT_AUDIO)
    if existentes:
        salvas = {t["arquivo"]: t for t in ler_json(registro, [])}
        return [salvas.get(n, {"arquivo": n, "origem": None, "licenca": "do episódio"}) for n in existentes]
    raizes = pastas_da_lista(perfil["estudio"].get("trilhas"))
    monetizado = bool(perfil["estudio"].get("monetizado", True))
    arquivos = []
    for q in raizes:
        for a in sorted(q.rglob("*")):
            if a.suffix.lower() in EXT_AUDIO and not (monetizado and licenca_de(a, raizes).get("uso_comercial") is False):
                arquivos.append(a)
    if not arquivos:
        log("[midia] sem trilha: coloque músicas em fluxo-video/trilhas (ou em musicas/ do episódio)")
        return []
    k = int(hash_curto(ep.nome), 16) % len(arquivos)
    escolhidas = [arquivos[(k + i) % len(arquivos)] for i in range(min(maximo, len(arquivos)))]
    info = []
    for n, a in enumerate(escolhidas, 1):
        destino = ep.musicas_dir / f"{n:02d}_{a.name}"
        shutil.copy2(a, destino)
        lic = licenca_de(a, raizes)
        info.append({"arquivo": destino.name, "original": str(a), "origem": lic.get("origem"), "site": lic.get("site"),
                     "licenca": lic.get("licenca") or "biblioteca própria"})
    gravar_json(registro, info)
    log(f"[midia] trilha(s) da biblioteca: {', '.join(t['arquivo'] for t in info)}")
    return info


def _existe(ep: Episodio, item: dict | None) -> bool:
    if not item:
        return False
    if item.get("provedor") == "acervo":
        return Path(item["caminho"]).exists()
    return (ep.pasta / item["arquivo"]).exists()


SITES = {"pexels": ("Pexels", "https://www.pexels.com"), "pixabay": ("Pixabay", "https://pixabay.com")}


def creditos(meta: dict, em_uso: set[str]) -> list[dict]:
    """Um crédito por (origem, autor): Pexels/Pixabay com autor; acervo só quando o _licenca.json diz a origem."""
    out, vistos = [], set()
    for fid in sorted(em_uso):
        it = meta["itens"].get(fid) or {}
        if it.get("gerada_por_ia"):
            continue  # imagem de IA não é de banco: vira aviso de conteúdo sintético na publicação
        if it.get("provedor") in SITES:
            origem, site = SITES[it["provedor"]]
        elif it.get("origem"):
            origem, site = it["origem"], it.get("site")
        else:
            continue  # acervo próprio: sem crédito
        chave_autor = (origem, it.get("autor"))
        if chave_autor in vistos:
            continue
        vistos.add(chave_autor)
        out.append({"tipo": "video", "origem": origem, "site": site, "autor": it.get("autor"),
                    "autor_url": it.get("autor_url"), "pagina": it.get("pagina")})
    for t in meta.get("trilhas") or []:
        if t.get("origem") and (t["origem"], None, "musica") not in vistos:
            vistos.add((t["origem"], None, "musica"))
            out.append({"tipo": "musica", "origem": t["origem"], "site": t.get("site"), "autor": None})
    return out
