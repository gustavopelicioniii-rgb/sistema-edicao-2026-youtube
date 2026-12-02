"""Ponte Flow: o estúdio escreve os prompts das cenas, monta pacotes para o Agent oficial do Google Flow e importa
sozinho o que você baixar de lá.

Fluxo (caminho A do briefing de 01/12/2026):
1. `preparar`: um prompt em inglês por cena (cada parágrafo do roteiro vira 1 ou mais cenas), com o estilo do canal,
   o formato (16:9 ou 9:16) e um código (`NAVIOS3F2-C034`) que acompanha o arquivo até a timeline.
2. Pacotes de 20 a 50 itens: instrução pronta para colar no Agent do Flow, TXT de um prompt por linha e CSV
   (formato aceito pelas extensões de lote, caminho B), salvos em trabalho/flow/<LOTE>/.
3. Você cola a instrução no Agent, ele gera tudo numa coleção com o nome do lote e você baixa a coleção.
4. `importar`: ZIPs ou arquivos soltos. Cada arquivo cai na cena pelo código no nome; sem código, pela ordem da
   coleção (quando o número bate) ou pela semelhança imagem × busca do parágrafo (CLIP). Reimportar não duplica.
   As imagens entram como "material próprio" (us_*), com prioridade sobre o banco, e marcadas como geradas por IA.

O sistema nunca lê nem guarda login, senha ou cookie do Google: só abre o Flow no navegador e lê a pasta de
downloads. Não há rodízio automático de contas; o uso de cada conta é anotado a cada importação.
"""
from __future__ import annotations

import csv
import hashlib
import io
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .episodio import FORMATOS, Episodio
from .util import EPISODIOS, RAIZ, ErroFluxo, exigir, gravar_json, ler_json, log, progresso, rodar

ARQ_CONTAS = RAIZ / "studio_dados" / "flow.json"
EXT_IMAGEM = {".jpg", ".jpeg", ".png", ".webp"}
EXT_VIDEO = {".mp4", ".mov", ".webm"}
EXT_ACEITAS = EXT_IMAGEM | EXT_VIDEO | {".zip"}
LIMITE_ARQUIVO_MB = 300
TAMANHO_PADRAO, TAMANHO_MIN, TAMANHO_MAX = 40, 5, 50
MAX_POR_PARAGRAFO = 8
FLOW_URL_PADRAO = "https://flow.google.com/"
FONTE_LIMITES = "https://support.google.com/flow/answer/16526234 (consultado em 01/12/2026; confira se mudou)"

# Limites do plano Ultra no Flow. São públicos e mudam: o painel mostra a fonte ao lado.
MODELOS = {
    "nano-banana-pro": {"tipo": "imagem", "nome": "Nano Banana Pro", "limite_dia": 500},
    "nano-banana-2.1": {"tipo": "imagem", "nome": "Nano Banana 2.1", "limite_dia": 1000},
    "veo-3.1-lite": {"tipo": "video", "nome": "Veo 3.1 Lite", "creditos": 5},
}
PLANOS = {"ultra": {"nome": "Ultra (US$ 100/mês)", "creditos_mes": 10_000},
          "ultra-200": {"nome": "Ultra (US$ 200/mês)", "creditos_mes": 25_000}}
MODELO_PADRAO = {"imagem": "nano-banana-pro", "video": "veo-3.1-lite"}
ENQUADRAMENTOS = ["wide establishing shot", "medium shot", "close-up detail shot", "aerial view", "low angle shot",
                  "over-the-shoulder view", "dramatic side light", "symmetrical composition"]
ESTILO_PADRAO = "cinematic documentary photograph, natural light, realistic, highly detailed"
SEM_TEXTO = "no text, no letters, no watermark, no logo"
ID_CONTA = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")
PERFIL_CHROME = re.compile(r"^(Default|Profile \d{1,3})$")


# ------------------------------------------------------------------ códigos
def codigo_episodio(nome: str) -> str:
    """Código curto e estável do episódio: letras do nome + 3 do hash (ex.: NAVIOS3F2)."""
    base = re.sub(r"[^A-Z0-9]", "", nome.upper())[:6] or "EP"
    return base + hashlib.sha1(nome.encode()).hexdigest()[:3].upper()


def _re_cena(codigo: str) -> re.Pattern:
    return re.compile(re.escape(codigo) + r"[-_ ]?C(\d{3,4})(?!\d)", re.I)


def _re_lote(codigo: str) -> re.Pattern:
    return re.compile(re.escape(codigo) + r"[-_ ]?L(\d{2})(?!\d)", re.I)


def _ordem_natural(nome: str):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", nome)]


# ------------------------------------------------------------------ estado do episódio
def _pasta(ep: Episodio) -> Path:
    return ep.trabalho / "flow"


def estado(ep: Episodio) -> dict:
    e = ler_json(_pasta(ep) / "estado.json", {})
    e.setdefault("codigo", codigo_episodio(ep.nome))
    for k, v in (("cenas", []), ("lotes", []), ("hashes", {})):
        e.setdefault(k, v)
    return e


