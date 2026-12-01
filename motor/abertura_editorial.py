"""Prévia e versão aprovada do título, capa e abertura antes da exportação."""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import shutil
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from urllib.parse import quote

from .util import ErroFluxo, ler_json, log

DURACAO_S = 20
PASTA = "abertura_editorial"
CAMPOS_VISUAIS = {"id", "tipo", "inicio", "fim", "fonte", "entrada", "saida", "velocidade",
                  "enquadramento", "movimento", "flash", "efeito", "audio_db", "template", "midias", "props",
                  "habilidade"}


def _raiz(ep):
    return ep.trabalho / PASTA


def _gravar(destino, dados):
    destino.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=destino.parent, delete=False) as arquivo:
        temporario = Path(arquivo.name)
        try:
            json.dump(dados, arquivo, ensure_ascii=False, indent=2)
        except Exception:
            arquivo.close()
            temporario.unlink(missing_ok=True)
            raise
    try:
        os.replace(temporario, destino)
    finally:
        temporario.unlink(missing_ok=True)


def ativa(ep):
    return (_raiz(ep) / "ativa.json").is_file()


def ativar(ep):
    caminho = _raiz(ep) / "ativa.json"
    if not caminho.exists():
        _gravar(caminho, {"ativa": True})


def _assinatura(ep, timeline):
    # Status editoriais, justificativas e sugestões não alteram a mídia mostrada.
    fim = min(timeline["duracao"], DURACAO_S)
    video = [{k: v for k, v in cena.items() if k in CAMPOS_VISUAIS}
             for cena in timeline["video"] if cena["inicio"] < fim]
    dados = {k: v for k, v in timeline.items() if k in
             {"fps", "perfil", "legendas", "narracao", "audio_trilha", "audio_fontes", "efeitos"}}
    trilha = [faixa for faixa in timeline.get("trilha", []) if faixa["inicio"] < fim]
    dados["duracao"] = fim
    dados["video"] = video
    dados["trilha"] = trilha
    dados["perfil_efetivo"] = ep.perfil(timeline["perfil"])
    digest = hashlib.sha256(json.dumps(dados, sort_keys=True, ensure_ascii=False).encode())
    for caminho in (ep.roteiro, ep.pasta / "roteiro.json", ep.trabalho / "transcricao.json"):
        digest.update(hashlib.sha256(caminho.read_bytes()).digest() if caminho.is_file() else bytes(32))
    fontes = ler_json(ep.trabalho / "fontes.json", {})
    fontes_usadas = {cena.get("fonte") for cena in video}
    fontes_usadas.update(ref["fonte"] for cena in video for ref in (cena.get("midias") or {}).values())
    caminhos = {src["caminho"] for fid, src in fontes.items() if fid in fontes_usadas}
    narracao = (timeline.get("narracao") or {}).get("arquivo")
    if narracao:
        caminhos.add(str(ep.pasta / narracao))
    caminhos.update(str(ep.pasta / faixa["arquivo"]) for faixa in trilha)
    for caminho in sorted(caminhos):
        digest.update(caminho.encode())
        try:
            stat = Path(caminho).stat()
        except FileNotFoundError:
            digest.update(b"ausente")
        else:
            digest.update(f"{stat.st_size}/{stat.st_mtime_ns}".encode())
    return digest.hexdigest()


def _pasta_versao(ep, versao):
    if not isinstance(versao, str) or not re.fullmatch("[0-9a-f]{24}", versao):
        raise ErroFluxo("Versão de abertura inválida.")
    return _raiz(ep) / versao


def _url(ep, caminho):
    return "/arquivo/" + quote(ep.nome) + "/" + quote(caminho.relative_to(ep.pasta).as_posix(), safe="/")


def estado(ep):
    habilitada = ativa(ep)
    resposta = {"ativa": habilitada, "estado": "aguardando", "versao": None, "titulos": [], "capas": [],
                "video": None, "duracao_s": None, "escolha": None, "gancho": None,
                "preparacao_disponivel": ep.timeline.is_file()}
    if not habilitada:
        return resposta
    pasta = _raiz(ep)
    pacote = ler_json(pasta / "atual.json", {})
    if not pacote:
        return resposta
    versao = pacote["versao"]
    base = _pasta_versao(ep, versao)
    previa = base / "abertura.mp4"
    capas = [base / nome for nome in pacote["capas"]]
    if (not ep.timeline.is_file() or not previa.is_file() or not all(c.is_file() for c in capas)
            or pacote["assinatura"] != _assinatura(ep, ler_json(ep.timeline))):
        return {**resposta, "estado": "desatualizada"}
    aprovacao = ler_json(pasta / "aprovacao.json", {})
    escolha = aprovacao.get("escolha") if aprovacao.get("versao") == versao else None
    return {**resposta, "estado": "aprovada" if escolha else "pronta", "versao": versao,
            "titulos": pacote["titulos"], "capas": [{"id": c.name, "url": _url(ep, c)} for c in capas],
            "video": _url(ep, previa), "duracao_s": pacote["duracao_s"], "escolha": escolha,
            "gancho": pacote.get("gancho")}


