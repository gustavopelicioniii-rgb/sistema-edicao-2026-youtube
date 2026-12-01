"""Previsão local de imagens e notificação opcional de produção no Windows."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import math
import os
import re
import subprocess
import threading

from . import imagens_ia, mistura
from .banco import clipes_necessarios, fontes_manuais
from .util import EPISODIOS, ErroFluxo, ler_json

_NOME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}")
_FUSO_BRASILIA = timezone(timedelta(hours=-3), name="Brasília")
_ETAPAS_PARCIAIS = {"roteiro", "narracao", "midia", "analisar", "timeline", "thumbnail", "publicacao"}
_ETAPAS = {
    "roteiro": "Roteiro", "narracao": "Narração", "midia": "Mídia", "analisar": "Análise",
    "timeline": "Montagem", "render": "Renderização", "thumbnail": "Thumbnail",
    "publicacao": "Pacote de publicação", "verificar": "Verificação", "shorts": "Shorts",
}


def _numero(valor, campo, minimo, maximo):
    try:
        n = float(valor) if not isinstance(valor, bool) else float("nan")
    except (TypeError, ValueError, OverflowError):
        n = float("nan")
    if not minimo <= n <= maximo:
        raise ErroFluxo(f"{campo} precisa estar entre {minimo:g} e {maximo:g}.")
    return n


def _perfil(dados):
    from .episodio import Episodio, carregar_perfil

    canal, episodio = dados.get("canal"), dados.get("episodio")
    if bool(canal) == bool(episodio):
        raise ErroFluxo("Informe um canal ou um episódio.")
    nome = episodio or canal
    if not isinstance(nome, str) or not _NOME.fullmatch(nome):
        raise ErroFluxo("Identificador de canal ou episódio inválido.")
    if not episodio:
        return carregar_perfil(canal), None
    pasta = (EPISODIOS / episodio).resolve()
    if pasta.parent != EPISODIOS.resolve():
        raise ErroFluxo("O episódio precisa estar na pasta do estúdio.")
    ep = Episodio.abrir(str(pasta))
    return ep.perfil(), ep


def _paragrafos(perfil, ep, dados):
    """Duração por parágrafo e uso de material externo, conforme as entradas conhecidas."""
    from .montagem import ler_roteiro
    from .narrador import tempos_validos
    from .roteirista import metas, paragrafos_do_texto

    roteiro = dados.get("roteiro")
    if roteiro is not None and (not isinstance(roteiro, str) or len(roteiro) > 500_000):
        raise ErroFluxo("Informe até 500.000 caracteres de roteiro.")
    roteiro = (roteiro or "").strip()
    est = perfil["estudio"]
    ppm = _numero(est["palavras_por_minuto"], "Palavras por minuto", 1, 1000)
    if roteiro:
        textos = paragrafos_do_texto(roteiro)
        if not textos:
            raise ErroFluxo("O roteiro precisa conter texto de narração.")
        return "roteiro", [(i, len(t.split()) * 60 / ppm, 0) for i, t in enumerate(textos, 1)]

    if ep and ep.roteiro.is_file():
        pars = ler_roteiro(ep.roteiro)
        textos = [p["texto"] for p in pars]
        manuais = fontes_manuais(ep.roteiro.read_text(encoding="utf-8"))
        com_busca = [i for i, p in enumerate(pars, 1) if i not in manuais and any(
            diretiva["nome"] == "busca" for diretiva in p["diretivas"])]
        if pars and not textos[0].startswith("Cole aqui o roteiro."):
            mede = tempos_validos(ep, textos)
            duracoes = ([p["fim"] - p["inicio"] + 0.5 for p in ler_json(ep.trabalho / "narracao.json")["paragrafos"]]
                        if mede else [len(t.split()) * 60 / ppm for t in textos])
            midia = ler_json(ep.trabalho / "midia.json", {}) or {}
            itens, por_paragrafo = midia.get("itens", {}), midia.get("paragrafos", {})
            existentes = {}
            for i in com_busca:
                fontes = por_paragrafo.get(str(i), {}).get("fontes", [])
                existentes[i] = sum(1 for f in set(fontes) if f.startswith("us_")
                                     and itens.get(f, {}).get("arquivo")
                                     and (ep.pasta / itens[f]["arquivo"]).is_file())
            return ("narracao" if mede else "roteiro"), [(i, duracoes[i - 1], existentes[i]) for i in com_busca]

    dur = dados.get("duracao")
    if dur is None:
        dur = (ep.config.get("estudio") or {}).get("duracao_min") if ep else None
        if dur is None:
            dur = est["duracao_alvo_min"]
    dur = _numero(dur, "Duração em minutos", 0.1, 600)
    m = metas(perfil, dur)
    n = round((m["paragrafos_min"] + m["paragrafos_max"]) / 2)
    return "duracao_alvo", [(i, 60 * dur / n, 0) for i in range(1, n + 1)]


def _reset(agora):
    if agora.tzinfo is None:
        raise ValueError("Informe um horário com fuso.")
    utc = agora.astimezone(timezone.utc)
    return (utc.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)).astimezone(_FUSO_BRASILIA)


def previsao(dados: dict, *, agora: datetime | None = None) -> dict:
    """Calcula demanda nominal de mídia e saldo local, sem consultar provedores.

    Entrada: canal ou episodio, duracao em minutos, roteiro colado opcional e
    overrides opcionais imagens_pct (null = automático), origem_imagens.
    """
    if not isinstance(dados, dict):
        raise ErroFluxo("Informe os dados da previsão.")
    perfil, ep = _perfil(dados)
    cfg = perfil["estudio"]["midia"]
    mix = dict(cfg.get("mistura") or {})
    if "imagens_pct" in dados:
        pct = dados["imagens_pct"]
        mix["imagens_pct"] = None if pct is None or pct == "auto" else _numero(pct, "Percentual de imagens", 0, 100)
    if "origem_imagens" in dados:
        if dados["origem_imagens"] not in mistura.ORIGENS:
            raise ErroFluxo("Origem de imagens inválida.")
        mix["origem_imagens"] = dados["origem_imagens"]
    mist = mistura.config({"estudio": {"midia": {"mistura": mix}}})
    usa_ia = mistura.usa_ia(mist)
    habilitada = usa_ia and imagens_ia.disponivel()
    ia = cfg.get("ia") or {}
    modelo = ia.get("modelo") or imagens_ia.MODELO_PADRAO
    passos = int(_numero(ia.get("passos", 4), "Passos", 1, 8))
    referencias = ia.get("referencias")
    custo = imagens_ia.neurons_estimados(modelo, passos, referencias=len(referencias) if isinstance(referencias, list) else 0)
    limite = _numero(ia.get("limite_diario_neurons", imagens_ia.COTA_GRATIS * 0.95),
                    "Limite diário", 0, 1e12)
    try:
        uso = imagens_ia.uso_hoje() if habilitada else None
        if uso is not None and (not math.isfinite(uso) or uso < 0):
            uso = None
    except (OSError, TypeError, ValueError, AttributeError, ErroFluxo):
        uso = None

    n = base = None
    if not usa_ia:
        n, base = 0, "somente_usuario"
    elif mist is not None:
        base, pars = _paragrafos(perfil, ep, dados)
        take = _numero(perfil["ritmo"]["take_medio_s"], "Take médio em segundos", 0.1, 600)
        clipes = {i: clipes_necessarios(dur, take, cfg) for i, dur, _ in pars}
        imagem_por_par = mistura.distribuir(clipes, mist["pct"])
        conta_usuario = mistura.usa_usuario(mist)
        n = sum(max(0, imagem_por_par[i] - (usuario if conta_usuario else 0)) for i, _, usuario in pars)
    capacidade = math.floor(limite / custo)
    cabem = math.floor(max(0.0, limite - uso) / custo) if uso is not None else None
    excede = n is not None and cabem is not None and n > cabem
    return {
        "estado": "somente_usuario" if not usa_ia else "ia_indisponivel" if not habilitada else
                  "saldo_indisponivel" if cabem is None else "automatico" if mist is None else "estimado",
        "imagens_estimadas": n, "cabem_hoje": cabem, "excede": excede, "base": base,
        "capacidade_diaria": capacidade if habilitada else None,
        "sugerido_em": _reset(agora or datetime.now(timezone.utc)).isoformat() if excede else None,
        "fuso": "America/Sao_Paulo", "cota_neurons": limite if habilitada else None,
        "neurons_por_imagem": custo if habilitada else None,
    }


def mensagem_producao(trabalho: dict) -> tuple[str, str] | None:
    """Retorna título e texto de alerta para a conclusão de uma produção."""
    if trabalho.get("tipo") != "produzir" or not trabalho.get("episodio"):
        return None
    status = trabalho.get("status")
    nome = " ".join(str(trabalho.get("titulo") or trabalho["episodio"]).split())[:180]
    etapa = trabalho.get("etapa")
    if status == "erro":
        return f"A produção parou em {_ETAPAS[etapa]}" if etapa in _ETAPAS else "A produção parou", nome
    args = trabalho.get("args") or str(trabalho.get("comando") or "").split()
    if status == "ok" and etapa not in _ETAPAS_PARCIAIS and not any(
        anterior == "--ate" and atual in _ETAPAS_PARCIAIS for anterior, atual in zip(args, args[1:])
    ):
        return f"Vídeo pronto: {nome}", ""
    return None


_AVISO_WINDOWS = r"""
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [Text.UTF8Encoding]::new($false)
$aviso = [Console]::ReadLine() | ConvertFrom-Json
if (Get-Module -ListAvailable -Name BurntToast) {
    try {
        if ($aviso.corpo) { New-BurntToastNotification -Text $aviso.titulo, $aviso.corpo }
        else { New-BurntToastNotification -Text $aviso.titulo }
        exit 0
    } catch {}
}
$sessao = [Diagnostics.Process]::GetCurrentProcess().SessionId
$msg = Join-Path $env:SystemRoot 'System32\msg.exe'
if ($sessao -gt 0 -and (Test-Path -LiteralPath $msg)) {
    $texto = (@($aviso.titulo, $aviso.corpo) | Where-Object { $_ }) -join ' — '
    & $msg $sessao '/time:5' $texto
}
"""


def notificar_windows(trabalho: dict, *, habilitado: bool = False) -> bool:
    """Solicita uma notificação na sessão do servidor, sem bloquear a fila."""
    if habilitado is not True or os.name != "nt":
        return False
    mensagem = mensagem_producao(trabalho)
    if mensagem is None:
        return False

    def enviar():
        import json

        try:
            subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", _AVISO_WINDOWS],
                           input=(json.dumps(dict(zip(("titulo", "corpo"), mensagem))) + "\n").encode("ascii"),
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=12, check=False,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.TimeoutExpired):
            pass  # O alerta é acessório à produção.

    threading.Thread(target=enviar, daemon=True, name="studio-aviso-windows").start()
    return True
