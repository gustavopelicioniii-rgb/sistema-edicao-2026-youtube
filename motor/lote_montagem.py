"""Usa o catálogo local como fonte de takes do episódio."""
import re
from pathlib import Path

from .util import ErroFluxo, RAIZ, exigir, gravar_json, ler_json, progresso, rodar

def candidatos(ep, textos):
    from .banco import _duracoes_paragrafos
    bases = (ep.pasta, RAIZ / "bibliotecas" / ep.config["perfil"])
    grupos = {i: [] for i in range(1, len(textos) + 1)}
    sequenciais, livres, vistos = [], [], set()
    for base in bases:
        for item in ler_json(base / "trabalho/catalogo.json", {"itens": []})["itens"]:
            if item.get("referencia") or item["tipo"] not in ("video", "imagem", "documento") or item["hash"] in vistos:
                continue
            arquivo = (base / item["arquivo"]).resolve()
            if not arquivo.is_relative_to((base / "material").resolve()) or not arquivo.is_file():
                continue
            vistos.add(item["hash"])
            entrada = (item, arquivo)
            p = item.get("paragrafo_sugerido")
            if p in grupos:
                grupos[p].append(entrada)
            elif p is None and Path(item["nome"]).stem.isdecimal():
                sequenciais.append(entrada)
            elif p is None:
                livres.append(entrada)
    if sequenciais:
        pesos = _duracoes_paragrafos(ep, textos, ep.perfil()["estudio"]["palavras_por_minuto"])
        limites = [sum(pesos[:i]) for i in grupos]
        for i, entrada in enumerate(sorted(sequenciais, key=lambda x: int(Path(x[0]["nome"]).stem))):
            t = (i + .5) / len(sequenciais) * limites[-1]
            grupos[next(p for p in grupos if t <= limites[p-1])].append(entrada)
    if livres:
        from .analise import texto_para_vetor
        import numpy as np
        vetores = None
        for i, entrada in enumerate(livres):
            item, _ = entrada
            v = item.get("vetor")
            if v:
                try:
                    if vetores is None:
                        vetores = [texto_para_vetor(t[:150]) for t in textos]
                    p = int(np.argmax([np.dot(v, q) for q in vetores])) + 1
                except (RuntimeError, ValueError, ImportError, OSError):
                    p = i % len(grupos) + 1
            else:
                p = i % len(grupos) + 1
            grupos[p].append(entrada)
    return {k: sorted(v,key=lambda x: x[0].get("ordem") or 0) for k,v in grupos.items()}

def fontes(ep, perfil, grupos):
    achados = {}
    total = sum(map(len,grupos.values()))
    for p, entradas in grupos.items():
        achados[p] = []
        for item, arquivo in entradas:
            imagem = item["tipo"] != "video"
            fid = ("us_" if imagem else "") + item["id"]
            if imagem:
                clipe = ep.fontes_dir / f"{fid}.mp4"
                if not clipe.is_file():
                    temporario = clipe.with_suffix(".tmp.mp4")
                    segundos = max(8, float(perfil["ritmo"]["take_max_s"]) + 1)
                    rodar([exigir("ffmpeg"), "-nostdin", "-y", "-v", "error", "-loop", "1", "-i", arquivo,
                           "-t", str(segundos), "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", "libx264",
                           "-preset", "veryfast", "-pix_fmt", "yuv420p", temporario])
                    temporario.replace(clipe)
                arquivo = clipe
            achados[p].append({"id":fid,"provedor":"acervo","caminho":str(arquivo),"origem":"material próprio",
                               "licenca":"própria", "catalogo_id":item["id"], "descricao":item.get("descricao")})
            progresso(sum(map(len,achados.values())),total,"preparando material próprio")
    return achados

def preparar(ep, perfil, texto, grupos):
    from .banco import _gravar_bloco_acervo, aplicar_fontes, preparar_trilhas, fontes_manuais
    if fontes_manuais(texto):
        raise ErroFluxo("A montagem com material próprio usa os arquivos catalogados. Remova as diretivas @fontes manuais.")
    faltam = [str(i) for i, itens in grupos.items() if not itens]
    if faltam:
        raise ErroFluxo("Falta material próprio nos parágrafos " + ", ".join(faltam))
    material = fontes(ep, perfil, grupos)
    itens = {c["id"]:c for grupo in material.values() for c in grupo}
    _gravar_bloco_acervo(ep, {fid:i["caminho"] for fid,i in itens.items()})
    ids = {p:[i["id"] for i in grupo] for p,grupo in material.items()}
    ep.roteiro.write_text(aplicar_fontes(texto, ids), encoding="utf-8")
    resultado = {"itens":itens, "paragrafos":{str(p):{"fontes":fs} for p,fs in ids.items()},
                 "trilhas":preparar_trilhas(ep,perfil), "creditos":[]}
    gravar_json(ep.trabalho/"midia.json", resultado)
    return resultado
