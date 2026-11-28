"""Serviços do Studio OS usados pelo terminal e pelo painel."""
from __future__ import annotations

import json
import re
from datetime import datetime

from .episodio import Episodio
from .util import EPISODIOS, ErroFluxo, ler_json

EXTERNOS = frozenset({"integracoes", "analytics", "tendencias", "nichos", "publicar", "youtube", "garimpo", "retencao"})
LOCAIS = frozenset({"ideias", "agenda", "automacoes", "revisoes", "canais", "roteiro", "narracao", "midia", "thumb",
                    "custos", "eventos", "configuracoes", "config", "cost"})
NOME = re.compile(r"[A-Za-z0-9_-]{1,80}")
ETAPAS_FLUXO = ("ideias", "roteiros", "narracao", "midia", "edicao", "publicacao")


def _modulo(recurso: str):
    if recurso in EXTERNOS:
        from . import studio_integracoes
        return studio_integracoes
    if recurso in LOCAIS:
        from . import studio_os
        return studio_os
    raise ErroFluxo("Área do Studio OS não encontrada.")


def studio_get(recurso: str, params: dict | None = None):
    return _modulo(recurso).get(recurso, params or {})


def studio_post(recurso: str, dados: dict):
    if not isinstance(dados, dict):
        raise ErroFluxo("Informe os dados da operação.")
    if recurso != "publicar":
        return _modulo(recurso).post(recurso, dados)
    return _publicar(dados)


def _publicar(dados: dict) -> dict:
    modulo = _modulo("publicar")
    episodio = str(dados.get("episodio") or "")
    if not NOME.fullmatch(episodio):
        raise ErroFluxo("Episódio inválido.")
    if dados.get("acao", "enviar") == "enviar" and dados.get("confirmado") is True:
        if "agenda_id" in dados:
            agenda_id = dados["agenda_id"]
            if not isinstance(agenda_id, str) or not NOME.fullmatch(agenda_id):
                raise ErroFluxo("Selecione uma data válida do calendário.")
            itens = studio_get("agenda", {"episodio": episodio, "id": agenda_id})["items"]
            if not itens or not _mesma_data(itens[0]["data"], dados.get("agendar_em")):
                raise ErroFluxo("A data selecionada mudou ou não pertence ao episódio. Revise o calendário.")
        revisoes = studio_get("revisoes", {"episodio": episodio})["items"]
        if not any(r["etapa"] == "publicacao" and r["status"] == "aprovado" for r in revisoes):
            raise ErroFluxo("Aprove o pacote de publicação antes de enviar.")
    resultado = modulo.post("publicar", dados)
    recibo = resultado.get("recibo") or {}
    estado, video_id = recibo.get("estado"), recibo.get("video_id")
    agenda_id = recibo.get("agenda_id")
    if video_id and agenda_id and estado in ("enviado", "agendado", "publicado"):
        agendas = studio_get("agenda", {"episodio": episodio, "id": agenda_id})["items"]
        agendas = [item for item in agendas if item["id"] == agenda_id]
        if not agendas or not _mesma_data(agendas[0]["data"], recibo.get("agendamento_solicitado")):
            resultado["aviso_calendario"] = "A data vinculada mudou ou foi removida. Confira o recibo do YouTube."
            return resultado
        ordem = ["planejado", "enviado", "agendado", "publicado"]
        for item in agendas:
            passos = ["enviado"] if item["status"] == "planejado" else []
            if estado in ("agendado", "publicado"):
                passos.append(estado)
            for passo in passos:
                if ordem.index(passo) > ordem.index(item["status"]):
                    try:
                        item = studio_post("agenda", {"acao":"confirmar", "id":item["id"], "status":passo,
                                                      "youtube_video_id":video_id})["item"]
                    except ErroFluxo as e:
                        resultado["aviso_calendario"] = str(e)
                        break
    return resultado


def _mesma_data(a, b) -> bool:
    try:
        x, y = (datetime.fromisoformat(v) for v in (a, b))
    except (TypeError, ValueError):
        return False
    return x.tzinfo is not None and y.tzinfo is not None and x == y


def comando_transicao(dados: dict) -> list[str]:
    nome = str(dados.get("nome") or "")
    if not NOME.fullmatch(nome):
        raise ErroFluxo("Episódio inválido.")
    destino = dados.get("destino")
    ep = Episodio.abrir(str(EPISODIOS / nome))
    etapa = {
        "roteiros": ("roteiro", "roteiro"),
        "narracao": ("narracao", "narracao"),
        "midia": ("midia", "midia"),
        "edicao": ("analisar", "verificar"),
        "publicacao": ("publicacao", "shorts"),
    }.get(destino)
    if not etapa:
        raise ErroFluxo("Selecione uma etapa de produção.")
    etapas = (ler_json(ep.trabalho / "producao.json", {}) or {}).get("etapas", {})
    regras = {"narracao": ("roteiro", "roteiro aprovado"), "midia": ("narracao", "narração aprovada"),
              "edicao": ("midia", "seleção de mídia aprovada"), "publicacao": ("verificar", "render verificado")}
    if destino in regras:
        requisito, rotulo = regras[destino]
        if etapas.get(requisito, {}).get("status") != "ok":
            raise ErroFluxo(f"Conclua {rotulo} para avançar.")
        if requisito != "verificar":
            revisoes = studio_get("revisoes", {"episodio": nome}).get("items", [])
            if not any(r.get("etapa") == requisito and (r.get("estado") or r.get("status")) in ("aprovado", "aprovada") for r in revisoes):
                raise ErroFluxo(f"Conclua {rotulo} para avançar.")
    return ["produzir", nome, "--de", etapa[0], "--ate", etapa[1]]


def cli(acao: str, recurso: str, dados: str, executar: bool = False) -> None:
    try:
        entrada = json.loads(dados)
    except json.JSONDecodeError:
        raise ErroFluxo("Informe dados JSON válidos.") from None
    if not isinstance(entrada, dict):
        raise ErroFluxo("Os dados devem ser um objeto JSON.")
    if acao == "ler":
        resultado = studio_get(recurso, entrada)
    elif recurso == "mover":
        resultado = {"comando": comando_transicao(entrada)}
    else:
        resultado = studio_post(recurso, entrada)
    if executar and isinstance(resultado, dict) and resultado.get("comando"):
        import subprocess
        import sys
        from .util import RAIZ
        argumentos = resultado["comando"]
        if not isinstance(argumentos, list) or not argumentos or argumentos[0] not in ("produzir", "pesquisar", "trocar"):
            raise ErroFluxo("O comando retornado não é uma produção.")
        subprocess.run([sys.executable, str(RAIZ / "fv.py"), *argumentos], cwd=RAIZ, check=True)
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