def _gravar(ep: Episodio, e: dict) -> None:
    _pasta(ep).mkdir(parents=True, exist_ok=True)
    gravar_json(_pasta(ep) / "estado.json", e)


def _paragrafos(ep: Episodio) -> list[dict]:
    from .imagens_usuario import _paragrafos as pars
    if not ep.roteiro.exists():
        return []
    return pars(ep)


def _estilo(perfil: dict) -> tuple[str, list[str]]:
    ia = ((perfil.get("estudio") or {}).get("midia") or {}).get("ia") or {}
    estilo = str(ia.get("estilo") or "").strip() or ESTILO_PADRAO
    refs = [str(r) for r in ia.get("referencias") or [] if str(r).strip()]
    return estilo, refs


def _cenas_por_paragrafo(texto: str, take_s: float, pedido) -> int:
    if pedido not in (None, "", "auto"):
        try:
            n = int(pedido)
        except (TypeError, ValueError):
            raise ErroFluxo("cenas por parágrafo: use 'auto' ou um número de 1 a 8") from None
        if not 1 <= n <= MAX_POR_PARAGRAFO:
            raise ErroFluxo("cenas por parágrafo: use 'auto' ou um número de 1 a 8")
        return n
    segundos = len(texto.split()) / 2.5  # ~150 palavras por minuto
    return max(1, min(MAX_POR_PARAGRAFO, round(segundos / max(2.5, take_s))))


def prompt_cena(busca: str, texto: str, estilo: str, formato: str, k: int, tipo: str) -> str:
    assunto = (busca or " ".join(texto.split()[:24])).strip().rstrip(".")
    partes = [assunto, ENQUADRAMENTOS[k % len(ENQUADRAMENTOS)], estilo,
              "vertical 9:16 composition" if formato == "9:16" else "wide horizontal 16:9 composition", SEM_TEXTO]
    if tipo == "video":
        partes.insert(1, "slow cinematic camera movement, no cuts")
    return ", ".join(p for p in partes if p)


def instrucao_lote(lote: dict, cenas: list[dict], formato: str, refs: int) -> str:
    """Texto para colar no Agent do Flow (em inglês, que o Flow entende melhor)."""
    modelo = MODELOS[lote["modelo"]]
    if lote["tipo"] == "video":
        cabeca = (f"Please create {len(cenas)} videos with {modelo['nome']}, 8 seconds each, one for each numbered item "
                  "below, in this exact order.")
    else:
        cabeca = f"Please create {len(cenas)} images with {modelo['nome']}, one for each numbered item below, in this exact order."
    regras = [f"Aspect ratio: {formato}.",
              "Do not ask me for confirmation between items; generate all of them.",
              f'Save every result in a new collection named "{lote["codigo"]}".',
              "If possible, name each result with its code in brackets (for example "
              f'"{cenas[0]["codigo"]}").',
              "Keep the same visual style across all items. No text, letters, logos or watermarks."]
    if refs:
        regras.append("Use the reference images I attached as style references for every item.")
    itens = [f'{i}. [{c["codigo"]}] {c["prompt"]}' for i, c in enumerate(cenas, 1)]
    return "\n".join([cabeca, "", *("- " + r for r in regras), "", *itens]) + "\n"


def _gravar_arquivos_lote(ep: Episodio, e: dict, lote: dict, formato: str, refs: int) -> None:
    por_codigo = {c["codigo"]: c for c in e["cenas"]}
    cenas = [por_codigo[c] for c in lote["itens"] if c in por_codigo]
    pasta = _pasta(ep) / lote["codigo"]
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "instrucao.txt").write_text(instrucao_lote(lote, cenas, formato, refs), encoding="utf-8")
    (pasta / "prompts.txt").write_text("".join(c["prompt"] + "\n" for c in cenas), encoding="utf-8")
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["codigo", "prompt"])
    w.writerows([c["codigo"], c["prompt"]] for c in cenas)
    (pasta / "prompts.csv").write_text(buf.getvalue(), encoding="utf-8-sig")


def _formato(perfil: dict) -> str:
    return "9:16" if perfil.get("formato") == "vertical" else "16:9"