def preparar(ep):
    if not ativa(ep):
        raise ErroFluxo("Ative a revisão de abertura nesta produção.")
    atual = estado(ep)
    if atual["estado"] in {"pronta", "aprovada"}:
        return atual
    if not ep.timeline.is_file():
        raise ErroFluxo("A montagem precisa chegar até a timeline para preparar a abertura.")
    from .render import render
    from .thumbnail import gerar

    timeline = ler_json(ep.timeline)
    assinatura = _assinatura(ep, timeline)
    fps = int(timeline["fps"])
    duracao = round(min(DURACAO_S, timeline["duracao"]) * fps) / fps
    roteiro = ler_json(ep.pasta / "roteiro.json", {})
    titulos = list(dict.fromkeys(t for t in roteiro.get("titulos", []) if isinstance(t, str) and t.strip()))
    if not titulos:
        titulos = [ep.config.get("titulo") or ep.nome]
    gancho = next((p.get("texto") for p in roteiro.get("paragrafos", []) if p.get("texto")), None)
    versao = secrets.token_hex(12)
    pasta = _pasta_versao(ep, versao)
    with TemporaryDirectory(prefix="preparacao-", dir=pasta.parent) as temporario:
        pacote = Path(temporario) / "pacote"
        intermediarios = Path(temporario) / "render"
        pacote.mkdir()
        intermediarios.mkdir()
        previa = pacote / "abertura.mp4"
        render(ep, ate=duracao, timeline=timeline, destino_previa=previa, intermediarios=intermediarios)
        capas = gerar(ep, pasta_saida=pacote, usar_ia=False, previa=(previa, duracao))
        if _assinatura(ep, ler_json(ep.timeline)) != assinatura:
            raise ErroFluxo("A timeline mudou durante a preparação. Gere novamente a abertura.")
        pacote.replace(pasta)
    _gravar(_raiz(ep) / "atual.json", {"versao": versao, "assinatura": assinatura, "titulos": titulos,
                                       "capas": [c.name for c in capas], "duracao_s": duracao, "gancho": gancho})
    log("[abertura] Aguardando aprovação de título, capa e abertura.")
    return estado(ep)


def aprovar(ep, dados, enfileirar=None):
    atual = estado(ep)
    if atual["estado"] not in {"pronta", "aprovada"} or dados.get("versao") != atual["versao"]:
        raise ErroFluxo("Abra a prévia atual antes de aprovar.")
    escolha = {"titulo": dados.get("titulo"), "capa": dados.get("capa")}
    if escolha["titulo"] not in atual["titulos"] or escolha["capa"] not in [c["id"] for c in atual["capas"]]:
        raise ErroFluxo("Escolha um título e uma capa da prévia.")
    arquivo = _raiz(ep) / "aprovacao.json"
    anterior = ler_json(arquivo, None) if arquivo.is_file() else None
    _gravar(arquivo, {"versao": atual["versao"], "escolha": escolha})
    try:
        trabalho = enfileirar() if enfileirar else None
    except Exception:
        if anterior is None:
            arquivo.unlink(missing_ok=True)
        else:
            _gravar(arquivo, anterior)
        raise
    return {**atual, "estado": "aprovada", "escolha": escolha, "trabalho": trabalho}


def exigir_aprovacao(ep):
    atual = estado(ep)
    if atual["ativa"] and atual["estado"] != "aprovada":
        raise ErroFluxo("Aprove o título, a capa e a abertura antes da exportação completa.")
    return atual


def instalar_capas(ep, aprovacao):
    base = _pasta_versao(ep, aprovacao["versao"])
    ep.saida.mkdir(parents=True, exist_ok=True)
    nomes = [c["id"] for c in aprovacao["capas"]]
    for nome in (*nomes, "thumbnails.jpg", "thumbnails.json"):
        shutil.copyfile(base / nome, ep.saida / nome)
    return [ep.saida / nome for nome in nomes]
