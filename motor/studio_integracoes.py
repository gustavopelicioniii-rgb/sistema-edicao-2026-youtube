"""Adaptadores locais do Studio OS. Execute python -m motor.studio_integracoes --help.

OAuth Desktop App: STUDIO_YOUTUBE_CLIENT_ID e STUDIO_YOUTUBE_CLIENT_SECRET,
no ambiente do servidor ou no .env local. Estado privado no perfil do
operador, com opção de diretório STUDIO_INTEGRACOES_DIR.

Garimpo: configure GARIMPO_PANEL_URL com a origem HTTP de loopback do painel.
Sem painel, importe JSON com items (ou videos para tendências). O CLI aceita
--acao importar --json-file export.json sem configuração de rede.
"""
from __future__ import annotations

import argparse
import base64
import csv
import gzip
import hashlib
import io
import json
import math
import mimetypes
import os
import re
import secrets
import sqlite3
import sys
import threading
import time
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, quote, urlencode, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from motor.config import chave
from motor.publicacao import custo_tags
from motor.util import RAIZ, ErroFluxo, gravar_json


_OAUTH = "https://oauth2.googleapis.com/token"
_AUTORIZAR = "https://accounts.google.com/o/oauth2/v2/auth"
_DATA = "https://www.googleapis.com/youtube/v3"
_UPLOAD = "https://www.googleapis.com/upload/youtube/v3"
_ANALYTICS = "https://youtubeanalytics.googleapis.com/v2/reports"
_REPORTING = "https://youtubereporting.googleapis.com/v1"
_PREFIXO = "https://www.googleapis.com/auth/"
_LEITURA = _PREFIXO + "youtube.readonly"
_ANALITICO = _PREFIXO + "yt-analytics.readonly"
_MONETARIO = _PREFIXO + "yt-analytics-monetary.readonly"
_ENVIAR = _PREFIXO + "youtube.upload"
_AGENDAR = _PREFIXO + "youtube.force-ssl"
_CANAL = re.compile(r"UC[A-Za-z0-9_-]{22}")
_VIDEO = re.compile(r"[A-Za-z0-9_-]{11}")
_NOME = re.compile(r"[A-Za-z0-9_-]{1,80}")
_MAX_BYTES = 16 * 1024 * 1024
_CHUNK = 8 * 1024 * 1024
_TIMEOUT_OAUTH = 180
_UTC = timezone.utc
_FUSO_PUBLICACAO = "America/Sao_Paulo"
_GUARDA_OAUTH = threading.RLock()
_oauth_pendente: dict | None = None
_oauth_erro: dict | None = None


class IntegracaoErro(Exception):
    def __init__(self, codigo: str, mensagem: str, **extras):
        super().__init__(mensagem)
        self.resultado = {"ok": False, "erro": {"codigo": codigo, "mensagem": mensagem}, **extras}


def _agora() -> datetime:
    return datetime.now(_UTC)