def preparar(ep: Episodio, tipo: str = "imagem", por_paragrafo="auto", tamanho: int = TAMANHO_PADRAO,
             modelo: str | None = None, conta: str | None = None, refazer: bool = False) -> dict:
    """Escreve os prompts das cenas que ainda não têm arquivo e divide em pacotes novos."""
    if tipo not in MODELO_PADRAO:
        raise ErroFluxo("tipo do pacote: imagem ou video")
    modelo = modelo or MODELO_PADRAO[tipo]
    if MODELOS.get(modelo, {}).get("tipo") != tipo:
        raise ErroFluxo("modelo não combina com o tipo do pacote")
    if not TAMANHO_MIN <= int(tamanho) <= TAMANHO_MAX:
        raise ErroFluxo(f"tamanho do pacote: de {TAMANHO_MIN} a {TAMANHO_MAX} itens")
    if conta and conta not in {c["id"] for c in contas()["contas"]}:
        raise ErroFluxo("conta do Flow não cadastrada")
    pars = _paragrafos(ep)
    if not pars:
        raise ErroFluxo("o episódio ainda não tem roteiro: gere ou cole o roteiro antes de preparar o Flow")
    perfil = ep.perfil()
    estilo, refs = _estilo(perfil)
    formato = _formato(perfil)
    take_s = float((perfil.get("ritmo") or {}).get("take_max_s") or 5)
    e = estado(ep)
    if refazer:  # descarta só o que ainda não foi importado
        feitas = [c for c in e["cenas"] if c.get("fid")]
        e["cenas"] = feitas
        e["lotes"] = [l for l in e["lotes"] if any(c["codigo"] in l["itens"] for c in feitas)]
    usados = {int(c["codigo"].rsplit("C", 1)[1]) for c in e["cenas"]}
    ja = {(c["paragrafo"], c["k"], c["tipo"]) for c in e["cenas"]}
    novas = []
    seq = max(usados, default=0)
    for p in pars:
        for k in range(_cenas_por_paragrafo(p["texto"], take_s, por_paragrafo)):
            if (p["i"], k, tipo) in ja:
                continue
            seq += 1
            novas.append({"codigo": f"{e['codigo']}-C{seq:03d}", "paragrafo": p["i"], "k": k, "tipo": tipo,
                          "busca": p["busca"], "resumo": " ".join(p["texto"].split()[:14]),
                          "prompt": prompt_cena(p["busca"], p["texto"], estilo, formato, k, tipo)})
    e["cenas"] += novas
    n_lote = antes = len(e["lotes"])
    for i in range(0, len(novas), int(tamanho)):
        n_lote += 1
        lote = {"codigo": f"{e['codigo']}-L{n_lote:02d}", "tipo": tipo, "modelo": modelo, "conta": conta,
                "itens": [c["codigo"] for c in novas[i:i + int(tamanho)]], "status": "preparado",
                "criado": _agora().isoformat(timespec="seconds"), "importados": 0}
        e["lotes"].append(lote)
    for lote in e["lotes"]:
        _gravar_arquivos_lote(ep, e, lote, formato, len(refs))
    _copiar_referencias(ep, refs)
    _gravar(ep, e)
    log(f"[flow] {len(novas)} cenas novas em {n_lote - antes} pacote(s)" if novas
        else "[flow] nenhuma cena nova: todos os parágrafos já têm prompt")
    garantir_pasta_vigiada()
    return resumo(ep)


def _copiar_referencias(ep: Episodio, refs: list[str]) -> None:
    destino = _pasta(ep) / "referencias"
    for r in refs:
        p = Path(r) if Path(r).is_absolute() else RAIZ / r
        if p.is_file() and p.suffix.lower() in EXT_IMAGEM:
            destino.mkdir(parents=True, exist_ok=True)
            if not (destino / p.name).exists():
                shutil.copy2(p, destino / p.name)


def editar_prompt(ep: Episodio, codigo: str, prompt: str) -> dict:
    prompt = " ".join(str(prompt or "").split())
    if not 3 <= len(prompt) <= 1500:
        raise ErroFluxo("o prompt precisa ter de 3 a 1.500 caracteres")
    e = estado(ep)
    cena = next((c for c in e["cenas"] if c["codigo"] == codigo), None)
    if not cena:
        raise ErroFluxo("cena não encontrada")
    cena["prompt"], cena["editado"] = prompt, True
    perfil = ep.perfil()
    for lote in e["lotes"]:
        if codigo in lote["itens"]:
            _gravar_arquivos_lote(ep, e, lote, _formato(perfil), len(_estilo(perfil)[1]))
    _gravar(ep, e)
    return cena


def marcar_lote(ep: Episodio, codigo: str, status: str | None = None, conta: str | None = "") -> dict:
    e = estado(ep)
    lote = next((l for l in e["lotes"] if l["codigo"] == codigo), None)
    if not lote:
        raise ErroFluxo("pacote não encontrado")
    if conta != "":
        if conta and conta not in {c["id"] for c in contas()["contas"]}:
            raise ErroFluxo("conta do Flow não cadastrada")
        lote["conta"] = conta or None
    if status:
        if status not in ("preparado", "enviado"):
            raise ErroFluxo("status inválido")
        if lote["status"] in ("preparado", "enviado"):
            lote["status"] = status
            lote["enviado"] = _agora().isoformat(timespec="seconds") if status == "enviado" else None
    _gravar(ep, e)
    return lote


def instrucao(ep: Episodio, codigo: str) -> str:
    arq = _pasta(ep) / codigo / "instrucao.txt"
    if not re.fullmatch(r"[A-Z0-9]{3,12}-L\d{2}", codigo or "") or not arq.is_file():
        raise ErroFluxo("pacote não encontrado")
    return arq.read_text(encoding="utf-8")


