"""Bibliotecas locais para bancos sem API (ex.: Mixkit): acervo/ (vídeos), trilhas/ (músicas), efeitos/ (sons).

Baixe os itens no site do jeito normal (escolhendo um a um: os termos da Mixkit proíbem robôs, scripts de
download em massa e raspagem da biblioteca) e depois importe:

    fv acervo importar C:/Users/voce/Downloads --origem mixkit
    fv acervo importar C:/Users/voce/Downloads --origem mixkit --restrito   (itens com "Restricted License")

Vídeos vão para acervo/<origem>/, músicas para trilhas/<origem>/ e sons curtos para efeitos/<origem>/, cada
pasta com um _licenca.json (origem, licença, uso comercial). Itens restritos vão para acervo/<origem>-restrito/
com "uso_comercial": false e nunca entram num canal monetizado (estudio.monetizado = true, o padrão).
Da pasta de origem, só entram arquivos com o prefixo da origem (mixkit-*), para não varrer o Downloads inteiro.
"""
from __future__ import annotations

import shutil
from datetime import date
from pathlib import Path

from .util import RAIZ, ErroFluxo, duracao, gravar_json, ler_json, log, slug

EXT_VIDEO = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
EXT_AUDIO = {".wav", ".mp3", ".m4a", ".flac", ".ogg"}
PASTAS = {"video": RAIZ / "acervo", "musica": RAIZ / "trilhas", "efeito": RAIZ / "efeitos"}
LIMITE_EFEITO_S = 20.0

ORIGENS = {
    "mixkit": {
        "origem": "Mixkit", "site": "https://mixkit.co", "url_licenca": "https://mixkit.co/license/", "prefixo": "mixkit-",
        "licencas": {"video": "Mixkit Stock Video Free License", "video_restrito": "Mixkit Stock Video Restricted License",
                     "musica": "Mixkit Stock Music Free License", "efeito": "Mixkit Sound Effects Free License"},
        "observacao": ("Confira o selo de licença de cada item no site. A Restricted License não permite uso comercial; "
                       "a música não vale para CD, DVD, jogos, TV e rádio. Não redistribua os arquivos."),
    },
}


def _licenca(origem: str, tipo: str, restrito: bool, texto: str | None) -> dict:
    o = ORIGENS.get(origem.lower())
    if o:
        chave = f"{tipo}_restrito" if restrito and tipo == "video" else tipo
        return {"origem": o["origem"], "site": o["site"], "licenca": texto or o["licencas"].get(chave, ""),
                "url_licenca": o["url_licenca"], "uso_comercial": not restrito, "observacao": o["observacao"],
                "importado_em": date.today().isoformat()}
    return {"origem": None if origem == "proprio" else origem, "site": None,
            "licenca": texto or ("acervo próprio" if origem == "proprio" else "informe com --licenca"),
            "uso_comercial": not restrito, "importado_em": date.today().isoformat()}


def classificar(arq: Path) -> str | None:
    ext = arq.suffix.lower()
    if ext in EXT_VIDEO:
        return "video"
    if ext in EXT_AUDIO:
        try:
            return "efeito" if duracao(arq) < LIMITE_EFEITO_S else "musica"
        except ErroFluxo:
            return None
    return None


def importar(pasta: str, origem: str = "mixkit", restrito: bool = False, mover: bool = False,
             licenca: str | None = None, todos: bool = False) -> dict:
    orig = Path(pasta).expanduser()
    if not orig.is_dir():
        raise ErroFluxo(f"pasta não encontrada: {orig}")
    o = ORIGENS.get(origem.lower(), {})
    prefixo = "" if todos else o.get("prefixo", "")
    if not prefixo and not todos and origem.lower() not in ORIGENS:
        raise ErroFluxo("origem sem prefixo conhecido: aponte para uma pasta só com esses arquivos e use --todos")
    candidatos = sorted(a for a in orig.rglob("*") if a.is_file() and a.name.lower().startswith(prefixo)
                        and a.suffix.lower() in EXT_VIDEO | EXT_AUDIO)
    contagem = {"video": 0, "musica": 0, "efeito": 0, "ja_existia": 0, "ignorado": 0}
    sub = slug(origem).replace("_", "-") or "outros"
    for a in candidatos:
        tipo = classificar(a)
        if not tipo:
            contagem["ignorado"] += 1
            continue
        destino_dir = PASTAS[tipo] / (f"{sub}-restrito" if restrito and tipo == "video" else sub)
        destino_dir.mkdir(parents=True, exist_ok=True)
        arq_lic = destino_dir / "_licenca.json"
        if not arq_lic.exists():
            gravar_json(arq_lic, _licenca(origem, tipo, restrito, licenca))
        destino = destino_dir / a.name
        if destino.exists() and destino.stat().st_size == a.stat().st_size:
            contagem["ja_existia"] += 1
            continue
        (shutil.move if mover else shutil.copy2)(str(a), str(destino))
        contagem[tipo] += 1
    acao = "movidos" if mover else "copiados"
    log(f"[acervo] {len(candidatos)} arquivo(s) '{prefixo or '*'}' em {orig}: {contagem['video']} vídeo(s), "
        f"{contagem['musica']} música(s), {contagem['efeito']} efeito(s) {acao}; {contagem['ja_existia']} já existiam"
        + (f"; {contagem['ignorado']} ignorado(s)" if contagem["ignorado"] else ""))
    if contagem["video"]:
        log("[acervo] rode 'fv acervo indexar' para preparar a busca por CLIP (só os novos são processados)")
    return contagem


def listar() -> list[dict]:
    linhas = []
    for tipo, raiz in PASTAS.items():
        if not raiz.exists():
            continue
        for pasta in sorted({p.parent for p in raiz.rglob("*") if p.is_file() and p.name != "_licenca.json"}):
            arquivos = [p for p in pasta.iterdir() if p.is_file() and p.suffix.lower() in EXT_VIDEO | EXT_AUDIO]
            if not arquivos:
                continue
            lic = ler_json(pasta / "_licenca.json", {}) if (pasta / "_licenca.json").exists() else {}
            linhas.append({"tipo": tipo, "pasta": str(pasta.relative_to(RAIZ)), "arquivos": len(arquivos),
                           "mb": round(sum(p.stat().st_size for p in arquivos) / 1e6, 1),
                           "origem": lic.get("origem") or "própria", "licenca": lic.get("licenca") or "—",
                           "uso_comercial": lic.get("uso_comercial", True)})
    return linhas


def indexar(perfil_nome: str | None = None) -> int:
    from .banco import Acervo, Indisponivel
    from .episodio import PERFIL_BASE, carregar_perfil
    perfil = carregar_perfil(perfil_nome) if perfil_nome else {**PERFIL_BASE, "nome": "_base"}
    try:
        acervo = Acervo(perfil["estudio"]["midia"], perfil)
    except Indisponivel as e:
        raise ErroFluxo(str(e)) from e
    return len(acervo._indexar())