def _iso(instante: datetime) -> str:
    return instante.astimezone(_UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _instante(valor) -> datetime:
    if not isinstance(valor, str):
        raise ValueError
    resultado = datetime.fromisoformat(valor.replace("Z", "+00:00"))
    if resultado.tzinfo is None:
        raise ValueError
    return resultado.astimezone(_UTC)


def _data(valor) -> date:
    if not isinstance(valor, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", valor):
        raise ValueError
    return date.fromisoformat(valor)


def _diretorio() -> Path:
    configurado = chave("STUDIO_INTEGRACOES_DIR")
    if configurado:
        return Path(configurado).expanduser().resolve()
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "state")
    projeto = hashlib.sha256(str(RAIZ).encode()).hexdigest()[:12]
    return base / "StudioOS" / projeto


@contextmanager
def _banco(escrita=False):
    pasta = _diretorio()
    arquivo = pasta / "integracoes.sqlite"
    if not escrita and not arquivo.is_file():
        yield None
        return
    if escrita:
        pasta.mkdir(mode=0o700, parents=True, exist_ok=True)
    conexao = sqlite3.connect(arquivo if escrita else arquivo.as_uri() + "?mode=ro", uri=not escrita)
    try:
        if escrita:
            if os.name != "nt":
                arquivo.chmod(0o600)
            conexao.execute("CREATE TABLE IF NOT EXISTS dados (chave TEXT PRIMARY KEY, valor TEXT NOT NULL)")
        with conexao:
            yield conexao
    finally:
        conexao.close()


def _ler(chave_local: str):
    with _banco() as banco:
        if banco is None:
            return None
        linha = banco.execute("SELECT valor FROM dados WHERE chave = ?", (chave_local,)).fetchone()
    return json.loads(linha[0]) if linha else None


def _salvar(chave_local: str, valor: dict) -> None:
    with _banco(escrita=True) as banco:
        banco.execute("INSERT OR REPLACE INTO dados VALUES (?, ?)", (chave_local, json.dumps(valor, allow_nan=False)))


def _conta(canal_id: str | None = None):
    if canal_id is None:
        canal_id = _obj(_ler("youtube")).get("canal_id")
    return _ler("youtube:" + canal_id) if canal_id else None


def _contas() -> list[dict]:
    with _banco() as banco:
        if banco is None:
            return []
        linhas = banco.execute("SELECT valor FROM dados WHERE chave LIKE 'youtube:%' ORDER BY chave").fetchall()
        return [json.loads(linha[0]) for linha in linhas]


def _salvar_conta(conta: dict, ativar=False) -> None:
    canal_id = conta["canal"]["id"]
    with _banco(escrita=True) as banco:
        banco.execute("INSERT OR REPLACE INTO dados VALUES (?, ?)", ("youtube:" + canal_id, json.dumps(conta)))
        if ativar:
            banco.execute("INSERT OR REPLACE INTO dados VALUES ('youtube', ?)", (json.dumps({"canal_id": canal_id}),))


def _desvincular_local(canal_id: str | None) -> None:
    conta = _conta(canal_id)
    if not conta:
        return
    canal = conta["canal"]["id"]
    prefixo_cache = "analytics:" + json.dumps([canal])[:-1] + ","
    with _banco(escrita=True) as banco:
        banco.execute("DELETE FROM dados WHERE chave = ? OR substr(chave, 1, ?) = ?",
                      ("youtube:" + canal, len(prefixo_cache), prefixo_cache))
        linha_ativa = banco.execute("SELECT valor FROM dados WHERE chave = 'youtube'").fetchone()
        if linha_ativa and json.loads(linha_ativa[0])["canal_id"] == canal:
            banco.execute("DELETE FROM dados WHERE chave = 'youtube'")
            proxima = banco.execute("SELECT valor FROM dados WHERE chave LIKE 'youtube:%' ORDER BY chave LIMIT 1").fetchone()
            if proxima:
                outra = json.loads(proxima[0])["canal"]["id"]
                banco.execute("INSERT INTO dados VALUES ('youtube', ?)", (json.dumps({"canal_id": outra}),))


class _SemRedirecionamento(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _url(base: str, params: dict | None = None) -> str:
    query = urlencode({k: v for k, v in (params or {}).items() if v is not None})
    return base + ("?" + query if query else "")


def _request(url: str, *, method="GET", token=None, data=None, headers=None, timeout=25):
    cabecalhos = dict(headers or {})
    if token:
        cabecalhos["Authorization"] = "Bearer " + token
    # Ignora proxies do ambiente no loopback. Redirecionamentos nunca recebem credenciais.
    handlers = [_SemRedirecionamento()]
    if urlsplit(url).scheme == "http":
        handlers.append(ProxyHandler({}))
    try:
        req = Request(url, data=data, headers=cabecalhos, method=method)
        try:
            resposta = build_opener(*handlers).open(req, timeout=timeout)
        except HTTPError as erro_http:
            resposta = erro_http
        with resposta:
            corpo = resposta.read(_MAX_BYTES + 1)
            if len(corpo) > _MAX_BYTES:
                raise IntegracaoErro("resposta_grande", "A resposta excedeu o limite local.")
            return resposta.code, {k.lower(): v for k, v in resposta.headers.items()}, corpo
    except (OSError, HTTPException, ValueError) as exc:
        raise IntegracaoErro("rede_indisponivel", "Não foi possível obter resposta do serviço.") from exc


def _json(corpo: bytes) -> dict:
    try:
        dados = json.loads(corpo)
        if isinstance(dados, dict):
            return dados
    except (ValueError, UnicodeError):
        pass
    raise IntegracaoErro("resposta_invalida", "O serviço não retornou um objeto JSON válido.")


def _obj(valor) -> dict:
    return valor if isinstance(valor, dict) else {}


def _lista(valor) -> list:
    return valor if isinstance(valor, list) else []


def _falha_google(status: int, corpo: bytes) -> None:
    try:
        erro = _json(corpo).get("error")
    except IntegracaoErro:
        erro = None
    razoes = {_obj(e).get("reason") for e in _lista(_obj(erro).get("errors")) if isinstance(_obj(e).get("reason"), str)}
    if status == 429 or razoes & {"quotaExceeded", "dailyLimitExceeded", "rateLimitExceeded", "userRateLimitExceeded"}:
        raise IntegracaoErro("cota_excedida", "O Google limitou esta operação. Consulte as cotas do projeto.")
    if "uploadLimitExceeded" in razoes:
        raise IntegracaoErro("limite_envio", "O canal atingiu o limite de envios do YouTube.")
    if status == 401 or erro in ("invalid_grant", "invalid_client"):
        raise IntegracaoErro("oauth_invalido", "A autorização do YouTube falhou. Verifique o cliente e reconecte o canal.")
    if razoes & {"accessNotConfigured", "SERVICE_DISABLED"} or any(
        _obj(item).get("reason") == "SERVICE_DISABLED" for item in _lista(_obj(erro).get("details"))
    ):
        raise IntegracaoErro("api_desativada", "Habilite a API correspondente no projeto Google Cloud.")
    if razoes & {"insufficientPermissions", "insufficientAuthenticationScopes"}:
        raise IntegracaoErro("escopo_insuficiente", "O Google recusou o escopo OAuth. Reconecte com a permissão necessária.")
    if "invalidPublishAt" in razoes:
        raise IntegracaoErro("agendamento_recusado", "O YouTube recusou o horário de publicação.")
    if "videoNotFound" in razoes:
        raise IntegracaoErro("video_nao_confirmado", "O YouTube não encontrou o vídeo para esta operação.")
    if status == 403:
        raise IntegracaoErro("acesso_negado", "O Google recusou a operação. Verifique o escopo e as permissões da conta.")
    if status >= 500:
        raise IntegracaoErro("google_indisponivel", "O Google não concluiu a operação.")
    raise IntegracaoErro("google_recusou", f"O Google recusou a operação (HTTP {status}).")


def _google(url, **kwargs) -> dict:
    status, _, corpo = _request(url, **kwargs)
    if not 200 <= status < 300:
        _falha_google(status, corpo)
    return _json(corpo)


def _cliente() -> dict:
    client_id = chave("STUDIO_YOUTUBE_CLIENT_ID")
    if not client_id or not re.fullmatch(r"[\w.-]+\.apps\.googleusercontent\.com", client_id):
        raise IntegracaoErro("oauth_nao_configurado", "Configure STUDIO_YOUTUBE_CLIENT_ID com um cliente OAuth Desktop App.")
    secret = chave("STUDIO_YOUTUBE_CLIENT_SECRET")
    if not secret:
        raise IntegracaoErro("oauth_nao_configurado", "Configure STUDIO_YOUTUBE_CLIENT_SECRET no servidor.")
    return {"client_id": client_id, "client_secret": secret}


def _trocar_token(cliente: dict, **params) -> dict:
    retorno = _google(_OAUTH, method="POST", data=urlencode({**cliente, **params}).encode(),
                      headers={"Content-Type": "application/x-www-form-urlencoded"})
    if not isinstance(retorno.get("access_token"), str) or not retorno["access_token"]:
        raise IntegracaoErro("token_indisponivel", "O Google não devolveu um token de acesso.")
    return retorno


def _sessao(*escopos: str, canal_id=None) -> tuple[str, dict]:
    conta = _conta(canal_id)
    if not conta:
        raise IntegracaoErro("conectar_canal", "Conecte o canal do YouTube.")
    cliente = _cliente()
    if conta.get("client_id") != cliente["client_id"]:
        raise IntegracaoErro("oauth_invalido", "O cliente OAuth mudou. Reconecte o canal.")
    if not set(escopos).issubset(conta["escopos"]):
        raise IntegracaoErro("escopo_insuficiente", "Reconecte o canal e autorize os recursos necessários.")
    retorno = _trocar_token(cliente, grant_type="refresh_token", refresh_token=conta["refresh_token"])
    concedidos = retorno.get("scope")
    if isinstance(concedidos, str):
        conta = {**conta, "escopos": concedidos.split()}
        if not set(escopos).issubset(conta["escopos"]):
            raise IntegracaoErro("escopo_insuficiente", "A autorização perdeu um escopo necessário. Reconecte o canal.")
    return retorno["access_token"], conta


def _canal_google(token: str) -> dict:
    itens = _lista(_google(_url(_DATA + "/channels", {"part": "id,snippet", "mine": "true"}), token=token).get("items"))
    if len(itens) != 1 or not _CANAL.fullmatch(str(_obj(itens[0]).get("id", ""))):
        raise IntegracaoErro("canal_indeterminado", "O Google não identificou exatamente um canal autorizado.")
    item = itens[0]
    snippet = _obj(item.get("snippet"))
    canal = {"id": item["id"], "titulo": _texto(snippet.get("title"))}
    for tamanho in ("medium", "default", "high"):
        avatar = _texto(_obj(_obj(snippet.get("thumbnails")).get(tamanho)).get("url"), 2048)
        if avatar and re.fullmatch(r"https://(?:[a-z0-9-]+\.)*(?:googleusercontent\.com|ggpht\.com|ytimg\.com)/[^\s]+", avatar):
            canal["avatar_url"] = avatar
            break
    return canal


def _status_youtube(canal_id=None) -> dict:
    conta = _conta(canal_id) or {}
    escopos = set(conta.get("escopos", ()))
    client_id = chave("STUDIO_YOUTUBE_CLIENT_ID")
    configurado = bool(client_id and chave("STUDIO_YOUTUBE_CLIENT_SECRET"))
    conectado = bool(conta and configurado and conta.get("client_id") == client_id)
    canais = [item["canal"] for item in _contas() if configurado and item.get("client_id") == client_id]
    with _GUARDA_OAUTH:
        pendente = _oauth_pendente is not None
        erro = _oauth_erro
    return {
        "ok": True, "configurado": configurado, "conectado": conectado,
        "estado": "autorizando" if pendente else ("conectado" if conectado else
                                                ("desconectado" if configurado else "nao_configurado")),
        "canal": conta.get("canal") if conectado else None, "canais": canais,
        "verificado_em": conta.get("verificado_em") if conectado else None,
        "ultimo_erro": erro,
        "recursos": {"analytics": conectado and _LEITURA in escopos and bool(escopos & {_ANALITICO, _MONETARIO}),
                     "receita": conectado and _MONETARIO in escopos,
                     "publicar": conectado and {_LEITURA, _ENVIAR}.issubset(escopos),
                     "agendar": conectado and {_LEITURA, _ENVIAR, _AGENDAR}.issubset(escopos)},
        "cota": {"estado": "indisponivel", "restante": None,
                 "envios_padrao_por_dia": 100,
                 "fonte": "https://console.cloud.google.com/apis/api/youtube.googleapis.com/quotas"},
    }


class _RetornoOAuth(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def setup(self):
        self.request.settimeout(4)
        super().setup()

    def do_GET(self):
        destino = urlsplit(self.path)
        params = parse_qs(destino.query)
        estado = params.get("state", [""])[0]
        pendente = self.server.pendente
        if destino.path != "/oauth" or not secrets.compare_digest(estado.encode(), pendente["estado"].encode()):
            self.send_error(400, "Retorno OAuth invalido.")
            return
        pendente["codigo"] = params.get("code", [None])[0]
        pendente["recebido"] = True
        corpo = b"Retorno recebido. Volte ao Studio OS para conferir a conexao."
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)


def _processar_oauth(servidor: HTTPServer, pendente: dict, cliente: dict) -> None:
    global _oauth_pendente, _oauth_erro
    erro = None
    try:
        limite = time.monotonic() + _TIMEOUT_OAUTH
        servidor.timeout = 1
        while not pendente.get("recebido") and not pendente["cancelado"].is_set() and time.monotonic() < limite:
            servidor.handle_request()
        if pendente["cancelado"].is_set():
            return
        if not pendente.get("codigo"):
            codigo = "oauth_recusado" if pendente.get("recebido") else "oauth_expirado"
            raise IntegracaoErro(codigo, "A autorização OAuth não foi concluída.")
        retorno = _trocar_token(cliente, code=pendente["codigo"], code_verifier=pendente["verificador"],
                               grant_type="authorization_code", redirect_uri=pendente["redirect_uri"])
        refresh = retorno.get("refresh_token")
        if not isinstance(refresh, str) or not refresh:
            raise IntegracaoErro("oauth_sem_refresh", "O Google não concedeu acesso offline. Reconecte o canal.")
        escopos = retorno.get("scope", " ".join(pendente["escopos"]))
        if not isinstance(escopos, str) or _LEITURA not in escopos.split():
            raise IntegracaoErro("escopo_insuficiente", "Autorize a leitura do canal para concluir a conexão.")
        canal = _canal_google(retorno["access_token"])
        with _GUARDA_OAUTH:
            if pendente is _oauth_pendente and not pendente["cancelado"].is_set():
                _salvar_conta({"canal": canal, "refresh_token": refresh, "escopos": escopos.split(),
                               "client_id": cliente["client_id"], "verificado_em": _iso(_agora())}, ativar=True)
    except IntegracaoErro as exc:
        erro = exc.resultado["erro"]
    except (OSError, sqlite3.Error, ValueError):
        erro = {"codigo": "falha_local", "mensagem": "Não foi possível concluir a conexão local."}
    finally:
        servidor.server_close()
        with _GUARDA_OAUTH:
            if pendente is _oauth_pendente:
                _oauth_pendente = None
                _oauth_erro = erro
        pendente["fim"].set()


def _conectar(dados: dict) -> dict:
    global _oauth_pendente, _oauth_erro
    cliente = _cliente()
    escopos = {_LEITURA}
    recursos = {"analytics": _ANALITICO, "monetario": _MONETARIO, "upload": _ENVIAR, "agendar": _AGENDAR}
    for campo, escopo in recursos.items():
        if _bool(dados, campo, campo == "analytics"):
            escopos.add(escopo)
    if _MONETARIO in escopos:
        escopos.discard(_ANALITICO)
    if _AGENDAR in escopos:
        escopos.add(_ENVIAR)
    with _GUARDA_OAUTH:
        if _oauth_pendente:
            raise IntegracaoErro("oauth_pendente", "Já existe uma autorização OAuth em andamento.")
        servidor = HTTPServer(("127.0.0.1", 0), _RetornoOAuth)
        redirect = f"http://127.0.0.1:{servidor.server_port}/oauth"
        verificador = secrets.token_urlsafe(48)
        desafio = base64.urlsafe_b64encode(hashlib.sha256(verificador.encode()).digest()).rstrip(b"=").decode()
        pendente = {"estado": secrets.token_urlsafe(32), "verificador": verificador, "escopos": sorted(escopos),
                    "redirect_uri": redirect, "cancelado": threading.Event(), "fim": threading.Event()}
        servidor.pendente = pendente
        _oauth_pendente, _oauth_erro = pendente, None
        threading.Thread(target=_processar_oauth, args=(servidor, pendente, cliente), daemon=True).start()
    return {"ok": True, "estado": "autorizando", "expira_em_segundos": _TIMEOUT_OAUTH,
            "url_autorizacao": _url(_AUTORIZAR, {
                "client_id": cliente["client_id"], "redirect_uri": redirect, "response_type": "code",
                "scope": " ".join(sorted(escopos)), "state": pendente["estado"], "code_challenge": desafio,
                "code_challenge_method": "S256", "access_type": "offline", "prompt": "consent select_account",
            })}


def _youtube(dados: dict) -> dict:
    global _oauth_pendente, _oauth_erro
    acao = dados.get("acao", "status")
    if acao == "conectar":
        return _conectar(dados)
    canal_id = _canal_param(dados)
    if acao == "desconectar":
        with _GUARDA_OAUTH:
            _desvincular_local(canal_id)
            if _oauth_pendente:
                _oauth_pendente["cancelado"].set()
            _oauth_pendente, _oauth_erro = None, None
        return _status_youtube()
    if acao == "verificar":
        try:
            token, conta = _sessao(_LEITURA, canal_id=canal_id)
            canal = _validar_canal(token, conta, conta["canal"]["id"])
        except IntegracaoErro as exc:
            with _GUARDA_OAUTH:
                _oauth_erro = exc.resultado["erro"]
            raise
        with _GUARDA_OAUTH:
            atual = _conta(conta["canal"]["id"]) or {}
            if atual.get("refresh_token") == conta["refresh_token"]:
                _salvar_conta({**conta, "canal": canal, "verificado_em": _iso(_agora())})
                _oauth_erro = None
        return _status_youtube(canal_id)
    if acao == "status":
        return _status_youtube(canal_id)
    raise IntegracaoErro("acao_invalida", "Ação de YouTube inválida.")


def _bool(dados: dict, campo: str, padrao=False) -> bool:
    valor = dados.get(campo, padrao)
    if not isinstance(valor, bool):
        raise IntegracaoErro("parametros_invalidos", f"O campo {campo} deve ser booleano.")
    return valor


def _texto(valor, limite=500):
    return valor[:limite].strip() or None if isinstance(valor, str) else None


def _id(valor, formato: re.Pattern, campo: str) -> str:
    if not isinstance(valor, str) or not formato.fullmatch(valor):
        raise IntegracaoErro("parametros_invalidos", f"O campo {campo} é inválido.")
    return valor


def _inteiro(valor, minimo: int, maximo: int, campo: str) -> int:
    if isinstance(valor, int) and not isinstance(valor, bool):
        inteiro = valor
    elif isinstance(valor, str) and re.fullmatch(r"[0-9]{1,10}", valor):
        inteiro = int(valor)
    else:
        inteiro = -1
    if not minimo <= inteiro <= maximo:
        raise IntegracaoErro("parametros_invalidos", f"O campo {campo} deve estar entre {minimo} e {maximo}.")
    return inteiro


def _numero(valor):
    return valor if isinstance(valor, (int, float)) and not isinstance(valor, bool) and math.isfinite(valor) else None


def _validar_canal(token: str, conta: dict, esperado: str) -> dict:
    canal = _canal_google(token)
    if conta["canal"]["id"] != esperado or canal["id"] != esperado:
        raise IntegracaoErro("canal_divergente", "O canal autorizado difere do canal solicitado.")
    return canal


# Analytics e Reporting

_METRICAS = {
    "views": {"unidade": "visualizações", "fonte": "YouTube Analytics"},
    "average_view_percentage": {"unidade": "%", "fonte": "YouTube Analytics"},
    "estimated_revenue": {"unidade": "moeda", "fonte": "YouTube Analytics"},
    "rpm": {"unidade": "moeda por mil visualizações", "fonte": "YouTube Analytics"},
    "impression_ctr": {"unidade": "%", "fonte": "YouTube Reporting"},
    "impressions": {"unidade": "impressões", "fonte": "YouTube Reporting"},
}


def _canal_param(dados: dict):
    canal_id = dados.get("canal_id") or dados.get("channel_id")
    return _id(canal_id, _CANAL, "canal_id") if canal_id else None


def _filtro_analytics(dados: dict, canal) -> tuple[dict, str, tuple]:
    video = dados.get("video_id") or None
    if video is not None:
        video = _id(video, _VIDEO, "video_id")
    moeda = dados.get("moeda", "USD")
    if not isinstance(moeda, str) or not re.fullmatch(r"[A-Z]{3}", moeda):
        raise IntegracaoErro("parametros_invalidos", "Use um código de moeda ISO de três letras maiúsculas.")
    dias = _inteiro(dados.get("dias", 28), 1, 365, "dias")
    ontem = _agora().date() - timedelta(days=1)
    try:
        fim = _data(dados["fim"]) if dados.get("fim") else ontem
        inicio = _data(dados["inicio"]) if dados.get("inicio") else fim - timedelta(days=dias - 1)
        tamanho = (fim - inicio).days + 1
        anterior = inicio - timedelta(days=tamanho), inicio - timedelta(days=1)
        if not 1 <= tamanho <= 365 or fim > _agora().date():
            raise ValueError
    except (ValueError, OverflowError) as exc:
        raise IntegracaoErro("periodo_invalido", "Informe um período válido de até 365 dias com datas ISO.") from exc
    filtros = {"canal_id": canal, "video_id": video, "moeda": moeda}
    chave_cache = "analytics:" + json.dumps([canal, video, moeda, dados.get("inicio"), dados.get("fim"), tamanho])
    return filtros, chave_cache, ((inicio, fim), anterior)


def _periodo(inicio, fim) -> dict:
    return {"inicio": inicio.isoformat(), "fim": fim.isoformat(),
            "metricas": dict.fromkeys(_METRICAS), "serie": [], "cobertura": {}}


def _analytics_base(filtros: dict, janelas: tuple, estado: str) -> dict:
    return {"ok": True, "estado": estado, "filtros": filtros, "fonte": "YouTube Analytics / YouTube Reporting",
            "atualizado_em": None, "cache": False, "avisos": [], "metricas_info": _METRICAS,
            "atual": _periodo(*janelas[0]), "anterior": _periodo(*janelas[1]), "retencao": None}


def _consulta_analytics(token: str, filtros: dict, inicio: str, fim: str, metricas: str, dimensao=None) -> list[dict]:
    params = {"ids": "channel==" + filtros["canal_id"], "startDate": inicio, "endDate": fim,
              "metrics": metricas, "dimensions": dimensao, "sort": dimensao,
              "filters": "video==" + filtros["video_id"] if filtros["video_id"] else None,
              "currency": filtros["moeda"] if "estimatedRevenue" in metricas else None}
    dados = _google(_url(_ANALYTICS, params), token=token)
    nomes = [_obj(c).get("name") for c in _lista(dados.get("columnHeaders"))]
    return [dict(zip(nomes, linha)) for linha in _lista(dados.get("rows"))
            if isinstance(linha, list) and nomes and len(linha) == len(nomes)]


def _alcance_url(valor) -> str:
    try:
        url = urlsplit(valor) if isinstance(valor, str) else None
        if (url and url.scheme == "https" and url.netloc in {"youtubereporting.googleapis.com", "www.googleapis.com",
                                                             "youtubeanalytics.googleapis.com"}
                and url.path.startswith(("/v1/", "/download/")) and not url.fragment):
            return valor
    except ValueError:
        pass
    raise IntegracaoErro("relatorio_invalido", "O endereço de download do YouTube Reporting é inválido.")


def _paginado(url: str, campo: str, token: str, **params):
    proxima = None
    visitadas = set()
    while True:
        dados = _google(_url(url, {**params, "pageSize": 200, "pageToken": proxima}), token=token)
        yield from (item for item in _lista(dados.get(campo)) if isinstance(item, dict))
        proxima = dados.get("nextPageToken")
        if not proxima:
            return
        if not isinstance(proxima, str) or proxima in visitadas or len(visitadas) >= 20:
            raise IntegracaoErro("relatorio_invalido", "A paginação de relatórios não pôde ser concluída.")
        visitadas.add(proxima)


def _csv_alcance(relatorio: dict, token: str) -> csv.DictReader:
    url = _alcance_url(relatorio.get("downloadUrl"))
    for _ in range(3):
        status, cabecalhos, corpo = _request(url, token=token)
        if status not in (301, 302, 303, 307, 308):
            break
        url = _alcance_url(cabecalhos.get("location"))
    if status != 200:
        _falha_google(status, corpo)
    try:
        if cabecalhos.get("content-encoding") == "gzip" or corpo.startswith(b"\x1f\x8b"):
            with gzip.GzipFile(fileobj=io.BytesIO(corpo)) as comprimido:
                corpo = comprimido.read(_MAX_BYTES + 1)
        if len(corpo) > _MAX_BYTES:
            raise ValueError
        leitor = csv.DictReader(io.StringIO(corpo.decode("utf-8-sig"), newline=""))
        campos = {"date", "channel_id", "video_id", "video_thumbnail_impressions", "video_thumbnail_impressions_ctr"}
        if not campos.issubset(leitor.fieldnames or ()):
            raise ValueError
        return leitor
    except (OSError, EOFError, ValueError) as exc:
        raise IntegracaoErro("relatorio_invalido", "O arquivo de alcance do YouTube é inválido ou muito grande.") from exc


def _alcance(token: str, canal: str, video: str | None, inicio: date, fim: date) -> dict:
    jobs = list(_paginado(_REPORTING + "/jobs", "jobs", token))
    ids = [job["id"] for job in jobs if job.get("reportTypeId") == "channel_reach_basic_a1"
           and isinstance(job.get("id"), str) and re.fullmatch(r"[A-Za-z0-9._-]+", job["id"])]
    if not ids:
        raise IntegracaoErro("relatorio_nao_configurado", "Crie um job channel_reach_basic_a1 para o canal no YouTube Reporting.")
    relatorios = {}
    for job_id in ids:
        url = _REPORTING + "/jobs/" + quote(job_id, safe="") + "/reports"
        for report in _paginado(url, "reports", token,
                               startTimeAtOrAfter=f"{inicio}T00:00:00Z",
                               startTimeBefore=f"{fim + timedelta(days=1)}T00:00:00Z"):
            try:
                criado = _instante(report.get("createTime"))
                janela = (_instante(report.get("startTime")), _instante(report.get("endTime")))
            except ValueError:
                continue
            if janela not in relatorios or relatorios[janela][0] < criado:
                relatorios[janela] = (criado, report)
    por_dia = {}
    vistos = set()
    # Um relatório substituído pelo Google não deve contar impressões duas vezes.
    for _, report in sorted(relatorios.values(), key=lambda entrada: entrada[0], reverse=True):
        for linha in _csv_alcance(report, token):
            if linha["channel_id"] != canal or (video and linha["video_id"] != video):
                continue
            try:
                data_csv = linha["date"]
                if re.fullmatch(r"\d{8}", data_csv or ""):
                    data_csv = f"{data_csv[:4]}-{data_csv[4:6]}-{data_csv[6:]}"
                dia = _data(data_csv)
                impressoes = int(linha["video_thumbnail_impressions"])
                ctr_bruto = linha["video_thumbnail_impressions_ctr"]
                ctr = float(ctr_bruto) if ctr_bruto not in (None, "") else None
            except (TypeError, ValueError):
                continue
            chave_linha = (dia, linha["video_id"])
            if not inicio <= dia <= fim or chave_linha in vistos or impressoes < 0:
                continue
            vistos.add(chave_linha)
            soma = por_dia.setdefault(dia.isoformat(), [0, 0, 0.0])
            soma[0] += impressoes
            if ctr is not None and 0 <= ctr <= 1:
                soma[1] += impressoes
                soma[2] += impressoes * ctr
    return por_dia


def _rpm(receita, views):
    return receita * 1000 / views if receita is not None and views is not None and views > 0 else None


def _montar_periodo(token, filtros, periodo, monetario, alcance, avisos):
    inicio, fim = periodo["inicio"], periodo["fim"]
    atividade = _consulta_analytics(token, filtros, inicio, fim, "views,averageViewPercentage", "day")
    dia_a_dia = {}
    for linha in atividade:
        dia = linha.get("day")
        if isinstance(dia, str) and inicio <= dia <= fim:
            dia_a_dia.setdefault(dia, {}).update(views=_numero(linha.get("views")),
                                                average_view_percentage=_numero(linha.get("averageViewPercentage")))
    metricas = periodo["metricas"]
    if dia_a_dia:
        # A média do período é a agregação retornada pelo YouTube para a mesma
        # janela da série, inclusive quando a última data ainda está incompleta.
        ultimo = max(dia_a_dia)
        totais = _consulta_analytics(token, filtros, inicio, ultimo, "views,averageViewPercentage")
        if totais:
            metricas.update(views=_numero(totais[0].get("views")),
                            average_view_percentage=_numero(totais[0].get("averageViewPercentage")))
        periodo["cobertura"]["atividade_ate"] = ultimo
    if monetario:
        try:
            receitas = _consulta_analytics(token, filtros, inicio, fim, "views,estimatedRevenue", "day")
            pares = {}
            for linha in receitas:
                data_receita = linha.get("day")
                receita = _numero(linha.get("estimatedRevenue"))
                if receita is not None and isinstance(data_receita, str) and inicio <= data_receita <= fim:
                    views = _numero(linha.get("views"))
                    pares[data_receita] = receita, views
                    dia_a_dia.setdefault(data_receita, {}).update(estimated_revenue=receita, rpm=_rpm(receita, views))
            if pares:
                soma_receita = sum(x[0] for x in pares.values())
                metricas["estimated_revenue"] = soma_receita
                if all(x[1] is not None for x in pares.values()):
                    metricas["rpm"] = _rpm(soma_receita, sum(x[1] for x in pares.values()))
                periodo["cobertura"]["receita_dias"] = len(pares)
                periodo["cobertura"]["receita_ate"] = max(pares)
        except IntegracaoErro as exc:
            avisos.append({"origem": "receita", **exc.resultado["erro"]})
    totais = [0, 0, 0.0]
    dias_alcance = 0
    for dia, (impressoes, com_ctr, cliques) in alcance.items():
        if inicio <= dia <= fim:
            dias_alcance += 1
            dia_a_dia.setdefault(dia, {}).update(impressions=impressoes,
                                                impression_ctr=100 * cliques / com_ctr if com_ctr else None)
            totais[0] += impressoes
            totais[1] += com_ctr
            totais[2] += cliques
    if dias_alcance:
        metricas["impressions"] = totais[0]
        if totais[1]:
            metricas["impression_ctr"] = 100 * totais[2] / totais[1]
        periodo["cobertura"].update(alcance_dias=dias_alcance, impressoes_com_ctr=totais[1])
    periodo["serie"] = [{"data": dia, **dict.fromkeys(_METRICAS), **valores} for dia, valores in sorted(dia_a_dia.items())]


def _retencao(token, filtros, periodo):
    linhas = _consulta_analytics(token, filtros, periodo["inicio"], periodo["fim"], "audienceWatchRatio", "elapsedVideoTimeRatio")
    pontos = []
    for item in linhas:
        posicao, retencao = _numero(item.get("elapsedVideoTimeRatio")), _numero(item.get("audienceWatchRatio"))
        if posicao is not None and retencao is not None:
            pontos.append({"posicao_pct": 100 * posicao, "assistido_pct": 100 * retencao})
    return {"fonte": "YouTube Analytics", "inicio": periodo["inicio"], "fim": periodo["fim"],
            "regra": "Razão de visualizações por trecho calculada pelo YouTube para o vídeo e o período.",
            "pontos": pontos} if pontos else None


def _analytics(dados: dict, sincronizar=False) -> dict:
    canal = _canal_param(dados)
    youtube = _status_youtube(canal)
    filtros, chave_cache, janelas = _filtro_analytics(dados, canal or _obj(youtube["canal"]).get("id"))
    autorizado = youtube["conectado"]
    cache = _ler(chave_cache) if autorizado else None
    if not sincronizar:
        if cache:
            return {**cache, "cache": True}
        return _analytics_base(filtros, janelas, "sem_dados" if autorizado else "conectar_canal")
    if not autorizado:
        raise IntegracaoErro("conectar_canal", "Conecte o canal selecionado antes de sincronizar.")
    if not youtube["recursos"]["analytics"]:
        raise IntegracaoErro("escopo_insuficiente", "Autorize o YouTube Analytics antes de sincronizar.")
    try:
        token, conta = _sessao(_LEITURA, canal_id=filtros["canal_id"])
        escopos = set(conta["escopos"])
        if not escopos & {_ANALITICO, _MONETARIO}:
            raise IntegracaoErro("escopo_insuficiente", "Autorize o YouTube Analytics antes de sincronizar.")
        _validar_canal(token, conta, filtros["canal_id"])
        resultado = _analytics_base(filtros, janelas, "sem_dados")
        avisos = resultado["avisos"]
        if _MONETARIO not in escopos:
            avisos.append({"origem": "receita", "codigo": "escopo_insuficiente",
                           "mensagem": "A conexão não autorizou métricas de receita."})
        try:
            alcance = _alcance(token, filtros["canal_id"], filtros["video_id"], janelas[1][0], janelas[0][1])
        except IntegracaoErro as exc:
            avisos.append({"origem": "alcance", **exc.resultado["erro"]})
            alcance = {}
        for periodo in (resultado["atual"], resultado["anterior"]):
            _montar_periodo(token, filtros, periodo, _MONETARIO in escopos, alcance, avisos)
        if filtros["video_id"]:
            try:
                resultado["retencao"] = _retencao(token, filtros, resultado["atual"])
            except IntegracaoErro as exc:
                avisos.append({"origem": "retencao", **exc.resultado["erro"]})
        if resultado["atual"]["serie"] or resultado["anterior"]["serie"] or resultado["retencao"]:
            resultado["estado"] = "disponivel"
        resultado["atualizado_em"] = _iso(_agora())
        with _GUARDA_OAUTH:
            atual = _conta(filtros["canal_id"]) or {}
            if atual.get("refresh_token") != conta["refresh_token"]:
                raise IntegracaoErro("conexao_alterada", "A conexão mudou durante a sincronização.")
            _salvar(chave_cache, resultado)
        return resultado
    except IntegracaoErro as exc:
        if cache and exc.resultado["erro"]["codigo"] != "conexao_alterada":
            exc.resultado["dados"] = {**cache, "cache": True, "desatualizado": True}
        raise


# Garimpo usa apenas as rotas de leitura do painel local, as mesmas do MCP.

_GARIMPO_ROTA = {"tendencias": "/api/videos", "nichos": "/api/opportunities"}
_GARIMPO_IDIOMA = re.compile(r"[a-z]{2,3}(?:[-_][a-z0-9]{2,8})*", re.I)


def _garimpo_origem() -> str | None:
    valor = chave("GARIMPO_PANEL_URL")
    if not valor:
        return None
    try:
        url = urlsplit(valor)
        if (url.scheme == "http" and url.hostname in {"127.0.0.1", "localhost", "::1"}
                and not (url.username or url.password or url.query or url.fragment)
                and url.path in ("", "/") and (url.port is None or url.port > 0)):
            host = "[::1]" if url.hostname == "::1" else "127.0.0.1"
            return f"http://{host}:{url.port or 80}"
    except ValueError:
        pass
    raise IntegracaoErro("garimpo_configuracao", "GARIMPO_PANEL_URL deve ser a origem HTTP de um painel local.")


def _garimpo_filtro(dados: dict) -> dict:
    idioma = dados.get("idioma") or dados.get("language") or None
    if idioma is not None:
        idioma = _id(idioma, _GARIMPO_IDIOMA, "idioma").lower().replace("_", "-").split("-")[0]
    canal = dados.get("canal_id") or None
    if canal is not None:
        canal = _id(canal, _CANAL, "canal_id")
    nicho_id = dados.get("nicho_id")
    return {"dias": _inteiro(dados.get("dias"), 1, 365, "dias") if dados.get("dias") is not None else None,
            "limite": _inteiro(dados.get("limite", 30), 1, 500, "limite"),
            "idioma": idioma, "canal_id": canal, "nicho": _texto(dados.get("nicho"), 150),
            "nicho_id": _inteiro(nicho_id, 1, 2147483647, "nicho_id") if nicho_id is not None else None,
            "q": _texto(dados.get("q") or dados.get("query"), 150)}


def _data_externa(valor):
    try:
        return _iso(_instante(valor))
    except ValueError:
        return None


def _video_garimpo(item: dict, nicho_id=None) -> dict | None:
    item = {**_obj(item.get("video")), **item}
    video = item.get("videoId") or item.get("video_id") or item.get("id")
    if not isinstance(video, str) or not _VIDEO.fullmatch(video):
        return None
    canal = item.get("channelId") or item.get("canal_id")
    idioma = _texto(item.get("audioLanguage") or item.get("idioma"), 32)
    return {"id": video, "video_id": video, "titulo": _texto(item.get("title") or item.get("titulo")),
            "url": f"https://www.youtube.com/watch?v={video}",
            "canal_id": canal if isinstance(canal, str) and _CANAL.fullmatch(canal) else None,
            "canal": _texto(item.get("channelTitle") or item.get("channel") or item.get("canal")),
            "idioma": idioma.lower().replace("_", "-").split("-")[0] if idioma and _GARIMPO_IDIOMA.fullmatch(idioma) else None,
            "nicho": _texto(item.get("nicheName") or item.get("nicho")),
            "nicho_id": _numero(item.get("nicheId") or item.get("nicho_id")) or nicho_id,
            "views": _numero(item.get("views")), "outlier": _numero(item.get("outlier")),
            "publicado_em": _data_externa(item.get("publishedAt") or item.get("publicado_em")),
            "coletado_em": _data_externa(item.get("collectedAt") or item.get("coletado_em")),
            "amostra": _numero(item.get("baselineSample") or item.get("amostra")),
            "fonte": "Garimpo"}


def _nicho_garimpo(item: dict) -> dict | None:
    chave_nicho = _texto(item.get("key") or item.get("id"), 300)
    titulo = _texto(item.get("theme") or item.get("name") or item.get("titulo"))
    if not chave_nicho or not titulo:
        return None
    evid = _obj(item.get("evidence"))
    refs = _lista(item.get("references") or item.get("referencias"))
    referencias = [video for ref in refs[:25] if (video := _video_garimpo(_obj(ref)))]
    amostra = _obj(item.get("amostra"))
    canais = _numero(evid.get("channels", amostra.get("canais")))
    videos = _numero(evid.get("videos", amostra.get("videos")))
    return {"id": chave_nicho, "titulo": titulo, "idioma": _texto(item.get("language") or item.get("idioma"), 10),
            "sustentacao": _texto(item.get("strength") or item.get("sustentacao"), 40),
            "amostra": {"canais": canais, "videos": videos},
            "views_mediana": _numero(evid.get("medianViews", item.get("views_mediana"))),
            "outlier": _numero(evid.get("medianOutlier", item.get("outlier"))),
            "primeiro_video_em": _data_externa(evid.get("firstPublishedAt") or item.get("primeiro_video_em")),
            "publicado_em": _data_externa(evid.get("lastPublishedAt") or item.get("publicado_em")),
            "coletado_em": _data_externa(evid.get("lastCollectedAt") or item.get("coletado_em")),
            "url": referencias[0]["url"] if referencias else None,
            "referencias": referencias, "fonte": "Garimpo"}


def _garimpo_status() -> dict:
    caches = {nome: _ler("garimpo:" + nome) for nome in _GARIMPO_ROTA}
    try:
        configurado, erro = bool(_garimpo_origem()), None
    except IntegracaoErro as exc:
        configurado, erro = False, exc.resultado["erro"]
    return {"configurado": configurado, "fonte": "Garimpo",
            "estado": "cache" if any(caches.values()) else ("pronto_para_sincronizar" if configurado else "sem_dados"),
            "recursos": {nome: {"atualizado_em": dados["atualizado_em"], "desatualizado": dados["desatualizado"]}
                         if dados else None for nome, dados in caches.items()}, "ultimo_erro": erro}


def _garimpo_selecao(cache: dict, filtros: dict) -> dict:
    try:
        agora_cache = _instante(cache["atualizado_em"])
    except ValueError:
        agora_cache = _agora()
    corte = _agora() - timedelta(days=filtros["dias"]) if filtros["dias"] else None

    def corresponde(item):
        canal = filtros["canal_id"]
        if canal and item.get("canal_id") != canal and not any(
            ref["canal_id"] == canal for ref in item.get("referencias", ())
        ):
            return False
        nicho = filtros["nicho"]
        if nicho and not any(nicho.casefold() in (ref.get("nicho") or "").casefold()
                             for ref in (item, *item.get("referencias", ()))):
            return False
        if filtros["nicho_id"] is not None and not any(ref.get("nicho_id") == filtros["nicho_id"]
                                                       for ref in (item, *item.get("referencias", ()))):
            return False
        if filtros["idioma"] and item.get("idioma") != filtros["idioma"]:
            return False
        texto = " ".join(item.get(campo) or "" for campo in ("titulo", "canal", "nicho"))
        if filtros["q"] and filtros["q"].casefold() not in texto.casefold():
            return False
        publicado = item.get("publicado_em")
        return not corte or bool(publicado and _instante(publicado) >= corte)

    items = [item for item in cache["items"] if corresponde(item)]
    stale = cache["desatualizado"] or _agora() - agora_cache > timedelta(hours=24)
    return {**cache, "estado": "desatualizado" if stale else ("disponivel" if items else "sem_dados"),
            "desatualizado": stale, "items": items[:filtros["limite"]], "total_filtrado": len(items)}


def _garimpo(recurso: str, dados: dict, escrever=False) -> dict:
    filtros = _garimpo_filtro(dados)
    nome_cache = "garimpo:" + recurso
    cache = _ler(nome_cache)
    vazio = {"ok": True, "fonte": "Garimpo", "estado": "sem_dados", "items": [],
             "atualizado_em": None, "desatualizado": False, "total_filtrado": 0}
    acao = dados.get("acao", "sincronizar")
    if not escrever:
        return _garimpo_selecao(cache, filtros) if cache else vazio
    if acao not in ("importar", "sincronizar"):
        raise IntegracaoErro("acao_invalida", "Ação de Garimpo inválida.")
    consulta = None
    try:
        if acao == "importar":
            bruto = dados.get("dados", dados)
            if not isinstance(bruto, dict):
                raise IntegracaoErro("garimpo_formato", "Importe um objeto JSON com a lista items.")
        else:
            origem = _garimpo_origem()
            if not origem:
                raise IntegracaoErro("garimpo_nao_configurado", "Configure GARIMPO_PANEL_URL ou importe um resultado JSON.")
            dias = filtros["dias"] or 30
            if recurso == "tendencias":
                consulta = {"days": dias, "q": filtros["q"], "niche": filtros["nicho_id"],
                            "limit": 500, "sort": "outlier", "shorts": "include"}
            else:
                consulta = {"days": dias, "language": filtros["idioma"], "format": "all", "limit": 30}
            status, _, corpo = _request(_url(origem + _GARIMPO_ROTA[recurso], consulta), timeout=12)
            if status != 200:
                raise IntegracaoErro("garimpo_indisponivel", f"O painel do Garimpo recusou a consulta (HTTP {status}).")
            bruto = _json(corpo)
        itens = bruto.get("items", bruto.get("videos") if recurso == "tendencias" else None)
        if not isinstance(itens, list) or len(itens) > 500:
            raise IntegracaoErro("garimpo_formato", "Use uma lista items com até 500 registros.")
        normalizar = _nicho_garimpo if recurso == "nichos" else lambda item: _video_garimpo(item, filtros["nicho_id"])
        validos = [item for bruto_item in itens if (item := normalizar(_obj(bruto_item)))]
        if itens and not validos:
            raise IntegracaoErro("garimpo_formato", "O resultado não contém registros reconhecidos pelo adaptador.")
        carimbo = _data_externa(bruto.get("generatedAt") or bruto.get("atualizado_em"))
        cobertura = _obj(bruto.get("coverage"))
        snapshot = {**vazio, "items": validos, "atualizado_em": _iso(_agora()), "gerado_em": carimbo,
                    "modo": "importacao" if acao == "importar" else "painel_local",
                    "amostra": {"itens": len(validos), "total_fonte": _numero(bruto.get("total")),
                                "videos_elegiveis": _numero(cobertura.get("eligibleVideos")),
                                "canais_elegiveis": _numero(cobertura.get("eligibleChannels"))},
                    "consulta": consulta}
        _salvar(nome_cache, snapshot)
    except IntegracaoErro as exc:
        if acao == "sincronizar" and cache:
            cache = {**cache, "desatualizado": True, "ultimo_erro": exc.resultado["erro"]}
            _salvar(nome_cache, cache)
            exc.resultado["dados"] = _garimpo_selecao(cache, filtros)
        raise
    return _garimpo_selecao(snapshot, filtros)


# Publicação. Toda mutação ocorre após confirmação e verificação do canal.

def _arquivo_trava(chave_local: str) -> Path:
    return _diretorio() / (hashlib.sha256(chave_local.encode()).hexdigest() + ".lock")


def _travar_publicacao(trava) -> None:
    trava.seek(0)
    if os.name == "nt":
        import msvcrt
        msvcrt.locking(trava.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _publicacao_ativa(chave_local: str) -> bool:
    try:
        with _arquivo_trava(chave_local).open("r+b") as trava:
            try:
                _travar_publicacao(trava)
            except OSError:
                return True
    except FileNotFoundError:
        pass
    return False


@contextmanager
def _bloquear_publicacao(chave_local: str):
    arquivo = _arquivo_trava(chave_local)
    arquivo.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with arquivo.open("a+b") as trava:
        try:
            _travar_publicacao(trava)
        except OSError as exc:
            raise IntegracaoErro("publicacao_em_andamento", "Já existe uma operação para esta publicação.") from exc
        # Fechar o descritor solta a trava, inclusive ao encerrar o processo.
        yield


def _chave_publicacao(dados: dict) -> tuple[str, str, str]:
    episodio = _id(dados.get("episodio"), _NOME, "episodio")
    publicacao = _id(dados.get("publicacao_id") or episodio, _NOME, "publicacao_id")
    return f"publicar:{episodio}:{publicacao}", episodio, publicacao


def _arquivo_saida(base: Path, nome, extensoes: tuple) -> Path:
    if not isinstance(nome, str) or not nome or "\x00" in nome:
        raise IntegracaoErro("midia_invalida", "Informe o arquivo aprovado na pasta de saída do episódio.")
    caminho = Path(nome)
    if not caminho.is_absolute():
        caminho = (base.parent if caminho.parts[0] == "saida" else base) / caminho
    try:
        caminho = caminho.resolve()
        if caminho.is_relative_to(base) and caminho.suffix.lower() in extensoes and caminho.is_file():
            return caminho
    except (OSError, ValueError):
        pass
    raise IntegracaoErro("midia_invalida", "O arquivo aprovado deve existir na pasta saida do episódio e usar um formato aceito.")


def _marca(arquivo: Path):
    dados = arquivo.stat()
    return [dados.st_size, dados.st_mtime_ns, dados.st_ctime_ns]


def _pasta_publicacao(episodio: str) -> Path:
    raiz = (RAIZ / "episodios").resolve()
    base = raiz / episodio / "saida"
    if base.resolve() != base:
        raise IntegracaoErro("midia_invalida", "A pasta de saída do episódio precisa estar dentro do estúdio.")
    return base


def _json_local(arquivo: Path) -> dict:
    if not arquivo.is_file():
        return {}
    if arquivo.resolve() != arquivo or arquivo.stat().st_size > _MAX_BYTES:
        raise IntegracaoErro("pacote_invalido", "O pacote de publicação local é inválido.")
    return _json(arquivo.read_bytes())


def _perfil_publicacao(base: Path) -> tuple[str | None, str | None, bool | None]:
    cfg = _json_local(base.parent / "episodio.json")
    perfil = cfg.get("perfil")
    if not isinstance(perfil, str) or not _NOME.fullmatch(perfil):
        return None, None, None
    padrao = _json_local(RAIZ / "perfis" / "_base.json")
    arquivo = _json_local(RAIZ / "perfis" / (perfil + ".json"))
    publicar = {}
    for fonte in (padrao, arquivo, _obj(cfg.get("sobrescrever_perfil"))):
        publicar.update(_obj(_obj(fonte.get("estudio")).get("publicacao")))
    from motor import studio_os
    try:
        canal = next(iter(studio_os.get("canais", {"perfil": perfil})["items"]), {})
    except ErroFluxo as exc:
        raise IntegracaoErro("perfil_invalido", "Não foi possível conferir o perfil do episódio.") from exc
    esperado = canal.get("youtube_id") or arquivo.get("youtube_id") or publicar.get("youtube_id")
    if esperado:
        esperado = _id(esperado, _CANAL, "youtube_id")
    infantil = publicar.get("feito_para_criancas")
    return perfil, esperado, infantil if isinstance(infantil, bool) else None


def _declaracao_sintetica(base: Path) -> str | None:
    timeline = _json_local(base.parent / "timeline.json")
    itens = _lista(timeline.get("video"))
    midia = _json_local(base.parent / "trabalho" / "midia.json")
    fontes = {_obj(item).get("fonte") for item in itens if isinstance(_obj(item).get("fonte"), str)}
    usados = fontes or {fonte for para in _obj(midia.get("paragrafos")).values()
                        for fonte in _lista(_obj(para).get("fontes")) if isinstance(fonte, str)}
    if (any(fonte.startswith("ia_") for fonte in fontes)
            or any(_obj(item).get("gerada_por_ia") is True for item in itens)
            or any(_obj(item).get("gerada_por_ia") is True and (not usados or fid in usados)
                   for fid, item in _obj(midia.get("itens")).items())):
        return "A timeline ou os registros de mídia identificam imagens geradas por IA."
    mistura = _obj(timeline.get("mistura"))
    if (_numero(mistura.get("imagens_pct")) or 0) > 0 and mistura.get("origem_imagens") != "usuario":
        return "A montagem usa uma mistura de imagens que pode incluir material gerado por IA. Revise a declaração."
    return None


def normalizar_agendamento(valor: str) -> str:
    """Aceita ISO com fuso ou data/hora local de Brasília."""
    try:
        if isinstance(valor, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2})?", valor):
            try:
                fuso = ZoneInfo(_FUSO_PUBLICACAO)
            except ZoneInfoNotFoundError:
                fuso = timezone(timedelta(hours=-3), _FUSO_PUBLICACAO)
            return _iso(datetime.fromisoformat(valor).replace(tzinfo=fuso))
        return _iso(_instante(valor))
    except (ValueError, OverflowError) as exc:
        raise IntegracaoErro("agendamento_invalido", "Informe a data e a hora de Brasília ou um ISO 8601 com fuso.") from exc


def _privacidade(dados: dict, agenda: str | None) -> str:
    valor = dados.get("privacidade", "private")
    if valor == "privado":
        valor = "private"
    if valor not in ("private", "unlisted", "public") or (agenda and valor != "private"):
        raise IntegracaoErro("privacidade_invalida", "Escolha privado, não listado, público ou agendado.")
    if valor == "public" and not _bool(dados, "confirmado_publico"):
        raise IntegracaoErro("confirmacao_publica_necessaria", "Confirme separadamente a publicação pública.")
    return valor


def _validar_metadados(titulo, descricao, tags) -> None:
    if (not isinstance(titulo, str) or not titulo.strip() or len(titulo) > 100
            or re.search(r"[<>\x00-\x1f\x7f\ud800-\udfff]", titulo)):
        raise IntegracaoErro("titulo_invalido", "Use um título de até 100 caracteres, sem < ou >.")
    if (not isinstance(descricao, str) or re.search(r"[<>\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff]", descricao)
            or len(descricao.encode("utf-8")) > 5000):
        raise IntegracaoErro("descricao_invalida", "Use uma descrição de até 5000 bytes UTF-8, sem < ou >.")
    if (not isinstance(tags, list) or any(not isinstance(tag, str) or not tag.strip()
                                         or re.search(r"[<>\x00-\x1f\x7f\ud800-\udfff]", tag) for tag in tags)
            or custo_tags(tags) > 500):
        raise IntegracaoErro("tags_invalidas", "Use tags de texto com tamanho combinado de até 500 caracteres.")


def _pedido_publicacao(dados: dict, episodio: str) -> tuple[dict, Path, Path | None]:
    canal = _id(dados.get("canal_id"), _CANAL, "canal_id")
    base = _pasta_publicacao(episodio)
    pacote = _json_local(base / "publicacao.json")
    _, esperado, infantil = _perfil_publicacao(base)
    if esperado and canal != esperado:
        raise IntegracaoErro("canal_divergente", "O canal selecionado difere do ID do YouTube vinculado ao perfil.")
    video = _arquivo_saida(base, dados.get("video", pacote.get("video")), (".mp4", ".mov", ".webm", ".mkv"))
    nome_capa = dados.get("thumbnail", pacote.get("thumbnail"))
    capa = _arquivo_saida(base, nome_capa, (".jpg", ".jpeg", ".png")) if nome_capa else None
    marca_video, marca_capa = _marca(video), _marca(capa) if capa else None
    if not 0 < marca_video[0] <= 256 * 1024**3 or (marca_capa and not 0 < marca_capa[0] <= 50 * 1024**2):
        raise IntegracaoErro("midia_invalida", "O vídeo ou a thumbnail têm tamanho incompatível com o YouTube.")
    titulo = dados.get("titulo", pacote.get("titulo"))
    descricao = dados.get("descricao", pacote.get("descricao", ""))
    tags = dados.get("tags", pacote.get("tags", []))
    _validar_metadados(titulo, descricao, tags)
    categoria = str(dados.get("categoria_id", pacote.get("categoria_youtube", "22")))
    if not re.fullmatch(r"[1-9][0-9]{0,3}", categoria):
        raise IntegracaoErro("categoria_invalida", "Informe um ID de categoria válido.")
    agenda = normalizar_agendamento(dados["agendar_em"]) if dados.get("agendar_em") is not None else None
    privacidade = _privacidade(dados, agenda)
    status = {"privacyStatus": "private"}
    sintetico = bool(_declaracao_sintetica(base))
    if "feito_para_criancas" in dados or infantil is not None:
        status["selfDeclaredMadeForKids"] = _bool(dados, "feito_para_criancas", infantil)
    if "conteudo_sintetico" in dados or sintetico:
        status["containsSyntheticMedia"] = _bool(dados, "conteudo_sintetico", sintetico)
    pedido = {"canal_id": canal, "agendar_em": agenda, "video": video.relative_to(base).as_posix(),
              "thumbnail": capa.relative_to(base).as_posix() if capa else None, "marca_video": marca_video,
              "marca_capa": marca_capa, "status": status, "snippet": {"title": titulo.strip(),
              "description": descricao, "tags": tags, "categoryId": categoria}}
    if privacidade != "private":
        pedido["privacidade_final"] = privacidade
    if "agenda_id" in dados:
        pedido["agenda_id"] = _id(dados["agenda_id"], _NOME, "agenda_id")
    return pedido, video, capa


def _url_arquivo(episodio: str, base: Path, arquivo: Path) -> str:
    return f"/arquivo/{quote(episodio, safe='')}/saida/{quote(arquivo.relative_to(base).as_posix())}"


def _revisao_publicacao(dados: dict, episodio: str, registro: dict) -> dict:
    base = _pasta_publicacao(episodio)
    pacote = _json_local(base / "publicacao.json")
    perfil, esperado, infantil = _perfil_publicacao(base)
    pedido = _obj(registro.get("pedido"))
    selecionado = pedido.get("canal_id") or esperado or _canal_param(dados)
    youtube = _status_youtube(selecionado)
    sintetico = _declaracao_sintetica(base)
    arquivos = {}
    for campo, nome, extensoes in (
        ("video", pedido.get("video", pacote.get("video")), (".mp4", ".mov", ".webm", ".mkv")),
        ("thumbnail", pedido.get("thumbnail", pacote.get("thumbnail")), (".jpg", ".jpeg", ".png")),
        ("publicar_md", "PUBLICAR.md", (".md",)),
    ):
        try:
            if nome:
                arquivos[campo] = _url_arquivo(episodio, base, _arquivo_saida(base, nome, extensoes))
        except IntegracaoErro:
            pass
    snippet, status = _obj(pedido.get("snippet")), _obj(pedido.get("status"))
    titulo = snippet.get("title", pacote.get("titulo"))
    return {"perfil": perfil, "canal_esperado": esperado, "youtube": youtube, "arquivos": arquivos,
            "titulo": titulo, "titulos_alternativos": _lista(pacote.get("titulos_alternativos")),
            "descricao": snippet.get("description", pacote.get("descricao", "")),
            "tags": snippet.get("tags", _lista(pacote.get("tags"))),
            "avisos": _lista(pacote.get("avisos")), "feito_para_criancas": status.get("selfDeclaredMadeForKids", bool(infantil)),
            "conteudo_sintetico": status.get("containsSyntheticMedia", bool(sintetico)),
            "motivo_sintetico": sintetico, "privacidade": pedido.get("privacidade_final", "private"),
            "agendar_em": pedido.get("agendar_em"), "fuso": _FUSO_PUBLICACAO,
            "registrado": bool(pedido), "pronto": bool(titulo and arquivos.get("video")),
            "versao": None if pedido else _versao_pacote(base, pacote, esperado, infantil, sintetico)}


def _versao_pacote(base: Path, pacote: dict, canal, infantil, sintetico) -> str:
    marcas = []
    for campo, extensoes in (("video", (".mp4", ".mov", ".webm", ".mkv")), ("thumbnail", (".jpg", ".jpeg", ".png"))):
        try:
            marcas.append(_marca(_arquivo_saida(base, pacote.get(campo), extensoes)))
        except IntegracaoErro:
            marcas.append(None)
    pacote = {k: v for k, v in pacote.items() if k not in ("video_id", "youtube")}
    return hashlib.sha256(_corpo_json([pacote, marcas, canal, infantil, sintetico])).hexdigest()


def _url_sessao(valor) -> str:
    try:
        url = urlsplit(valor) if isinstance(valor, str) else None
        if (url and url.scheme == "https" and url.netloc in {"www.googleapis.com", "youtube.googleapis.com"}
                and url.path == "/upload/youtube/v3/videos" and not url.fragment
                and parse_qs(url.query).get("upload_id")):
            return valor
    except ValueError:
        pass
    raise IntegracaoErro("sessao_invalida", "O YouTube não retornou um endereço de envio utilizável.")


def _corpo_json(dados: dict) -> bytes:
    return json.dumps(dados, ensure_ascii=False, allow_nan=False).encode("utf-8")


def _extrair_video(corpo: bytes) -> str:
    video = _json(corpo).get("id")
    if not isinstance(video, str) or not _VIDEO.fullmatch(video):
        raise IntegracaoErro("envio_sem_id", "A resposta do envio não incluiu um ID válido. Retome com a mesma publicação.")
    return video


def _offset_envio(headers: dict, tamanho: int) -> int:
    if not headers.get("range"):
        return 0
    m = re.fullmatch(r"bytes=0-([0-9]{1,18})", headers["range"])
    if m and int(m[1]) + 1 < tamanho:
        return int(m[1]) + 1
    raise IntegracaoErro("envio_indeterminado", "O YouTube retornou uma posição de envio incompatível.")


def _progresso_publicacao(chave_local, registro, fase, **campos) -> None:
    anterior = registro.get("progresso") or {}
    registro["progresso"] = {**{k: anterior[k] for k in ("bytes_enviados", "bytes_total", "percentual") if k in anterior},
                             "fase": fase, "atualizado_em": _iso(_agora()), **campos}
    _salvar(chave_local, registro)


def _progresso_envio(chave_local, registro, offset, tamanho) -> None:
    _progresso_publicacao(chave_local, registro, "enviando", bytes_enviados=offset, bytes_total=tamanho,
                          percentual=offset * 100 // tamanho)


def _enviar_video(token, pedido, video, registro, chave_local) -> str:
    tamanho = pedido["marca_video"][0]
    mime = mimetypes.guess_type(video.name)[0] or "application/octet-stream"
    if registro.get("sessao"):
        sessao = _url_sessao(registro["sessao"])
        status, headers, corpo = _request(sessao, method="PUT", token=token, data=b"",
                                          headers={"Content-Range": f"bytes */{tamanho}"})
        if status in (200, 201):
            return _extrair_video(corpo)
        if status in (404, 410):
            raise IntegracaoErro("sessao_expirada", "A sessão expirou. Confira o canal antes de iniciar outro envio.")
        if status != 308:
            _falha_google(status, corpo)
        offset = _offset_envio(headers, tamanho)
    else:
        url = _url(_UPLOAD + "/videos", {"uploadType": "resumable", "part": "snippet,status", "notifySubscribers": "false"})
        status, headers, corpo = _request(
            url, method="POST", token=token, data=_corpo_json({"snippet": pedido["snippet"], "status": pedido["status"]}),
            headers={"X-Upload-Content-Type": mime, "X-Upload-Content-Length": str(tamanho),
                     "Content-Type": "application/json; charset=utf-8"})
        if not 200 <= status < 300:
            _falha_google(status, corpo)
        sessao = _url_sessao(headers.get("location"))
        registro["sessao"] = sessao
        _salvar(chave_local, registro)
        offset = 0
    _progresso_envio(chave_local, registro, offset, tamanho)
    with video.open("rb") as arquivo:
        while offset < tamanho:
            if _marca(video) != pedido["marca_video"]:
                raise IntegracaoErro("midia_alterada", "O arquivo aprovado mudou durante o envio.")
            arquivo.seek(offset)
            dados = arquivo.read(min(_CHUNK, tamanho - offset))
            if not dados:
                raise IntegracaoErro("midia_alterada", "O arquivo aprovado mudou durante o envio.")
            fim = offset + len(dados) - 1
            status, headers, corpo = _request(sessao, method="PUT", token=token, data=dados, timeout=90,
                                              headers={"Content-Type": mime, "Content-Range": f"bytes {offset}-{fim}/{tamanho}"})
            if status in (200, 201):
                return _extrair_video(corpo)
            if status in (404, 410):
                raise IntegracaoErro("sessao_expirada", "A sessão expirou. Confira o canal antes de iniciar outro envio.")
            if status != 308:
                _falha_google(status, corpo)
            proximo = _offset_envio(headers, tamanho)
            if proximo <= offset or proximo > fim + 1:
                raise IntegracaoErro("envio_interrompido", "O envio não avançou. Retome com a mesma publicação.")
            offset = proximo
            _progresso_envio(chave_local, registro, offset, tamanho)
    raise IntegracaoErro("envio_sem_id", "O YouTube não confirmou o ID do vídeo.")


def _ler_video(token: str, video: str, canal: str) -> dict:
    url = _url(_DATA + "/videos", {"part": "snippet,status,processingDetails", "id": video})
    itens = _lista(_google(url, token=token).get("items"))
    item = _obj(itens[0]) if len(itens) == 1 else {}
    if item.get("id") != video:
        raise IntegracaoErro("video_nao_confirmado", "O YouTube ainda não confirmou o vídeo na leitura de retorno.")
    if _obj(item.get("snippet")).get("channelId") != canal:
        raise IntegracaoErro("canal_divergente", "A leitura de retorno não confirmou o canal solicitado.")
    return item


def _recibo_leitura(recibo: dict, pedido: dict, video: dict) -> dict:
    status = _obj(video.get("status"))
    privacidade = status.get("privacyStatus")
    publicacao = _data_externa(status.get("publishAt"))
    upload_status = _texto(status.get("uploadStatus"), 30)
    processamento = _texto(_obj(video.get("processingDetails")).get("processingStatus"), 30)
    estado = "enviado"
    url = None
    if privacidade == "public":
        estado, url = "publicado", f"https://www.youtube.com/watch?v={recibo['video_id']}"
    elif privacidade == "unlisted" and pedido.get("privacidade_final") == "unlisted":
        url = f"https://www.youtube.com/watch?v={recibo['video_id']}"
    elif privacidade == "private" and publicacao and publicacao == pedido.get("agendar_em"):
        estado = "agendado"
    return {**recibo, "estado": estado, "privacidade": privacidade if privacidade in ("private", "unlisted", "public") else None,
            "agendado_em": publicacao, "upload_status": upload_status, "processamento": processamento,
            "verificado_em": _iso(_agora()), "url": url}


def _prazo(agenda: str | None) -> None:
    if agenda and _instante(agenda) <= _agora() + timedelta(minutes=1):
        raise IntegracaoErro("agendamento_invalido", "Escolha um horário pelo menos um minuto no futuro.")


def _configurar_video_google(token: str, video: dict, pedido: dict) -> None:
    status = _obj(video.get("status"))
    preservar = ("license", "embeddable", "publicStatsViewable", "selfDeclaredMadeForKids", "containsSyntheticMedia")
    campos = {nome: status[nome] for nome in preservar if nome in status}
    campos.update({k: v for k, v in pedido["status"].items() if k != "privacyStatus"})
    campos["privacyStatus"] = pedido.get("privacidade_final", "private")
    if pedido["agendar_em"]:
        _prazo(pedido["agendar_em"])
        campos["publishAt"] = pedido["agendar_em"]
    _google(_url(_DATA + "/videos", {"part": "status"}), token=token, method="PUT",
            data=_corpo_json({"id": video["id"], "status": campos}),
            headers={"Content-Type": "application/json; charset=utf-8"})


def _enviar_capa(token: str, capa: Path, pedido: dict, video: str) -> None:
    if _marca(capa) != pedido["marca_capa"]:
        raise IntegracaoErro("midia_alterada", "A thumbnail aprovada mudou antes do envio.")
    mime = "image/png" if capa.suffix.lower() == ".png" else "image/jpeg"
    url = _url(_UPLOAD + "/thumbnails/set", {"videoId": video, "uploadType": "media"})
    _google(url, method="POST", token=token, data=capa.read_bytes(), headers={"Content-Type": mime}, timeout=90)


def _gravar_recibo_no_pacote(recibo: dict) -> None:
    if not recibo["video_id"]:
        return
    arquivo = _pasta_publicacao(recibo["episodio"]) / "publicacao.json"
    pacote = _json_local(arquivo)
    if pacote and (pacote.get("video_id") != recibo["video_id"] or pacote.get("youtube") != recibo):
        gravar_json(arquivo, {**pacote, "video_id": recibo["video_id"], "youtube": recibo})


def _estado_publicacao(chave_local, registro, ativo=None) -> dict:
    progresso = (registro.get("progresso") or {}).copy()
    if ativo is None:
        ativo = _publicacao_ativa(chave_local)
    if progresso and not ativo and progresso["fase"] in ("enviando", "capa", "agendando", "privacidade"):
        progresso["fase"] = "interrompido"
    return {"recibo": registro.get("recibo"), "progresso": {**progresso, "ativo": ativo}}


def _recebido(recibo: dict, pedido: dict) -> bool:
    if pedido["agendar_em"]:
        return recibo["estado"] in ("agendado", "publicado")
    return recibo["privacidade"] == pedido.get("privacidade_final", "private") and not recibo["agendado_em"]


def _processamento_falhou(recibo: dict) -> bool:
    return (recibo["upload_status"] in ("failed", "rejected", "deleted")
            or recibo["processamento"] in ("terminated", "failed"))


def _fase_remota(recibo: dict) -> str:
    if _processamento_falhou(recibo):
        return "erro"
    if recibo["processamento"] == "succeeded" or recibo["upload_status"] == "processed":
        return "concluido"
    return "processando"


def _atualizar_leitura(chave_local, registro, token):
    pedido, recibo = registro["pedido"], registro["recibo"]
    leitura = _ler_video(token, recibo["video_id"], pedido["canal_id"])
    registro["recibo"] = _recibo_leitura(recibo, pedido, leitura)
    _salvar(chave_local, registro)
    return leitura


def _validar_versao(dados: dict, base: Path) -> None:
    if "versao" not in dados:
        return
    _, canal, infantil = _perfil_publicacao(base)
    pacote = _json_local(base / "publicacao.json")
    if dados["versao"] != _versao_pacote(base, pacote, canal, infantil, _declaracao_sintetica(base)):
        raise IntegracaoErro("revisao_desatualizada", "O pacote ou a mídia mudou. Abra novamente a revisão.")


def _retomar_midias(episodio: str, registro: dict) -> tuple[Path | None, Path | None]:
    pedido, recibo = registro["pedido"], registro["recibo"]
    base = _pasta_publicacao(episodio)
    _, esperado, _ = _perfil_publicacao(base)
    if esperado and esperado != pedido["canal_id"]:
        raise IntegracaoErro("canal_divergente", "O canal do perfil mudou desde a revisão.")
    video = capa = None
    if not recibo["video_id"]:
        video = _arquivo_saida(base, pedido["video"], (".mp4", ".mov", ".webm", ".mkv"))
        if _marca(video) != pedido["marca_video"]:
            raise IntegracaoErro("midia_alterada", "O vídeo aprovado mudou desde o início do envio.")
    if recibo["thumbnail"] == "pendente":
        capa = _arquivo_saida(base, pedido["thumbnail"], (".jpg", ".jpeg", ".png"))
        if _marca(capa) != pedido["marca_capa"]:
            raise IntegracaoErro("midia_alterada", "A thumbnail aprovada mudou desde o início do envio.")
    return video, capa


def _concluir_envio(chave_local, registro, token, video, capa):
    pedido, recibo = registro["pedido"], registro["recibo"]
    if not recibo["video_id"]:
        recibo["video_id"] = _enviar_video(token, pedido, video, registro, chave_local)
        recibo.update(estado="enviado", enviado_em=_iso(_agora()))
        registro.pop("sessao", None)
        tamanho = pedido["marca_video"][0]
        _progresso_publicacao(chave_local, registro, "processando", bytes_enviados=tamanho,
                              bytes_total=tamanho, percentual=100)
    _gravar_recibo_no_pacote(recibo)
    leitura = _atualizar_leitura(chave_local, registro, token)
    recibo = registro["recibo"]
    if _processamento_falhou(recibo):
        raise IntegracaoErro("processamento_falhou", "O YouTube informou que o processamento do vídeo falhou.")
    if not _recebido(recibo, pedido) and (recibo["privacidade"] != "private" or recibo["agendado_em"]):
        raise IntegracaoErro("privacidade_divergente", "O estado do vídeo no YouTube difere da revisão.")

    if capa and recibo["thumbnail"] == "pendente":
        _progresso_publicacao(chave_local, registro, "capa")
        _enviar_capa(token, capa, pedido, recibo["video_id"])
        recibo["thumbnail"] = "enviada"
        _salvar(chave_local, registro)
    if not _recebido(recibo, pedido):
        agendar = bool(pedido["agendar_em"])
        _progresso_publicacao(chave_local, registro, "agendando" if agendar else "privacidade")
        _configurar_video_google(token, leitura, pedido)
        _atualizar_leitura(chave_local, registro, token)
        recibo = registro["recibo"]
        if not _recebido(recibo, pedido):
            if agendar:
                raise IntegracaoErro("agendamento_nao_confirmado", "O horário ainda não foi confirmado na leitura de retorno.")
            raise IntegracaoErro("privacidade_divergente", "A privacidade ainda não foi confirmada na leitura de retorno.")

    if recibo["estado"] == "publicado" and pedido["agendar_em"] and not registro.get("agendamento_confirmado"):
        raise IntegracaoErro("privacidade_divergente", "O vídeo ficou público antes da confirmação do agendamento.")
    if recibo["estado"] == "agendado":
        registro["agendamento_confirmado"] = True
    _progresso_publicacao(chave_local, registro, _fase_remota(recibo))
    _gravar_recibo_no_pacote(recibo)


def _publicar(dados: dict, somente_cache=False) -> dict:
    chave_local, episodio, publicacao = _chave_publicacao(dados)
    acao = dados.get("acao", "enviar")
    if somente_cache or acao == "status":
        registro = _ler(chave_local) or {}
        resultado = {"ok": True, **_estado_publicacao(chave_local, registro)}
        if acao == "revisao":
            resultado["revisao"] = _revisao_publicacao(dados, episodio, registro)
        return resultado
    if acao not in ("enviar", "retomar", "verificar"):
        raise IntegracaoErro("acao_invalida", "Ação de publicação inválida.")
    if acao in ("enviar", "retomar") and not _bool(dados, "confirmado"):
        raise IntegracaoErro("confirmacao_necessaria", "Confirme o canal, os arquivos, a privacidade e o horário antes de enviar.")
    with _bloquear_publicacao(chave_local):
        registro = _ler(chave_local)
        try:
            if acao == "verificar":
                if not registro or not registro["recibo"]["video_id"]:
                    raise IntegracaoErro("video_nao_confirmado", "Esta publicação ainda não tem um ID confirmado pelo YouTube.")
                pedido = registro["pedido"]
                token, conta = _sessao(_LEITURA, canal_id=pedido["canal_id"])
                _validar_canal(token, conta, pedido["canal_id"])
                _atualizar_leitura(chave_local, registro, token)
                recibo = registro["recibo"]
                _gravar_recibo_no_pacote(recibo)
                if _processamento_falhou(recibo):
                    raise IntegracaoErro("processamento_falhou", "O YouTube informou que o processamento do vídeo falhou.")
                if recibo["estado"] == "agendado":
                    registro["agendamento_confirmado"] = True
                if _recebido(recibo, pedido) and recibo["thumbnail"] != "pendente":
                    _progresso_publicacao(chave_local, registro, _fase_remota(recibo))
                return {"ok": True, **_estado_publicacao(chave_local, registro, ativo=False)}

            if acao == "retomar":
                if not registro:
                    raise IntegracaoErro("publicacao_inexistente", "Abra a revisão para iniciar a publicação.")
                pedido = registro["pedido"]
                if pedido.get("privacidade_final") == "public" and not _bool(dados, "confirmado_publico"):
                    raise IntegracaoErro("confirmacao_publica_necessaria", "Confirme novamente a publicação pública.")
                video, capa = _retomar_midias(episodio, registro)
            else:
                _validar_versao(dados, _pasta_publicacao(episodio))
                pedido, video, capa = _pedido_publicacao(dados, episodio)
                if registro and registro["pedido"] != pedido:
                    raise IntegracaoErro("pedido_alterado", "O pacote, canal ou agendamento diferem da tentativa registrada.")
            if not registro:
                _prazo(pedido["agendar_em"])
            escopos = [_LEITURA, _ENVIAR]
            if pedido["agendar_em"] or pedido.get("privacidade_final"):
                escopos.append(_AGENDAR)
            token, conta = _sessao(*escopos, canal_id=pedido["canal_id"])
            _validar_canal(token, conta, pedido["canal_id"])
            if not registro:
                recibo = {"publicacao_id": publicacao, "episodio": episodio, "canal_id": pedido["canal_id"],
                          "video_id": None, "estado": "iniciado", "privacidade": None, "agendado_em": None,
                          "thumbnail": "pendente" if capa else "ausente", "enviado_em": None, "url": None,
                          "titulo": pedido["snippet"]["title"]}
                if pedido.get("agendar_em"):
                    recibo["agendamento_solicitado"] = pedido["agendar_em"]
                if pedido.get("agenda_id"):
                    recibo["agenda_id"] = pedido["agenda_id"]
                registro = {"pedido": pedido, "recibo": recibo}
                _progresso_envio(chave_local, registro, 0, pedido["marca_video"][0])
            _concluir_envio(chave_local, registro, token, video, capa)
            return {"ok": True, **_estado_publicacao(chave_local, registro, ativo=False)}
        except (IntegracaoErro, OSError, sqlite3.Error) as exc:
            if not isinstance(exc, IntegracaoErro):
                exc = IntegracaoErro("falha_local", "Não foi possível ler ou salvar o estado local do envio.")
            if registro:
                _progresso_publicacao(chave_local, registro, "erro", erro=exc.resultado["erro"])
                exc.resultado.update(_estado_publicacao(chave_local, registro, ativo=False))
            raise exc


# Contrato usado pelo terminal e pelo servidor local.

def get(recurso, params=None) -> dict:
    """Lê estado e dados locais. Nenhum GET consulta os provedores."""
    return _operacao(recurso, {} if params is None else params, escrita=False)


def post(recurso, data) -> dict:
    """Executa uma ação explícita e devolve um resultado serializável."""
    return _operacao(recurso, data, escrita=True)


def _operacao(recurso, dados, escrita) -> dict:
    try:
        if not isinstance(dados, dict):
            raise IntegracaoErro("parametros_invalidos", "Informe os parâmetros em um objeto JSON.")
        if recurso == "integracoes" and not escrita:
            return {"ok": True, "youtube": _status_youtube(), "garimpo": _garimpo_status()}
        if recurso == "youtube":
            return _youtube(dados) if escrita else _status_youtube(_canal_param(dados))
        if recurso == "garimpo" and not escrita:
            return {"ok": True, **_garimpo_status()}
        if recurso in ("analytics", "retencao"):
            if recurso == "retencao":
                _id(dados.get("video_id"), _VIDEO, "video_id")
            if escrita and dados.get("acao", "sincronizar") != "sincronizar":
                raise IntegracaoErro("acao_invalida", "Ação de Analytics inválida.")
            return _analytics(dados, sincronizar=escrita)
        if recurso in ("tendencias", "nichos"):
            return _garimpo(recurso, dados, escrever=escrita)
        if recurso == "publicar":
            return _publicar(dados, somente_cache=not escrita)
        raise IntegracaoErro("recurso_invalido", "Recurso de integração indisponível para esta operação.")
    except IntegracaoErro as exc:
        return exc.resultado
    except (OSError, sqlite3.Error, ValueError):
        return IntegracaoErro("falha_local", "Não foi possível ler ou salvar o estado local da integração.").resultado


def cli(argv) -> int:
    parser = argparse.ArgumentParser(description="Integrações do Studio OS. GET usa o estado local.")
    parser.add_argument("metodo", choices=("get", "post"))
    parser.add_argument("recurso", choices=("integracoes", "analytics", "retencao", "tendencias", "nichos", "garimpo", "publicar", "youtube"))
    entrada = parser.add_mutually_exclusive_group()
    entrada.add_argument("--json", help="Parâmetros em JSON")
    entrada.add_argument("--json-file", help="Caminho de um arquivo JSON. Use - para stdin.")
    parser.add_argument("--acao", help="Ação explícita, por exemplo importar, sincronizar ou verificar")
    args = parser.parse_args(argv)

    def imprimir(objeto):
        print(json.dumps(objeto, ensure_ascii=True, allow_nan=False), flush=True)

    try:
        dados = {}
        if args.json_file:
            if args.json_file == "-":
                corpo = sys.stdin.buffer.read(_MAX_BYTES + 1)
            else:
                with Path(args.json_file).open("rb") as fonte:
                    corpo = fonte.read(_MAX_BYTES + 1)
            if len(corpo) > _MAX_BYTES:
                raise IntegracaoErro("entrada_grande", "O arquivo JSON excedeu o limite local.")
            dados = _json(corpo)
        elif args.json is not None:
            dados = _json(args.json.encode())
        if args.acao:
            dados["acao"] = args.acao
    except IntegracaoErro as exc:
        imprimir(exc.resultado)
        return 1
    except (OSError, ValueError):
        imprimir(IntegracaoErro("entrada_invalida", "Não foi possível ler o JSON informado.").resultado)
        return 1

    resultado = get(args.recurso, dados) if args.metodo == "get" else post(args.recurso, dados)
    imprimir(resultado)
    if resultado.get("url_autorizacao"):
        with _GUARDA_OAUTH:
            pendente = _oauth_pendente
        if pendente:
            print("Abra url_autorizacao no navegador para concluir a conexão.", file=sys.stderr, flush=True)
            pendente["fim"].wait(_TIMEOUT_OAUTH + 35)
        estado = get("youtube")
        imprimir(estado)
        return 0 if estado.get("conectado") and not estado.get("ultimo_erro") and estado.get("estado") != "autorizando" else 1
    return 0 if resultado["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(cli(sys.argv[1:]))