# ------------------------------------------------------------------ importação
def _sha1(p: Path) -> str:
    h = hashlib.sha1()
    with open(p, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def _expandir(arquivos: list[Path], temp: Path) -> list[tuple[Path, str, str]]:
    """[(caminho, nome para casar, nome do pacote de origem)]; ZIPs são abertos sem confiar nos caminhos internos."""
    out = []
    for arq in arquivos:
        ext = arq.suffix.lower()
        if ext == ".zip":
            try:
                with zipfile.ZipFile(arq) as z:
                    for i, info in enumerate(sorted(z.infolist(), key=lambda x: _ordem_natural(x.filename))):
                        nome = Path(info.filename).name
                        if info.is_dir() or Path(nome).suffix.lower() not in EXT_IMAGEM | EXT_VIDEO:
                            continue
                        if info.file_size > LIMITE_ARQUIVO_MB * 1024 * 1024:
                            log(f"[flow] ignorado (grande demais): {nome}")
                            continue
                        destino = temp / f"{len(out):04d}{Path(nome).suffix.lower()}"
                        with z.open(info) as src, open(destino, "wb") as dst:
                            shutil.copyfileobj(src, dst)
                        out.append((destino, nome, arq.stem))
            except zipfile.BadZipFile:
                log(f"[flow] ZIP inválido: {arq.name}")
        elif ext in EXT_IMAGEM | EXT_VIDEO and arq.is_file():
            if arq.stat().st_size <= LIMITE_ARQUIVO_MB * 1024 * 1024:
                out.append((arq, arq.name, ""))
    return out


def _vetor_arquivo(p: Path):
    from PIL import Image
    from .analise import _clip
    c = _clip()
    if p.suffix.lower() in EXT_VIDEO:  # quadro do meio do clipe, numa pasta temporária
        with tempfile.TemporaryDirectory(prefix="flow_quadro_") as tmp:
            quadro = Path(tmp) / "q.jpg"
            rodar([exigir("ffmpeg"), "-y", "-ss", "1", "-i", str(p), "-frames:v", "1", str(quadro)])
            img = Image.open(quadro).convert("RGB")
    else:
        img = Image.open(p).convert("RGB")
    with c["torch"].no_grad():
        x = c["pre"](img).unsqueeze(0).to(c["dev"])
        f = c["m"].encode_image(x).float()
        return (f / f.norm(dim=-1, keepdim=True)).cpu().numpy()[0]


def _casar_por_clip(arquivos: list[tuple[Path, str, str]], cenas: list[dict]) -> list[tuple[int, dict, float]]:
    """Pareamento guloso arquivo × cena pela semelhança CLIP com a busca (ou o prompt) da cena."""
    from .analise import texto_para_vetor
    vet_a = [_vetor_arquivo(a[0]) for a in arquivos]
    vet_c = [texto_para_vetor(c["busca"] or c["prompt"]) for c in cenas]
    pares = sorted(((float(va @ vc), i, j) for i, va in enumerate(vet_a) for j, vc in enumerate(vet_c)), reverse=True)
    livres_a, livres_c, out = set(range(len(arquivos))), set(range(len(cenas))), []
    for s, i, j in pares:
        if i in livres_a and j in livres_c:
            livres_a.discard(i)
            livres_c.discard(j)
            out.append((i, cenas[j], round(s, 3)))
    return out


def casar(e: dict, arquivos: list[tuple[Path, str, str]], lote: str | None = None,
          usar_clip: bool = True) -> tuple[list[tuple[int, dict, str, float]], list[int]]:
    """Decide a cena de cada arquivo: código no nome > ordem do pacote > CLIP. Devolve (pares, sobras)."""
    cenas = {c["codigo"].upper(): c for c in e["cenas"]}
    re_c, re_l = _re_cena(e["codigo"]), _re_lote(e["codigo"])
    pares, ocupadas, resto = [], set(), []
    for i, (_, nome, origem) in enumerate(arquivos):
        m = re_c.search(nome)
        cena = cenas.get(f"{e['codigo']}-C{int(m.group(1)):03d}".upper()) if m else None
        if cena and cena["codigo"] not in ocupadas:
            pares.append((i, cena, "codigo", 1.0))
            ocupadas.add(cena["codigo"])
        else:
            resto.append(i)

    def livre(c, tipo):
        return c["codigo"] not in ocupadas and not c.get("fid") and c["tipo"] == tipo

    def tipo_de(i):
        return "video" if arquivos[i][0].suffix.lower() in EXT_VIDEO else "imagem"

    # por pacote: nome do ZIP/arquivo com o código do lote, ou o lote informado
    grupos: dict[str, list[int]] = {}
    for i in resto:
        m = re_l.search(arquivos[i][2]) or re_l.search(arquivos[i][1])
        cod = f"{e['codigo']}-L{int(m.group(1)):02d}" if m else (lote or "")
        grupos.setdefault(cod, []).append(i)
    resto = []
    lotes = {l["codigo"]: l for l in e["lotes"]}
    for cod, idx in grupos.items():
        l = lotes.get(cod)
        alvo = [cenas[c.upper()] for c in (l or {}).get("itens", []) if c.upper() in cenas]
        alvo = [c for c in alvo if livre(c, l["tipo"])] if l else []
        if l and len(alvo) == len(idx) and all(tipo_de(i) == l["tipo"] for i in idx):
            for i, c in zip(sorted(idx, key=lambda i: _ordem_natural(arquivos[i][1])), alvo):
                pares.append((i, c, "ordem", 0.7))
                ocupadas.add(c["codigo"])
        else:
            resto += idx
    sobras = []
    for tipo in ("imagem", "video"):
        idx = [i for i in resto if tipo_de(i) == tipo]
        alvo = [c for c in e["cenas"] if livre(c, tipo)]
        if not idx:
            continue
        if not alvo:
            sobras += idx
            continue
        if usar_clip:
            try:
                casados = _casar_por_clip([arquivos[i] for i in idx], alvo)
            except Exception as erro:  # sem CLIP: segue a ordem das cenas que faltam
                log(f"[flow] sem CLIP ({erro}); encaixe pela ordem")
                casados = None
        else:
            casados = None
        if casados is None:
            casados = [(k, c, 0.3) for k, c in zip(range(len(idx)), alvo)]
            metodo = "sequencia"
        else:
            metodo = "clip"
        usados = set()
        for k, c, s in casados:
            pares.append((idx[k], c, metodo, s))
            ocupadas.add(c["codigo"])
            usados.add(k)
        sobras += [idx[k] for k in range(len(idx)) if k not in usados]
    return pares, sobras


def _importar_video(ep: Episodio, origem: Path, fid: str, paragrafo: int, pars: list[dict], extra: dict) -> dict:
    from .imagens_usuario import registrar
    perfil = ep.perfil()
    W, H = FORMATOS[perfil["formato"]]
    ep.garantir_pastas()
    destino = ep.fontes_dir / f"{fid}.mp4"
    filtro = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={int(perfil['fps'])},format=yuv420p"
    rodar([exigir("ffmpeg"), "-y", "-i", str(origem), "-t", "8", "-vf", filtro, "-an", "-c:v", "libx264",
           "-preset", "veryfast", "-crf", "18", str(destino)])
    return registrar(ep, fid, paragrafo, pars, {"provedor": "flow", "arquivo": f"fontes/{fid}.mp4", "video": True, **extra})


def importar(ep: Episodio, arquivos: list[Path], lote: str | None = None, usar_clip: bool = True,
             via_api: bool = False) -> dict:
    """Importa ZIPs/arquivos baixados do Flow para as cenas do episódio. Devolve o que entrou, repetiu ou sobrou."""
    from . import imagens_usuario
    e = estado(ep)
    if not e["cenas"]:
        raise ErroFluxo("prepare os pacotes do Flow deste episódio antes de importar")
    pars = _paragrafos(ep)
    rel = {"importados": [], "repetidos": [], "sobras": [], "erros": []}
    with tempfile.TemporaryDirectory(prefix="flow_") as tmp:
        lista = _expandir([Path(a) for a in arquivos], Path(tmp))
        novos = []
        for a in lista:
            h = _sha1(a[0])
            if h in e["hashes"]:
                rel["repetidos"].append(a[1])
            elif h not in {x[3] for x in novos}:
                novos.append((*a, h))
            else:
                rel["repetidos"].append(a[1])
        pares, sobras = casar(e, [n[:3] for n in novos], lote, usar_clip)
        rel["sobras"] = [novos[i][1] for i in sobras]
        lotes_cena = {c: l for l in e["lotes"] for c in l["itens"]}
        for n, (i, cena, metodo, conf) in enumerate(sorted(pares, key=lambda p: p[1]["codigo"]), 1):
            caminho, nome, _, h = novos[i]
            progresso(n, len(pares), f"importando {cena['codigo']}")
            lote_c = lotes_cena.get(cena["codigo"]) or {}
            extra = {"provedor": "gemini" if via_api else "flow", "gerada_por_ia": True, "codigo_flow": cena["codigo"],
                     "licenca": "gerada por IA (Gemini API)" if via_api else "gerada por IA no Google Flow",
                     "nome_original": nome[:120],
                     "modelo": MODELOS.get(lote_c.get("modelo"), {}).get("nome"), "conta_flow": lote_c.get("conta"),
                     "automatico": metodo != "codigo"}
            try:
                if caminho.suffix.lower() in EXT_VIDEO:
                    item = _importar_video(ep, caminho, f"us_{h[:10]}", cena["paragrafo"], pars, extra)
                else:
                    item = imagens_usuario.importar(ep, caminho.read_bytes(), nome, cena["paragrafo"], extra)
            except ErroFluxo as erro:
                rel["erros"].append(f"{nome}: {erro}")
                continue
            cena.update({"fid": item["id"], "metodo": metodo, "confianca": conf, "arquivo": nome[:120],
                         "importado": _agora().isoformat(timespec="seconds")})
            e["hashes"][h] = cena["codigo"]
            rel["importados"].append({"arquivo": nome, "cena": cena["codigo"], "metodo": metodo, "confianca": conf})
    usos: dict[tuple, dict] = {}
    for lote_d in e["lotes"]:
        feitos = sum(1 for c in e["cenas"] if c["codigo"] in lote_d["itens"] and c.get("fid"))
        novos_lote = feitos - int(lote_d.get("importados") or 0)
        lote_d["importados"] = feitos
        if feitos and feitos >= len(lote_d["itens"]):
            lote_d["status"] = "importado"
        elif feitos:
            lote_d["status"] = "parcial"
        if novos_lote > 0 and not via_api:  # pela API o gasto vai para o controle da Gemini, não para a conta do Flow
            u = usos.setdefault((lote_d.get("conta"), lote_d["modelo"]), {"lote": lote_d["codigo"], "n": 0})
            u["n"] += novos_lote
    _gravar(ep, e)
    for (conta, modelo), u in usos.items():
        registrar_uso(conta, ep.nome, u["lote"], modelo, u["n"])
    log(f"[flow] {len(rel['importados'])} importado(s), {len(rel['repetidos'])} repetido(s), "
        f"{len(rel['sobras'])} sem cena, {len(rel['erros'])} erro(s)")
    return rel


def gerar_pela_api(ep: Episodio, lote: str) -> dict:
    """Caminho D: gera pela Gemini API as imagens que faltam no pacote e importa pelo código, respeitando os tetos."""
    from . import imagens_gemini
    e = estado(ep)
    l = next((x for x in e["lotes"] if x["codigo"] == lote), None)
    if not l:
        raise ErroFluxo("pacote não encontrado")
    if l["tipo"] != "imagem":
        raise ErroFluxo("pela API, só pacotes de imagens (vídeo pela API custa por segundo e não está ligado)")
    cenas = {c["codigo"]: c for c in e["cenas"]}
    faltam = [cenas[c] for c in l["itens"] if c in cenas and not cenas[c].get("fid")]
    if not faltam:
        return {"importados": [], "repetidos": [], "sobras": [], "erros": [], "geradas": 0}
    perfil = ep.perfil()
    refs = _estilo(perfil)[1]
    o = imagens_gemini.orcamento(len(faltam), ep.nome)
    log(f"[gemini] {len(faltam)} imagem(ns) do {lote} por ~US$ {o['custo']:.2f} ({o['nome']} {o['tamanho']})")
    feitos, parou = [], None
    with tempfile.TemporaryDirectory(prefix="flow_api_") as tmp:
        for n, c in enumerate(faltam, 1):
            progresso(n - 1, len(faltam), f"gerando {c['codigo']} pela Gemini API")
            try:
                feitos.append(imagens_gemini.gerar_imagem(c["prompt"], Path(tmp) / f"{c['codigo']}.jpg", _formato(perfil),
                                                          refs, ep.nome, "flow"))
            except imagens_gemini.SemOrcamento as erro:
                parou = str(erro)
                break
            except ErroFluxo as erro:
                log(f"[gemini] {c['codigo']}: {erro}")
        vazio = {"importados": [], "repetidos": [], "sobras": [], "erros": []}
        rel = importar(ep, feitos, lote, usar_clip=False, via_api=True) if feitos else vazio
    rel["geradas"] = len(feitos)
    if parou:
        rel["erros"].append(parou)
        log(f"[gemini] parei: {parou}")
    return rel


def mover(ep: Episodio, de: str, para: str) -> dict:
    """Grade de conferência: troca o arquivo da cena `de` para a cena `para` (se `para` tinha um, eles trocam)."""
    from .imagens_usuario import registrar
    e = estado(ep)
    cenas = {c["codigo"]: c for c in e["cenas"]}
    a, b = cenas.get(de), cenas.get(para)
    if not a or not b or not a.get("fid") or de == para:
        raise ErroFluxo("escolha uma cena com arquivo e outra cena de destino")
    if a["tipo"] != b["tipo"]:
        raise ErroFluxo("só dá para trocar imagem com imagem e vídeo com vídeo")
    pars = _paragrafos(ep)
    meta = ler_json(ep.trabalho / "midia.json", {"itens": {}})
    campos = ("fid", "metodo", "confianca", "arquivo", "importado")
    va, vb = {k: a.get(k) for k in campos}, {k: b.get(k) for k in campos}
    for cena, valores, destino in ((b, va, b), (a, vb, a)):
        for k in campos:
            cena.pop(k, None)
        if valores["fid"]:
            cena.update({k: v for k, v in valores.items() if v is not None})
            cena["metodo"], cena["confianca"] = "manual", 1.0
            item = meta["itens"].get(valores["fid"]) or {}
            registrar(ep, valores["fid"], destino["paragrafo"], pars, {**item, "codigo_flow": destino["codigo"],
                                                                      "automatico": False})
    for h, cod in list(e["hashes"].items()):
        e["hashes"][h] = para if cod == de else de if cod == para else cod
    _gravar(ep, e)
    return {"de": a, "para": b}


# ------------------------------------------------------------------ resumo
def resumo(ep: Episodio) -> dict:
    e = estado(ep)
    meta = ler_json(ep.trabalho / "midia.json", {"itens": {}})
    cenas = []
    for c in e["cenas"]:
        item = meta["itens"].get(c.get("fid") or "") or {}
        cenas.append({**c, "miniatura": item.get("imagem") or (item.get("arquivo") if item.get("video") else None)})
    contas_d = {c["id"]: c for c in contas()["contas"]}
    lotes = []
    api = None
    try:
        from . import imagens_gemini
        api = imagens_gemini.disponivel()
    except ErroFluxo:
        api = False
    for l in e["lotes"]:
        faltam = len(l["itens"]) - int(l.get("importados") or 0)
        orc = None
        if api and l["tipo"] == "imagem" and faltam > 0:
            try:
                orc = imagens_gemini.orcamento(faltam, ep.nome)
            except ErroFluxo:
                orc = None
        lotes.append({**l, "api": orc, "total": len(l["itens"]), "modelo_nome": MODELOS[l["modelo"]]["nome"],
                      "conta_nome": (contas_d.get(l.get("conta")) or {}).get("nome"),
                      "estimativa": estimativa(l.get("conta"), l["modelo"], len(l["itens"]) - int(l.get("importados") or 0))})
    feitas = sum(1 for c in e["cenas"] if c.get("fid"))
    baixa = sum(1 for c in e["cenas"] if c.get("fid") and c.get("metodo") in ("clip", "sequencia") and (c.get("confianca") or 0) < .25)
    return {"codigo": e["codigo"], "cenas": cenas, "lotes": lotes, "total": len(e["cenas"]), "importadas": feitas,
            "conferir": baixa, "pasta_vigiada": str(pasta_vigiada()), "flow_url": flow_url(),
            "pasta_pacotes": str(_pasta(ep)), "tem_roteiro": bool(_paragrafos(ep)), "api_disponivel": bool(api)}


# ------------------------------------------------------------------ contas e cotas
def _agora() -> datetime:
    return datetime.now(timezone.utc)


def contas() -> dict:
    d = ler_json(ARQ_CONTAS, {})
    return {"contas": list(d.get("contas") or []), "uso": list(d.get("uso") or [])}


def _gravar_contas(d: dict) -> None:
    ARQ_CONTAS.parent.mkdir(parents=True, exist_ok=True)
    gravar_json(ARQ_CONTAS, d)


def salvar_conta(dados: dict) -> dict:
    """Cadastro local: apelido, plano, perfil do Chrome e canais. Nada de e-mail, senha ou cookie."""
    nome = " ".join(str(dados.get("nome") or "").split())[:60]
    ident = str(dados.get("id") or "").strip().lower() or re.sub(r"[^a-z0-9]+", "-", nome.lower()).strip("-")[:40]
    if not nome or not ID_CONTA.fullmatch(ident or ""):
        raise ErroFluxo("dê um apelido à conta (ex.: Ultra 1)")
    if "@" in nome:
        raise ErroFluxo("use um apelido, não o e-mail da conta")
    plano = dados.get("plano") or "ultra"
    if plano not in PLANOS:
        raise ErroFluxo("plano inválido")
    perfil = str(dados.get("perfil_chrome") or "").strip()
    if perfil and not PERFIL_CHROME.fullmatch(perfil):
        raise ErroFluxo('perfil do Chrome: "Default" ou "Profile 1", "Profile 2"… (veja em chrome://version)')
    canais = [c for c in (dados.get("canais") or []) if isinstance(c, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,80}", c)]
    d = contas()
    conta = {"id": ident, "nome": nome, "plano": plano, "perfil_chrome": perfil or None, "canais": canais[:50]}
    d["contas"] = [c for c in d["contas"] if c["id"] != ident] + [conta]
    _gravar_contas(d)
    return conta


def remover_conta(ident: str) -> dict:
    d = contas()
    if not any(c["id"] == ident for c in d["contas"]):
        raise ErroFluxo("conta não encontrada")
    d["contas"] = [c for c in d["contas"] if c["id"] != ident]
    _gravar_contas(d)
    return {"removida": ident}


def registrar_uso(conta: str | None, episodio: str, lote: str, modelo: str, n: int, quando: datetime | None = None) -> None:
    info = MODELOS.get(modelo) or {}
    d = contas()
    d["uso"].append({"quando": (quando or _agora()).isoformat(timespec="seconds"), "conta": conta, "episodio": episodio,
                     "lote": lote, "modelo": modelo, "tipo": info.get("tipo"), "quantidade": int(n),
                     "creditos": int(n) * int(info.get("creditos") or 0)})
    corte = (_agora() - timedelta(days=120)).isoformat()
    d["uso"] = [u for u in d["uso"] if u["quando"] >= corte][-5000:]
    _gravar_contas(d)


def _uso_conta(conta: str | None, uso: list[dict], agora: datetime) -> dict:
    dia = (agora - timedelta(hours=24)).isoformat()
    mes = agora.strftime("%Y-%m")
    meus = [u for u in uso if u.get("conta") == conta]
    imagens = {m: sum(u["quantidade"] for u in meus if u["modelo"] == m and u["quando"] >= dia)
               for m, i in MODELOS.items() if i["tipo"] == "imagem"}
    creditos = sum(u.get("creditos") or 0 for u in meus if u["quando"][:7] == mes)
    videos = sum(u["quantidade"] for u in meus if u.get("tipo") == "video" and u["quando"][:7] == mes)
    return {"imagens_24h": imagens, "creditos_mes": creditos, "videos_mes": videos}


def estimativa(conta: str | None, modelo: str, n: int, agora: datetime | None = None) -> dict:
    """Quanto o pacote gasta e se cabe no que sobra hoje (imagens) ou no mês (créditos de vídeo)."""
    agora = agora or _agora()
    info = MODELOS[modelo]
    d = contas()
    plano = PLANOS.get(next((c["plano"] for c in d["contas"] if c["id"] == conta), "ultra"))
    u = _uso_conta(conta, d["uso"], agora)
    if info["tipo"] == "imagem":
        usado, limite = u["imagens_24h"].get(modelo, 0), info["limite_dia"]
        return {"unidade": "imagens nas últimas 24 h", "gasta": n, "usado": usado, "limite": limite,
                "cabe": usado + n <= limite}
    gasta = n * info["creditos"]
    return {"unidade": "créditos de vídeo no mês", "gasta": gasta, "usado": u["creditos_mes"],
            "limite": plano["creditos_mes"], "cabe": u["creditos_mes"] + gasta <= plano["creditos_mes"]}


def resumo_cotas(agora: datetime | None = None) -> dict:
    agora = agora or _agora()
    d = contas()
    linhas = []
    for c in d["contas"] + ([{"id": None, "nome": "Sem conta definida", "plano": "ultra"}]
                            if any(u.get("conta") is None for u in d["uso"]) else []):
        u = _uso_conta(c["id"], d["uso"], agora)
        plano = PLANOS.get(c.get("plano"), PLANOS["ultra"])
        linhas.append({**c, "plano_nome": plano["nome"], "creditos_limite": plano["creditos_mes"], **u,
                       "imagens_limite": {m: i["limite_dia"] for m, i in MODELOS.items() if i["tipo"] == "imagem"}})
    recentes = sorted(d["uso"], key=lambda u: u["quando"], reverse=True)[:30]
    return {"contas": linhas, "recentes": recentes, "planos": PLANOS, "modelos": MODELOS, "fonte": FONTE_LIMITES}


# ------------------------------------------------------------------ abrir o Flow e pasta vigiada
def _chrome() -> Path | None:
    for base in (os.environ.get("PROGRAMFILES"), os.environ.get("PROGRAMFILES(X86)"), os.environ.get("LOCALAPPDATA")):
        if base and (Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe").is_file():
            return Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe"
    return None


def abrir_flow(conta: str | None = None) -> dict:
    """Abre o Flow no perfil do Chrome da conta (só abre a página; o login é seu, no navegador)."""
    perfil = next((c.get("perfil_chrome") for c in contas()["contas"] if c["id"] == conta), None)
    url = flow_url()
    chrome = _chrome()
    if chrome and perfil:
        subprocess.Popen([str(chrome), f"--profile-directory={perfil}", url], close_fds=True)
        return {"aberto": url, "perfil": perfil}
    import webbrowser
    webbrowser.open(url)
    return {"aberto": url, "perfil": None}


def flow_url() -> str:
    from .config import chave
    url = (chave("FLOW_URL") or "").strip()
    return url if re.fullmatch(r"https://[\w.-]+\.google(?:\.com)?/[\w./-]*", url) else FLOW_URL_PADRAO


def pasta_vigiada() -> Path:
    from .config import chave
    p = (chave("FLOW_PASTA") or "").strip()
    return Path(p).expanduser() if p else Path.home() / "Downloads" / "StudioOS-Flow"


def garantir_pasta_vigiada() -> Path:
    p = pasta_vigiada()
    try:
        p.mkdir(parents=True, exist_ok=True)
    except OSError as erro:
        log(f"[flow] não consegui criar a pasta vigiada {p}: {erro}")
    return p


def indice_codigos() -> dict[str, str]:
    """Código do episódio -> nome do episódio, para os episódios que já têm pacotes."""
    out = {}
    for arq in EPISODIOS.glob("*/trabalho/flow/estado.json"):
        e = ler_json(arq, {})
        if e.get("codigo") and e.get("lotes"):
            out[e["codigo"]] = arq.parents[2].name
    return out


def dono(nome: str, codigos: dict[str, str]) -> str | None:
    alto = nome.upper()
    for cod, ep in codigos.items():
        if re.search(re.escape(cod) + r"[-_ ]?[CL]\d{2,4}", alto):
            return ep
    return None


def candidatos_pasta(pastas: list[Path] | None = None) -> list[Path]:
    """Arquivos de mídia/ZIP prontos na pasta vigiada (sem os já importados e downloads em andamento)."""
    out = []
    for pasta in pastas or [pasta_vigiada()]:
        if not pasta.is_dir():
            continue
        for p in pasta.iterdir():
            if p.is_file() and p.suffix.lower() in EXT_ACEITAS and not p.name.startswith("."):
                out.append(p)
    return sorted(out, key=lambda p: _ordem_natural(p.name))


def arquivar(arquivos: list[Path], episodio: str) -> None:
    """Depois de importar, tira os arquivos da pasta vigiada (vão para _importados/<episódio>/)."""
    destino = pasta_vigiada() / "_importados" / episodio
    for a in arquivos:
        if a.is_file():
            destino.mkdir(parents=True, exist_ok=True)
            alvo = destino / a.name
            n = 1
            while alvo.exists():
                alvo = destino / f"{a.stem} ({n}){a.suffix}"
                n += 1
            try:
                shutil.move(str(a), str(alvo))
            except OSError as erro:
                log(f"[flow] não consegui mover {a.name}: {erro}")
