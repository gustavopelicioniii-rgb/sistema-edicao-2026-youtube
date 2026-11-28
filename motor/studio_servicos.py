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
    params = params or {}
    resultado = _modulo(recurso).get(recurso, params)
    revisao = resultado.get("revisao") if recurso == "publicar" else None
    if revisao and revisao["pronto"] and not revisao["registrado"]:
        revisao["aprovado"] = _pacote_aprovado(params["episodio"])
    return resultado


def studio_post(recurso: str, dados: dict):
    if not isinstance(dados, dict):
        raise ErroFluxo("Informe os dados da operação.")
    if recurso != "publicar":
        return _modulo(recurso).post(recurso, dados)
    return _publicar(dados)


def _pacote_aprovado(episodio: str) -> bool:
    return any(r["etapa"] == "publicacao" and r["status"] == "aprovado"
               for r in studio_get("revisoes", {"episodio": episodio})["items"])


def _publicar(dados: dict) -> dict:
    from .studio_integracoes import IntegracaoErro, normalizar_agendamento

    modulo = _modulo("publicar")
    episodio = str(dados.get("episodio") or "")
    if not NOME.fullmatch(episodio):
        raise ErroFluxo("Episódio inválido.")
    if dados.get("publicacao_id", episodio) != episodio:
        raise ErroFluxo("A publicação principal usa o ID do episódio.")
    if dados.get("acao", "enviar") == "enviar" and dados.get("confirmado") is True:
        # O painel e o CLI publicam exclusivamente o vídeo e a capa do pacote aprovado.
        if "video" in dados or "thumbnail" in dados:
            raise ErroFluxo("Selecione o vídeo e a capa na revisão do pacote de publicação.")
        if dados.get("agendar_em") is not None:
            try:
                dados = {**dados, "agendar_em": normalizar_agendamento(dados["agendar_em"])}
            except IntegracaoErro as exc:
                return exc.resultado
        if "agenda_id" in dados:
            agenda_id = dados["agenda_id"]
            if not isinstance(agenda_id, str) or not NOME.fullmatch(agenda_id):
                raise ErroFluxo("Selecione uma data válida do calendário.")
            itens = studio_get("agenda", {"episodio": episodio, "id": agenda_id})["items"]
            if not itens or not _mesma_data(itens[0]["data"], dados.get("agendar_em")):
                raise ErroFluxo("A data selecionada mudou ou não pertence ao episódio. Revise o calendário.")
        registro = modulo.get("publicar", {"episodio": episodio}).get("recibo")
        if not registro and not _pacote_aprovado(episodio):
            raise ErroFluxo("Aprove o pacote de publicação antes de enviar.")

    resultado = modulo.post("publicar", dados)
    recibo = resultado.get("recibo") or {}
    if (recibo.get("video_id") and recibo.get("agendamento_solicitado")
            and recibo.get("estado") in ("enviado", "agendado", "publicado")):
        try:
            with modulo._bloquear_publicacao("calendario:" + episodio):
                resultado["agenda_id"] = _sincronizar_agenda(episodio, recibo)
        except (ErroFluxo, IntegracaoErro, OSError):
            resultado["aviso_calendario"] = "O recibo foi salvo. Atualize o estado para sincronizar com o calendário."
    return resultado


def _sincronizar_agenda(episodio: str, recibo: dict) -> str:
    agenda_id = recibo.get("agenda_id")
    data = recibo["agendamento_solicitado"]
    video_id = recibo["video_id"]
    registro = f"agenda-publicacao:{episodio}:{video_id}"
    if not agenda_id:
        # Lookup por ID persistido, inclusive antes de o calendário expor o video_id.
        agenda_id = (_modulo("publicar")._ler(registro) or {}).get("agenda_id")
    filtros = {"episodio": episodio, **({"id": agenda_id} if agenda_id else {})}
    agendas = studio_get("agenda", filtros)["items"]
    descricao = f"Agendamento criado pela publicação no YouTube (ID {video_id})."
    # A descrição permite recuperar uma criação interrompida antes de gravar o vínculo.
    agenda = next((item for item in agendas if _mesma_data(item["data"], data)
                   and (item["id"] == agenda_id if agenda_id else item.get("descricao") == descricao)), None)
    if not agenda:
        if agenda_id:
            raise ErroFluxo("A data vinculada à publicação mudou ou foi removida.")
        agenda = studio_post("agenda", {"acao": "criar", "episodio": episodio, "data": data,
                                       "titulo": recibo.get("titulo") or episodio, "descricao": descricao})["item"]
    if not agenda_id:
        _modulo("publicar")._salvar(registro, {"agenda_id": agenda["id"]})
    ordem = ("planejado", "enviado", "agendado", "publicado")
    for passo in ("enviado", recibo["estado"]):
        if ordem.index(passo) > ordem.index(agenda["status"]):
            agenda = studio_post("agenda", {"acao": "confirmar", "id": agenda["id"], "status": passo,
                                           "youtube_video_id": recibo["video_id"]})["item"]
    return agenda["id"]


def publicar_cli(args) -> int:
    dados = {"episodio": args.episodio}
    if args.verificar:
        resultado = studio_post("publicar", {**dados, "acao": "verificar"})
    elif args.retomar and args.confirmar:
        resultado = studio_post("publicar", {**dados, "acao": "retomar", "confirmado": True})
    elif args.status:
        resultado = studio_get("publicar", dados)
    else:
        parametros = {**dados, "acao": "revisao"}
        if args.canal_id:
            parametros["canal_id"] = args.canal_id
        resultado = studio_get("publicar", parametros)
        if resultado.get("ok"):
            modulo = _modulo("publicar")
            try:
                agendar_em = modulo.normalizar_agendamento(args.agendar) if args.agendar is not None else None
                if agendar_em:
                    modulo._prazo(agendar_em)
                    if args.privacidade != "private":
                        raise ErroFluxo("O agendamento exige privacidade inicial private.")
            except modulo.IntegracaoErro as exc:
                resultado = exc.resultado
            else:
                revisao = resultado["revisao"]
                canal = (revisao["youtube"].get("canal") or {}).get("id")
                if args.canal_id and revisao["canal_esperado"] and args.canal_id != revisao["canal_esperado"]:
                    raise ErroFluxo("O canal indicado difere do ID vinculado ao perfil.")
                if not revisao["registrado"]:
                    revisao.update(privacidade=args.privacidade, agendar_em=agendar_em)
                if args.confirmar:
                    if revisao["registrado"]:
                        raise ErroFluxo("Já existe uma tentativa. Use --retomar --confirmar para continuar.")
                    if not revisao["pronto"]:
                        raise ErroFluxo("Gere o pacote e o vídeo final antes de publicar.")
                    if not canal:
                        raise ErroFluxo("Conecte o canal em Configurações > YouTube antes de publicar.")
                    resultado = studio_post("publicar", {**dados, "acao": "enviar", "confirmado": True,
                                                         "canal_id": canal, "privacidade": args.privacidade,
                                                         "agendar_em": agendar_em, "versao": revisao["versao"]})
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
    return 0 if resultado.get("ok", True) else 2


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
