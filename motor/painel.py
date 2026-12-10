"""Painel local do estúdio (abre no navegador): http://127.0.0.1:8765

Servidor HTTP da biblioteca padrão, só em 127.0.0.1. Cada ação pesada (produzir, criar canal, importar e
indexar acervo) vira um trabalho numa fila de um por vez, rodando o próprio `fv.py` como subprocesso, com o
log ao vivo no painel. Segurança: aceita só Host local (contra DNS rebinding), toda ação POST exige o token
gerado na inicialização (embutido na página; outro site não consegue lê-lo) e nenhum valor de chave de API
é enviado ao navegador — só se ela está configurada ou não.
"""
from __future__ import annotations

import base64
import json
import mimetypes
import os
import re
import secrets
import signal
import subprocess
import sys
import tempfile
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from .studio_fila import HistoricoFila
from .studio_servicos import comando_transicao, studio_get, studio_post
from .util import EPISODIOS, PERFIS, RAIZ, ErroFluxo, gravar_json, ler_json

PASTA_WEB = RAIZ / "painel"
NOME_OK = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
ETAPA_LOG = re.compile(r"^=== \[(\d+)/(\d+)\] (\w+) ===")
PROGRESSO_LOG = re.compile(r"^\[progresso\] (\d+)/(\d+) ?(.*)$")
TIPOS = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".js": "application/javascript; charset=utf-8", ".json": "application/json; charset=utf-8",
         ".md": "text/markdown; charset=utf-8", ".txt": "text/plain; charset=utf-8", ".jpg": "image/jpeg",
         ".jpeg": "image/jpeg", ".png": "image/png", ".mp4": "video/mp4", ".wav": "audio/wav", ".mp3": "audio/mpeg",
         ".svg": "image/svg+xml"}


# ------------------------------------------------------------------ fila de trabalhos
class Fila:
    """Um trabalho por vez (render e CLIP ocupam a CPU inteira); o resto espera na fila."""

    def __init__(self, arquivo: Path | None = None):
        self.historico = HistoricoFila(arquivo) if arquivo is not None else None
        self.trabalhos = self.historico.carregar() if self.historico else []
        self._ultima_gravacao = 0.0
        self.lock = threading.RLock()
        self.evento = threading.Event()
        self._proc = None
        threading.Thread(target=self._laco, daemon=True).start()

    def adicionar(self, tipo: str, args: list[str], titulo: str, episodio: str | None = None,
                  automacao: dict | None = None, depende_de: str | None = None, iniciar_em: datetime | None = None) -> dict:
        t = {"id": secrets.token_hex(4), "tipo": tipo, "args": [str(a) for a in args], "titulo": titulo,
             "episodio": episodio, "status": "na_fila", "criado": _agora(), "inicio": None, "fim": None,
             "etapa": None, "etapa_n": 0, "linhas": deque(maxlen=5000), "n": 0, "retorno": None}
        if automacao:
            t["automacao"] = {k: automacao.get(k) for k in ("id", "no", "tentativa")}
        if iniciar_em is not None:
            t["iniciar_em"] = iniciar_em.astimezone(timezone.utc).isoformat()
        with self.lock:
            if depende_de:
                anterior = next((x for x in self.trabalhos if x["id"] == depende_de), None)
                if not anterior or anterior["episodio"] != episodio:
                    raise ErroFluxo("A tarefa anterior não pertence ao episódio.")
                t["depende_de"] = depende_de
            if episodio and not depende_de and any(x["episodio"] == episodio and x["status"] in ("na_fila", "rodando") for x in self.trabalhos):
                raise ErroFluxo("O episódio já tem uma tarefa ativa.")
            self._salvar(t)
            self.trabalhos.append(t)
        self.evento.set()
        return t

    def _salvar(self, t: dict):
        if self.historico:
            self.historico.salvar(t)

    def resumo(self, t: dict) -> dict:
        return {k: v for k, v in t.items() if k not in ("linhas", "args")} | {"comando": "fv " + " ".join(t["args"])}

    def obter(self, tid: str) -> dict | None:
        with self.lock:
            return next((t for t in self.trabalhos if t["id"] == tid), None)

    def ativo_do_episodio(self, nome: str) -> dict | None:
        with self.lock:
            for estado in ("rodando", "na_fila"):
                trabalho = next((t for t in reversed(self.trabalhos)
                                 if t["episodio"] == nome and t["status"] == estado), None)
                if trabalho:
                    return trabalho
            return None

    def ultimo_do_episodio(self, nome: str) -> dict | None:
        with self.lock:
            return next((t for t in reversed(self.trabalhos) if t["episodio"] == nome), None)

    def ocupado(self) -> bool:
        with self.lock:
            return any(t["status"] in ("na_fila", "rodando") for t in self.trabalhos)

    def cancelar(self, tid: str) -> bool:
        t = self.obter(tid)
        if not t:
            return False
        with self.lock:
            if t["status"] == "na_fila":
                t["status"], t["fim"] = "cancelado", _agora()
                self._salvar(t)
                return True
            if t["status"] != "rodando" or self._proc is None:
                return False
            pid = self._proc.pid
            t["cancelado"] = True
        _matar_arvore(pid)
        return True

    def _proximo(self) -> dict | None:
        with self.lock:
            por_id = {t["id"]: t for t in self.trabalhos}
            agora = datetime.now(timezone.utc)
            for t in self.trabalhos:
                if t["status"] != "na_fila":
                    continue
                if t.get("iniciar_em") and datetime.fromisoformat(t["iniciar_em"]) > agora:
                    continue
                dependente = t.get("depende_de")
                if dependente:
                    estado = por_id.get(dependente, {}).get("status")
                    if estado in ("na_fila", "rodando"):
                        continue
                    if estado != "ok":
                        t["status"], t["fim"] = "cancelado", _agora()
                        self._linha(t, "Tarefa cancelada porque a etapa anterior não terminou com sucesso.")
                        self._salvar(t)
                        continue
                t["status"], t["inicio"] = "rodando", _agora()
                self._salvar(t)
                return t
            return None

    def _laco(self):
        while True:
            t = self._proximo()
            if not t:
                self.evento.wait(1.0)
                self.evento.clear()
                continue
            try:
                self._rodar(t)
                self._depois(t)
            except (ErroFluxo, OSError, ValueError) as e:
                t["fim"] = t["fim"] or _agora()
                if t["status"] == "rodando":
                    t["status"] = "erro"
                self._linha(t, f"[studio] {e}")
                self._salvar(t)

    def _automacao(self, t: dict, acao: str, **extras):
        item = t.get("automacao")
        if not item or not item.get("id"):
            return None
        return studio_post("automacoes", {"acao": acao, "execucao": item["id"],
                                           "no": item["no"], "tentativa": item["tentativa"], **extras})

    def _depois(self, t: dict):
        if t["tipo"] == "produzir" and t["status"] in ("ok", "erro"):
            from .config import chave
            from .studio_qualidade import notificar_windows
            notificar_windows(t, habilitado=chave("STUDIO_AVISO_WINDOWS") == "1")
        if t.get("automacao"):
            acao = {"ok": "concluir", "erro": "falhar", "cancelado": "interromper"}.get(t["status"])
            if acao:
                dados = self._automacao(t, acao, **({"erro": "Falha no motor. Consulte os logs da tarefa."} if acao == "falhar" else {}))
                if dados and dados.get("comando"):
                    self.adicionar("automacao", dados["comando"], t["titulo"], t["episodio"], dados.get("item"))
        if t.get("episodio") and t["tipo"] in ("produzir", "automacao") and t.get("inicio"):
            inicio = datetime.fromisoformat(t["inicio"])
            fim = datetime.fromisoformat(t["fim"])
            categoria = {"narracao": "narracao", "midia": "imagens", "render": "edicao",
                         "verificar": "edicao", "shorts": "edicao"}.get(t.get("etapa"), "outros")
            if (EPISODIOS / t["episodio"] / "episodio.json").is_file():
                studio_post("custos", {"acao":"registrar", "id": f"fila-{t['id']}", "episodio": t["episodio"],
                            "provedor": "Motor local", "operacao": t.get("etapa") or t["tipo"], "unidade": "segundos",
                            "quantidade": max(0, (fim - inicio).total_seconds()), "origem": "local", "categoria": categoria})

    def _rodar(self, t: dict):
        try:
            self._automacao(t, "iniciar")
        except ErroFluxo as e:
            t["status"], t["fim"] = "erro", _agora()
            self._linha(t, str(e))
            self._salvar(t)
            return
        env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
        try:
            self._proc = subprocess.Popen([sys.executable, "-u", str(RAIZ / "fv.py"), *t["args"]], cwd=RAIZ,
                                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                          encoding="utf-8", errors="replace", env=env, bufsize=1,
                                          start_new_session=os.name != "nt")
        except OSError as e:
            t["status"], t["fim"] = "erro", _agora()
            self._linha(t, f"ERRO ao iniciar: {e}")
            self._salvar(t)
            return
        for bruta in self._proc.stdout:
            for linha in bruta.replace("\r", "\n").split("\n"):
                if linha.strip() and not _ruido(linha):
                    self._linha(t, linha.rstrip())
        t["retorno"] = self._proc.wait()
        self._proc = None
        t["fim"] = _agora()
        t["status"] = "cancelado" if t.get("cancelado") else ("ok" if t["retorno"] == 0 else "erro")
        self._salvar(t)

    def _linha(self, t: dict, linha: str):
        p = PROGRESSO_LOG.match(linha.strip())
        if p:  # contador da etapa ("Nesta etapa 3 de 10"): vai para o painel, não para o log
            msg, sep, extra = p.group(3).rpartition(" | progresso=")
            avancar = {"atual": int(p.group(1)), "total": int(p.group(2)),
                       "msg": msg if sep else p.group(3), "etapa": t.get("etapa")}
            if sep:
                try:
                    meta = json.loads(extra)
                except ValueError:
                    meta = {}
                if isinstance(meta, dict):
                    avancar.update({k: meta[k] for k in ("fase", "arquivo") if isinstance(meta.get(k), str)})
            t["progresso"] = avancar
            agora = time.monotonic()
            if agora - self._ultima_gravacao >= 2:
                self._salvar(t)
                self._ultima_gravacao = agora
            return
        m = ETAPA_LOG.match(linha.strip())
        if m:
            t["etapa_n"], t["etapa"] = int(m.group(1)), m.group(3)
            t["etapa_total"] = int(m.group(2))
            t["etapa_inicio"] = _agora()
            t["progresso"] = None
        t["linhas"].append(linha)
        t["n"] += 1
        agora = time.monotonic()
        if m or agora - self._ultima_gravacao >= 2:
            self._salvar(t)
            self._ultima_gravacao = agora


def _ruido(linha: str) -> bool:
    """Progresso do yt-dlp e avisos repetitivos do desafio JS do YouTube não ajudam no painel."""
    s = linha.strip()
    return (s.startswith("[download]") and "%" in s and "100%" not in s) or "deno" in s or s.startswith("at ")


def _matar_arvore(pid: int):
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    else:
        try:
            os.killpg(pid, signal.SIGTERM)
        except OSError:
            pass


def _agora() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ------------------------------------------------------------------ dados para o painel
def canais() -> list[dict]:
    from .episodio import carregar_perfil
    out = []
    for p in sorted(PERFIS.glob("*.json")):
        if p.stem.startswith("_"):
            continue
        try:
            perfil = carregar_perfil(p.stem)
        except (ErroFluxo, ValueError):
            continue
        est = perfil.get("estudio", {})
        out.append({
            "nome": p.stem, "idioma": perfil["idioma"], "formato": perfil["formato"],
            "comentario": ler_json(p).get("_comentario", ""), "identidade": perfil["identidade"],
            "ritmo": {k: perfil["ritmo"].get(k) for k in ("take_medio_s", "take_min_s", "take_max_s", "variacao", "transicao")},
            "legendas": {k: perfil["legendas"].get(k) for k in ("modo", "maiusculas", "fonte")},
            "movimentos": perfil.get("efeitos", {}).get("movimentos") or [],
            "estudio": {"nicho": est.get("nicho"), "publico": est.get("publico"), "tom": est.get("tom"),
                        "duracao_alvo_min": est.get("duracao_alvo_min"), "palavras_por_minuto": est.get("palavras_por_minuto"),
                        "referencias": est.get("referencias") or [],
                        "ideias": (est.get("guia") or {}).get("ideias_de_temas") or []},
            "mistura": (est.get("midia") or {}).get("mistura") or {},
            "estilo_video": perfil.get("estilo_video", {}),
            "aprendido": bool(est.get("referencias")),
            "relatorio": (PERFIS / "estilos" / f"{p.stem}.md").exists(),
        })
    out.sort(key=lambda c: (not c["aprendido"], c["nome"]))
    return out


def validar_mistura(d: dict) -> dict:
    """{'imagens_pct': 0..100 | None, 'origem_imagens': ...} vindo do painel."""
    from .mistura import ORIGENS
    pct = d.get("imagens_pct")
    if pct in (None, "", "auto"):
        pct = None
    else:
        try:
            pct = round(max(0.0, min(100.0, float(pct))))
        except (TypeError, ValueError) as e:
            raise ErroFluxo("a % de imagens precisa ser um número de 0 a 100") from e
    origem = d.get("origem_imagens") or "usuario_e_ia"
    if origem not in ORIGENS:
        raise ErroFluxo("origem das imagens inválida")
    return {"imagens_pct": pct, "origem_imagens": origem}


def salvar_mistura_canal(perfil: str, d: dict) -> dict:
    arq = PERFIS / f"{perfil}.json"
    if not arq.is_file():
        raise ErroFluxo("canal não encontrado")
    m = validar_mistura(d)
    dados = ler_json(arq)
    dados.setdefault("estudio", {}).setdefault("midia", {})["mistura"] = m
    gravar_json(arq, dados)
    return m


def _mais_recente(pastas: list[Path], padroes: tuple[str, ...]) -> Path | None:
    achados = [a for d in pastas if d.is_dir() for pad in padroes for a in d.glob(pad) if a.is_file()]
    return max(achados, key=lambda a: a.stat().st_mtime) if achados else None


def acompanhar(nome: str, fila: "Fila") -> dict:
    """Tudo que a tela de acompanhamento precisa de um episódio: etapa, contador, tempos e uma prévia ao vivo."""
    pasta = EPISODIOS / nome
    t = fila.ativo_do_episodio(nome) or fila.ultimo_do_episodio(nome)
    if t and t.get("tipo") == "previa":
        t = None
    cfg = ler_json(pasta / "episodio.json", {})
    etapas = (ler_json(pasta / "trabalho" / "producao.json", {}) or {}).get("etapas") or {}
    tl = ler_json(pasta / "timeline.json", {}) or {}
    narr = ler_json(pasta / "trabalho" / "narracao.json", {}) or {}
    pub = ler_json(pasta / "saida" / "publicacao.json", {}) or {}
    rodando = bool(t and t["status"] in ("rodando", "na_fila"))
    etapa = t.get("etapa") if t else None
    finais = sorted((pasta / "saida").glob("*_horizontal.mp4")) or sorted((pasta / "saida").glob("*.mp4"))
    previa, tipo = None, None
    thumbs = sorted((pasta / "saida").glob("thumbnail_*.jpg"))
    principal = Path(pub.get("thumbnail") or "").name
    capa = next((p for p in thumbs if p.name == principal), None) or next(iter(thumbs), None)
    progresso_atual = (t or {}).get("progresso") or {}
    if rodando and progresso_atual.get("fase") == "exportacao":
        previa = capa
    elif rodando and progresso_atual.get("fase") == "takes":
        rel = progresso_atual.get("arquivo")
        if rel:
            segmentos = (pasta / "trabalho" / "segmentos").resolve()
            candidato = (pasta / rel).resolve()
            if candidato.is_relative_to(segmentos) and candidato.suffix == ".mp4" and candidato.is_file():
                previa = candidato
    elif rodando and etapa in ("midia", "analisar", "timeline"):
        previa = _mais_recente([pasta / "fontes", pasta / "trabalho" / "imagens_ia"], ("*.mp4", "*.jpg"))
    if previa is None and finais and not (rodando and (etapa in ("roteiro", "narracao", "midia", "analisar", "timeline", "render")
                                                      or progresso_atual.get("fase") in ("takes", "exportacao"))):
        previa = finais[0]
    if previa is not None:
        tipo = "imagem" if previa.suffix.lower() in (".jpg", ".png") else "video"
    youtube = studio_get("publicar", {"episodio": nome}) if pub.get("titulo") and finais else None
    return {
        "nome": nome, "perfil": cfg.get("perfil"), "criado": cfg.get("criado"),
        "titulo": pub.get("titulo") or (cfg.get("estudio") or {}).get("tema") or (t or {}).get("titulo") or nome,
        "trabalho": fila.resumo(t) if t else None,
        "linhas": list(t["linhas"])[-60:] if t else [],
        "etapas": etapas,
        "tem_timeline": bool(tl),
        "youtube": youtube,
        "duracao_video_s": tl.get("duracao") or narr.get("duracao"),
        "mistura": tl.get("mistura"),
        "previa": {"tipo": tipo, "url": _url(nome, previa.relative_to(pasta)) + f"?v={int(previa.stat().st_mtime)}"} if previa else None,
        "thumbnail": _url(nome, capa.relative_to(pasta)) if capa else None,
        "video": _url(nome, finais[0].relative_to(pasta)) if finais else None,
        "arquivos": [{"nome": a.name, "url": _url(nome, a.relative_to(pasta)), "mb": round(a.stat().st_size / 1e6, 1)}
                     for a in sorted((pasta / "saida").glob("*")) if a.is_file()],
    }


def _url(ep: str, rel: Path | str) -> str:
    return f"/arquivo/{ep}/{Path(rel).as_posix()}"


# ------------------------------------------------------------------ Ponte Flow
def _ep_flow(nome: str):
    from .episodio import Episodio
    if not (EPISODIOS / nome / "episodio.json").is_file():
        raise ErroFluxo("Episódio não encontrado.")
    return Episodio(EPISODIOS / nome)


def _sem_dono() -> list[Path]:
    """Arquivos na pasta vigiada sem código de nenhum episódio (precisam de dono escolhido no painel)."""
    from . import ponte_flow
    codigos = ponte_flow.indice_codigos()
    return [p for p in ponte_flow.candidatos_pasta() if not ponte_flow.dono(p.name, codigos)]


def flow_get(nome: str) -> dict:
    from . import ponte_flow
    ep = _ep_flow(nome)
    r = ponte_flow.resumo(ep)
    for c in r["cenas"]:
        c["miniatura"] = _url(nome, c["miniatura"]) if c.get("miniatura") else None
    r["sem_dono"] = [p.name for p in _sem_dono()][:200]
    r["contas"] = [{"id": c["id"], "nome": c["nome"]} for c in ponte_flow.contas()["contas"]]
    r["modelos"] = ponte_flow.MODELOS
    return r


def flow_post(nome: str, acao: str, d: dict, fila: "Fila") -> dict:
    from . import ponte_flow
    ep = _ep_flow(nome)
    if acao == "preparar":
        ponte_flow.preparar(ep, d.get("tipo") or "imagem", d.get("por_paragrafo") or "auto",
                            int(d.get("tamanho") or ponte_flow.TAMANHO_PADRAO), d.get("modelo") or None,
                            d.get("conta") or None, bool(d.get("refazer")))
        return flow_get(nome)
    if acao == "prompt":
        return ponte_flow.editar_prompt(ep, str(d.get("codigo") or ""), d.get("prompt") or "")
    if acao == "lote":
        return ponte_flow.marcar_lote(ep, str(d.get("lote") or ""), d.get("status") or None,
                                      d["conta"] if "conta" in d else "")
    if acao == "instrucao":
        return {"texto": ponte_flow.instrucao(ep, str(d.get("lote") or ""))}
    if acao == "api":
        lote = str(d.get("lote") or "")
        if not re.fullmatch(r"[A-Z0-9]{3,12}-L\d{2}", lote):
            raise ErroFluxo("pacote inválido")
        t = fila.adicionar("flow", ["flow", "api", nome, "--lote", lote], f"Gerar {lote} pela Gemini API", nome)
        return fila.resumo(t)
    if acao == "mover":
        ponte_flow.mover(ep, str(d.get("de") or ""), str(d.get("para") or ""))
        return flow_get(nome)
    if acao == "abrir":
        return ponte_flow.abrir_flow(d.get("conta") or None)
    if acao == "pasta":
        pasta = ponte_flow.garantir_pasta_vigiada()
        if sys.platform == "win32":
            os.startfile(pasta)  # noqa: S606 - só abre a pasta vigiada no Explorer
        return {"pasta": str(pasta)}
    if acao == "importar":  # o que está na pasta vigiada com o código deste episódio, ou os "sem dono"
        codigo = ponte_flow.estado(ep)["codigo"]
        arquivos = ([p for p in ponte_flow.candidatos_pasta() if ponte_flow.dono(p.name, {codigo: nome})]
                    if not d.get("sem_dono") else _sem_dono())
        if not arquivos:
            raise ErroFluxo(f"nenhum arquivo deste episódio na pasta {ponte_flow.pasta_vigiada()}")
        lote = d.get("lote") or None
        if lote and not re.fullmatch(r"[A-Z0-9]{3,12}-L\d{2}", lote):
            raise ErroFluxo("pacote inválido")
        args = ["flow", "importar", nome, *map(str, arquivos), "--mover", *(["--lote", lote] if lote else [])]
        return fila.resumo(fila.adicionar("flow", args, f"Importar do Flow ({len(arquivos)})", nome))
    raise ErroFluxo("ação inválida")


# ------------------------------------------------------------------ revisão de cenas
def _ep_cenas(nome: str, fila: "Fila"):
    ep = _ep_flow(nome)
    if fila and fila.ativo_do_episodio(nome):
        raise ErroFluxo("Aguarde a tarefa ativa deste episódio antes de mexer nas cenas.")
    if not ep.timeline.exists():
        raise ErroFluxo("As cenas aparecem depois da montagem.")
    return ep


def cenas_get(nome: str) -> dict:
    from . import revisao_cenas
    r = revisao_cenas.estado(_ep_flow(nome))
    for c in r["cenas"]:
        c["quadro"] = _url(nome, c["quadro"]) if c.get("quadro") else None
    return r


def cenas_post(nome: str, acao: str, d: dict, fila: "Fila") -> dict:
    from . import revisao_cenas
    ep = _ep_cenas(nome, fila)
    ident = str(d.get("id") or "")
    if acao == "trocar":
        revisao_cenas.trocar(ep, ident, d.get("fonte"), d.get("entrada"))
    elif acao == "ia":
        revisao_cenas.gerar_ia(ep, ident, (d.get("descricao") or "").strip()[:400] or None)
    elif acao == "aprovar":
        revisao_cenas.aprovar(ep)
        t = fila.adicionar("produzir", ["produzir", nome, "--de", "render"], f"Exportar {nome}", nome)
        return {**cenas_get(nome), "trabalho": fila.resumo(t)}
    elif acao == "ativar":
        revisao_cenas.ativar(ep, bool(d.get("ativa", True)))
    else:
        raise ErroFluxo("ação inválida")
    return cenas_get(nome)


class VigiaFlow:
    """Olha a pasta vigiada (e a pasta Downloads, só por arquivos com código de pacote) e enfileira a importação."""
    INTERVALO = 5

    def __init__(self, fila: "Fila"):
        self.fila = fila
        self.tamanhos: dict[str, int] = {}
        self.enfileirados: set[str] = set()
        threading.Thread(target=self._laco, daemon=True).start()

    def _laco(self):
        while True:
            time.sleep(self.INTERVALO)
            try:
                self.verificar()
            except Exception as e:  # a vigia nunca derruba o painel
                print(f"[flow] vigia: {e}", flush=True)
            try:  # Ponte Meta AI: imagens baixadas depois de um pedido vão para a cena ou viram thumbnail
                from . import ponte_meta
                ponte_meta.verificar(ocupado=lambda ep: bool(self.fila.ativo_do_episodio(ep)))
            except Exception as e:  # noqa: BLE001
                print(f"[meta] vigia: {e}", flush=True)

    def verificar(self) -> list[dict]:
        from . import ponte_flow
        codigos = ponte_flow.indice_codigos()
        if not codigos:
            return []
        prontos: dict[str, list[Path]] = {}
        vistos = set()
        for p in ponte_flow.candidatos_pasta([ponte_flow.pasta_vigiada(), Path.home() / "Downloads"]):
            ep = ponte_flow.dono(p.name, codigos)
            if not ep:
                continue
            chave_p = str(p)
            vistos.add(chave_p)
            st = p.stat()
            if self.tamanhos.get(chave_p) != st.st_size or time.time() - st.st_mtime < 5:
                self.tamanhos[chave_p] = st.st_size  # ainda baixando: espera o tamanho parar de mudar
                continue
            if chave_p not in self.enfileirados:
                prontos.setdefault(ep, []).append(p)
        self.tamanhos = {k: v for k, v in self.tamanhos.items() if k in vistos}
        self.enfileirados &= vistos
        criados = []
        for ep, arquivos in prontos.items():
            try:
                t = self.fila.adicionar("flow", ["flow", "importar", ep, *map(str, arquivos), "--mover"],
                                        f"Importar do Flow ({len(arquivos)})", ep)
            except ErroFluxo:
                continue  # o episódio está ocupado: tenta de novo na próxima volta
            self.enfileirados |= {str(a) for a in arquivos}
            print(f"[flow] {len(arquivos)} arquivo(s) de {ep} na fila de importação", flush=True)
            criados.append(t)
        return criados


def _video_de(pasta: Path, nome: str, perfil: str | None) -> Path | None:
    saida = pasta / "saida"
    if not saida.exists():
        return None
    preferido = saida / f"{nome}_{perfil}_horizontal.mp4"
    if preferido.exists():
        return preferido
    mp4s = sorted(saida.glob("*.mp4"), key=lambda p: -p.stat().st_mtime)
    return mp4s[0] if mp4s else None


def status_episodio(pasta: Path, fila: Fila | None) -> tuple[str, str | None]:
    if fila:
        t = fila.ativo_do_episodio(pasta.name)
        if t and t.get("tipo") != "previa":
            return ("produzindo" if t["status"] == "rodando" else "na_fila"), t.get("etapa")
    etapas = (ler_json(pasta / "trabalho" / "producao.json", {}) or {}).get("etapas", {})
    montada = etapas.get("timeline", {})
    if montada.get("status") == "ok" and str(montada.get("quando", "")) > str(etapas.get("render", {}).get("quando", "")):
        from .episodio import Episodio
        from . import revisao_cenas
        ep = Episodio(pasta)
        if revisao_cenas.ativa(ep) and not revisao_cenas.aprovada(ep):
            return "revisar", "timeline"
    if etapas.get("verificar", {}).get("status") == "ok":
        return "pronto", None
    erro = next((k for k, v in etapas.items() if v.get("status") == "erro"), None)
    if erro:
        return "erro", erro
    if fila:
        ultimo = fila.ultimo_do_episodio(pasta.name)
        if ultimo and ultimo.get("tipo") != "previa" and ultimo["status"] == "interrompido":
            return "incompleto", ultimo.get("etapa")
    if etapas:
        return "incompleto", list(etapas)[-1]
    return ("editado" if _video_de(pasta, pasta.name, None) else "vazio"), None


def excluir_episodio(nome: str, fila: Fila) -> dict:
    """Move a produção inteira para uma pasta recuperável, sem apagar arquivos."""
    if not NOME_OK.fullmatch(nome):
        raise ErroFluxo("Nome de episódio inválido.")
    raiz = EPISODIOS.resolve()
    pasta = raiz / nome
    lixeira = raiz / ".lixeira"
    with fila.lock:
        if fila.ativo_do_episodio(nome):
            raise ErroFluxo("Cancele ou aguarde o trabalho ativo antes de excluir o vídeo.")
        if pasta.resolve() != pasta or not (pasta / "episodio.json").is_file():
            raise ErroFluxo("Episódio não encontrado.")
        if lixeira.resolve() != lixeira:
            raise ErroFluxo("A pasta da lixeira é inválida.")
        try:
            lixeira.mkdir(exist_ok=True)
            lote = lixeira / f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}-{secrets.token_hex(6)}"
            lote.mkdir()
            try:
                destino = pasta.rename(lote / nome)
            except OSError:
                lote.rmdir()
                raise
        except OSError as exc:
            raise ErroFluxo("Não foi possível mover o vídeo. Feche os arquivos do episódio e tente novamente.") from exc
    return {"ok": True, "lixeira": str(destino.relative_to(raiz))}


def episodios(fila: Fila | None = None) -> list[dict]:
    out = []
    for cfg_p in EPISODIOS.glob("*/episodio.json"):
        pasta = cfg_p.parent
        try:
            cfg = ler_json(cfg_p)
        except (ErroFluxo, ValueError):
            continue
        pub = ler_json(pasta / "saida" / "publicacao.json", {}) or {}
        rot = ler_json(pasta / "roteiro.json", {}) if (pasta / "roteiro.json").exists() else {}
        titulo = pub.get("titulo") or (rot.get("titulos") or [None])[0] or cfg.get("titulo") or pasta.name
        thumb = pasta / "saida" / "thumbnail_1.jpg"
        if pub.get("thumbnail") and Path(pub["thumbnail"]).exists():
            thumb = Path(pub["thumbnail"])
        quadros = sorted((pasta / "saida").glob("*_quadros.jpg")) if (pasta / "saida").exists() else []
        capa = thumb if thumb.exists() else (quadros[0] if quadros else None)
        video = _video_de(pasta, pasta.name, cfg.get("perfil"))
        status, etapa = status_episodio(pasta, fila)
        mt = max((p.stat().st_mtime for p in (pasta / "trabalho" / "producao.json", cfg_p, video or cfg_p) if p.exists()))
        out.append({"nome": pasta.name, "perfil": cfg.get("perfil"), "titulo": titulo,
                    "tema": (cfg.get("estudio") or {}).get("tema"), "status": status, "etapa": etapa,
                    "capa": _url(pasta.name, capa.relative_to(pasta)) if capa else None,
                    "video": _url(pasta.name, video.relative_to(pasta)) if video else None,
                    "duracao_s": pub.get("duracao_s"), "atualizado": datetime.fromtimestamp(mt).strftime("%Y-%m-%d %H:%M"),
                    "_mt": mt})
    out.sort(key=lambda e: -e.pop("_mt"))
    return out


def detalhe(nome: str, fila: Fila | None = None) -> dict:
    pasta = EPISODIOS / nome
    if not (pasta / "episodio.json").exists():
        raise ErroFluxo(f"episódio não encontrado: {nome}")
    cfg = ler_json(pasta / "episodio.json")
    prod = ler_json(pasta / "trabalho" / "producao.json", {}) or {}
    rot = ler_json(pasta / "roteiro.json", {}) if (pasta / "roteiro.json").exists() else {}
    pub = ler_json(pasta / "saida" / "publicacao.json", {}) if (pasta / "saida" / "publicacao.json").exists() else {}
    saida = pasta / "saida"
    thumbs = sorted(saida.glob("thumbnail_*.jpg")) if saida.exists() else []
    video = _video_de(pasta, nome, cfg.get("perfil"))
    folha = sorted(saida.glob("*_quadros.jpg")) if saida.exists() else []
    status, etapa = status_episodio(pasta, fila)
    t = (fila.ativo_do_episodio(nome) or fila.ultimo_do_episodio(nome)) if fila else None
    if t and t.get("tipo") == "previa":
        t = None
    principal = Path(pub["thumbnail"]).name if pub.get("thumbnail") else (thumbs[0].name if thumbs else None)
    return {
        "nome": nome, "perfil": cfg.get("perfil"), "estudio": cfg.get("estudio") or {}, "status": status, "etapa": etapa,
        "etapas": prod.get("etapas", {}),
        "roteiro": {"titulos": rot.get("titulos") or [], "descricao": rot.get("descricao", ""), "tags": rot.get("tags") or [],
                    "thumbnail": rot.get("thumbnail") or {}, "paragrafos": len(rot.get("paragrafos") or []),
                    "gerado": rot.get("_gerado") or {}},
        "publicacao": pub,
        "arquivos": {"lista": [{"nome":f.name,"bytes":f.stat().st_size,"url":_url(nome,f.relative_to(pasta))} for f in sorted(saida.glob("*")) if f.is_file() and not f.name.startswith(".")],
                     "video": _url(nome, video.relative_to(pasta)) if video else None,
                     "thumbnails": [{"nome": p.name, "url": _url(nome, p.relative_to(pasta)), "principal": p.name == principal}
                                    for p in thumbs],
                     "comparacao": _url(nome, "saida/thumbnails.jpg") if (saida / "thumbnails.jpg").exists() else None,
                     "folha": _url(nome, folha[0].relative_to(pasta)) if folha else None,
                     "publicar_md": _url(nome, "saida/PUBLICAR.md") if (saida / "PUBLICAR.md").exists() else None,
                     "roteiro_txt": _url(nome, "roteiro.txt") if (pasta / "roteiro.txt").exists() else None,
                     "narracao": _url(nome, "narracao.wav") if (pasta / "narracao.wav").exists() else None,
                     "timeline": _url(nome, "timeline.json") if (pasta / "timeline.json").exists() else None,
                     "shorts": [{**s, "url": _url(nome, Path(s["arquivo"]).relative_to(pasta))}
                                for s in pub.get("shorts") or [] if Path(s["arquivo"]).exists()]},
        "trabalho": fila.resumo(t) if t else None,
    }


def escolher(nome: str, titulo: str | None, thumbnail: str | None) -> dict:
    from .publicacao import publicar_md
    pasta = EPISODIOS / nome
    p_json = pasta / "saida" / "publicacao.json"
    if not p_json.exists():
        raise ErroFluxo("o pacote de publicação ainda não existe (rode a etapa publicacao)")
    p = ler_json(p_json)
    if titulo:
        todos = [p["titulo"], *p.get("titulos_alternativos", [])]
        if titulo not in todos:
            raise ErroFluxo("título fora das opções geradas")
        p["titulo"], p["titulos_alternativos"] = titulo, [t for t in todos if t != titulo]
    if thumbnail:
        alvo = pasta / "saida" / Path(thumbnail).name
        if not alvo.exists() or not alvo.name.startswith("thumbnail_"):
            raise ErroFluxo("thumbnail inválida")
        p["thumbnail"] = str(alvo)
    gravar_json(p_json, p)
    (pasta / "saida" / "PUBLICAR.md").write_text(publicar_md(p), encoding="utf-8")
    return p


def configuracao() -> dict:
    from .adaptadores_diretor import codex_login_status
    from .config import ENV, chave, recarregar_env
    from .roteirista import claude_code_cli, ollama_modelos
    from .narrador import PASTA_PIPER
    from . import biblioteca, imagens_ia
    recarregar_env()  # o usuário pode ter acabado de editar o .env
    libs = biblioteca.listar()
    return {
        "downloads": str(Path.home() / "Downloads"),
        "chaves": {k: bool(chave(k)) for k in ("ANTHROPIC_API_KEY", "PEXELS_API_KEY", "PIXABAY_API_KEY", "ELEVENLABS_API_KEY",
                                               "CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN")},
        "ia_imagens": imagens_ia.disponivel(),
        "ia_aviso": imagens_ia.problema_chaves(),
        "ia_uso": imagens_ia.resumo_uso(),
        "env_existe": ENV.exists(),
        "codex_status": codex_login_status(),
        "claude_code": bool(claude_code_cli()),
        "claude_code_aninhado": bool(os.environ.get("CLAUDECODE")),  # painel aberto de dentro do Claude Code
        "ollama": ollama_modelos(),
        "vozes_piper": sorted(p.stem for p in PASTA_PIPER.glob("*.onnx")) if PASTA_PIPER.exists() else [],
        "bibliotecas": libs,
        "acervo_videos": sum(l["arquivos"] for l in libs if l["tipo"] == "video"),
        "trilhas": sum(l["arquivos"] for l in libs if l["tipo"] == "musica"),
    }


def abrir_env() -> str:
    from .config import ENV
    if not ENV.exists():
        exemplo = RAIZ / ".env.exemplo"
        ENV.write_text(exemplo.read_text(encoding="utf-8") if exemplo.exists() else "", encoding="utf-8")
    subprocess.Popen(["notepad.exe", str(ENV)] if os.name == "nt" else ["xdg-open", str(ENV)])
    return str(ENV)


def abrir_pasta(nome: str) -> str:
    pasta = EPISODIOS / nome
    alvo = pasta / "saida" if (pasta / "saida").exists() else pasta
    if os.name == "nt":
        os.startfile(alvo)  # noqa: S606 — abre o Explorer na pasta do próprio episódio
    return str(alvo)


def intervalo(cabecalho: str | None, tamanho: int) -> tuple[int, int] | None:
    """'bytes=100-199' -> (100, 199). None = arquivo inteiro. Inválido -> ValueError."""
    if not cabecalho:
        return None
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", cabecalho.strip())
    if not m or (not m.group(1) and not m.group(2)):
        raise ValueError(cabecalho)
    if m.group(1):
        a = int(m.group(1))
        b = int(m.group(2)) if m.group(2) else tamanho - 1
    else:  # sufixo: os últimos N bytes
        a, b = max(0, tamanho - int(m.group(2))), tamanho - 1
    b = min(b, tamanho - 1)
    if a > b or a >= tamanho:
        raise ValueError(cabecalho)
    return a, b


def caminho_seguro(base: Path, rel: str) -> Path:
    alvo = (base / unquote(rel)).resolve()
    if base.resolve() not in alvo.parents and alvo != base.resolve():
        raise ErroFluxo("caminho fora da pasta permitida")
    return alvo


# ------------------------------------------------------------------ HTTP
class Painel(BaseHTTPRequestHandler):
    server_version = "fv-painel/1.0"
    fila: Fila = None  # definido em servir()
    token: str = ""
    porta: int = 0

    def log_message(self, *_):  # silencioso (o log útil é o dos trabalhos)
        pass

    # ---- utilidades
    def _host_ok(self) -> bool:
        h = (self.headers.get("Host") or "").lower()
        return h in (f"127.0.0.1:{self.porta}", f"localhost:{self.porta}")

    def _json(self, dados, codigo: int = 200):
        corpo = json.dumps(dados, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corpo)

    def _erro(self, codigo: int, msg: str):
        self._json({"erro": msg}, codigo)

    def _importar_narracao(self, nome: str) -> dict:
        """Grava a narração enviada pelo painel como narracao.wav (48 kHz mono), guardando a anterior.
        Sem trabalho/narracao.json, o fv trata o áudio como seu e nunca o sobrescreve sem --forcar."""
        from .util import duracao, exigir, rodar
        pasta = EPISODIOS / nome
        if not (pasta / "episodio.json").is_file():
            raise ErroFluxo("Episódio não encontrado.")
        tipo = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if not tipo.startswith("audio/"):
            raise ErroFluxo("Envie um arquivo de áudio (WAV ou MP3).")
        n = int(self.headers.get("Content-Length") or 0)
        if not 0 < n <= 500 * 1024 * 1024:
            raise ErroFluxo("O áudio precisa ter entre 1 byte e 500 MB.")
        ext = ".mp3" if "mpeg" in tipo or "mp3" in tipo else ".m4a" if "mp4" in tipo or "m4a" in tipo else ".wav"
        trabalho = pasta / "trabalho"
        trabalho.mkdir(exist_ok=True)
        bruto = trabalho / f"narracao_importada{ext}"
        resta = n
        with open(bruto, "wb") as f:
            while resta > 0:
                bloco = self.rfile.read(min(1 << 20, resta))
                if not bloco:
                    raise ErroFluxo("O envio do áudio foi interrompido.")
                f.write(bloco)
                resta -= len(bloco)
        novo = trabalho / "narracao_importada_48k.wav"
        try:
            rodar([exigir("ffmpeg"), "-y", "-v", "error", "-i", bruto, "-ac", "1", "-ar", "48000", "-c:a", "pcm_s16le", novo])
        except ErroFluxo as e:
            raise ErroFluxo("Não consegui ler esse áudio. Confira se o arquivo abre num player.") from e
        destino = pasta / "narracao.wav"
        if destino.exists():
            destino.replace(trabalho / "narracao.anterior.wav")
        novo.replace(destino)
        (trabalho / "narracao.json").unlink(missing_ok=True)
        return {"ok": True, "arquivo": "narracao.wav", "duracao_s": round(duracao(destino), 2),
                "proximo": "Rode de novo a partir de Análise para montar o vídeo com este áudio."}

    def _corpo(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if n > 1_000_000:
            raise ErroFluxo("pedido grande demais")
        dados = json.loads(self.rfile.read(n).decode("utf-8") or "{}") if n else {}
        if not isinstance(dados, dict):
            raise ErroFluxo("O pedido precisa ser um objeto JSON.")
        return dados

    def _importar_trilha(self):
        from . import trilhas
        n = int(self.headers.get("Content-Length") or 0)
        if not 0 < n <= trilhas.LIMITE_BYTES:
            raise ErroFluxo("Envie um arquivo de áudio de até 100 MB.")
        cab = self.headers.get("X-Studio-Trilha-Meta") or ""
        if not cab or len(cab) > 8192:
            raise ErroFluxo("Informe os dados de origem e licença da música.")
        meta = json.loads(base64.b64decode(cab, validate=True).decode("utf-8"))
        if not isinstance(meta, dict):
            raise ErroFluxo("Metadados da música inválidos.")
        self.connection.settimeout(30)
        with tempfile.TemporaryDirectory(prefix="studio-trilha-") as temporario:
            entrada = Path(temporario) / "entrada"
            with entrada.open("wb") as f:
                while n:
                    bloco = self.rfile.read(min(n, 1 << 20))
                    if not bloco:
                        raise ErroFluxo("O envio da trilha foi interrompido.")
                    f.write(bloco)
                    n -= len(bloco)
            return trilhas.importar(entrada, meta)

    def _arquivo(self, alvo: Path, cache: bool = False):
        if not alvo.exists() or not alvo.is_file():
            return self._erro(404, "arquivo não encontrado")
        tamanho = alvo.stat().st_size
        try:
            faixa = intervalo(self.headers.get("Range"), tamanho)
        except ValueError:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{tamanho}")
            self.end_headers()
            return
        a, b = faixa or (0, tamanho - 1)
        self.send_response(206 if faixa else 200)
        self.send_header("Content-Type", TIPOS.get(alvo.suffix.lower()) or mimetypes.guess_type(alvo.name)[0]
                         or "application/octet-stream")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(b - a + 1 if tamanho else 0))
        if faixa:
            self.send_header("Content-Range", f"bytes {a}-{b}/{tamanho}")
        self.send_header("Cache-Control", "max-age=3600" if cache else "no-cache")
        self.end_headers()
        if self.command == "HEAD" or not tamanho:
            return
        try:
            with open(alvo, "rb") as f:
                f.seek(a)
                resta = b - a + 1
                while resta > 0:
                    bloco = f.read(min(1 << 20, resta))
                    if not bloco:
                        break
                    self.wfile.write(bloco)
                    resta -= len(bloco)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass  # o navegador cancela pedaços de vídeo o tempo todo ao avançar/voltar

    # ---- GET
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if not self._host_ok():
            return self._erro(403, "host não permitido")
        u = urlparse(self.path)
        partes = [p for p in u.path.split("/") if p]
        try:
            if not partes:
                html = (PASTA_WEB / "index.html").read_text(encoding="utf-8").replace("{{TOKEN}}", self.token)
                corpo = html.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(corpo)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                return self.wfile.write(corpo)
            if partes[0] == "estatico" and len(partes) == 2:
                return self._arquivo(caminho_seguro(PASTA_WEB, partes[1]))
            if partes[0] == "arquivo" and len(partes) >= 3 and NOME_OK.match(partes[1]):
                return self._arquivo(caminho_seguro(EPISODIOS / partes[1], "/".join(partes[2:])))
            if partes[0] != "api":
                return self._erro(404, "não encontrado")
            rota = partes[1:]
            if len(rota) == 2 and rota[0] == "lote":
                from .lote import estado
                try:
                    return self._json(estado(rota[1]))
                except (ValueError, FileNotFoundError) as e:
                    return self._erro(400, str(e))
            if len(rota) == 3 and rota[0] == "catalogo":
                from .lote import destino
                try:
                    pasta = destino(rota[1], unquote(rota[2]))
                    return self._json(ler_json(pasta / "trabalho/catalogo.json", {"itens": []}))
                except ValueError as e:
                    return self._erro(400, str(e))
            if rota == ["habilidades"]:
                from .habilidades import catalogo
                return self._json({"items":catalogo()})
            if rota == ["estilos"]:
                from .estilos_video import PRESETS
                return self._json({"items":[{"id":k,**v} for k,v in PRESETS.items()]})
            if rota == ["painel-local"]:
                return self._json({"studio_os": True, "pasta": str(RAIZ)})
            if len(rota) == 2 and rota[0] == "abertura" and NOME_OK.fullmatch(rota[1]):
                from .abertura_editorial import estado
                return self._json(estado(self._episodio_abertura(rota[1])))
            if len(rota) == 2 and rota[0] == "edicao" and NOME_OK.fullmatch(rota[1]):
                from . import edicao
                return self._json(edicao.get(rota[1]))
            if len(rota) == 4 and rota[0] == "edicao" and rota[2] == "fonte" and NOME_OK.fullmatch(rota[1]):
                from . import edicao
                return self._arquivo(edicao.arquivo_fonte(rota[1], unquote(rota[3])))
            if rota == ["trilhas"]:
                from . import trilhas
                params = {k: vs[-1] for k, vs in parse_qs(u.query).items()}
                return self._json(trilhas.get(params))
            if len(rota) == 3 and rota[:2] == ["trilhas", "previa"]:
                from . import trilhas
                return self._arquivo(trilhas.previa(unquote(rota[2])))
            if len(rota) == 2 and rota[0] == "studio":
                params = {key: valores[-1] for key, valores in parse_qs(u.query).items()}
                dados = studio_get(rota[1], params)
                if rota[1] == "eventos" and isinstance(dados, dict):
                    recentes = [self.fila.resumo(t) for t in list(self.fila.trabalhos)[-15:]][::-1]
                    dados["items"] = (dados.get("items") or []) + [
                        {"criado": t["fim"] or t["inicio"] or t["criado"],
                         "mensagem": f"{t['titulo']} · {t.get('etapa') or t['tipo']} · {t['status']}"}
                        for t in recentes
                    ]
                    dados["items"].sort(key=lambda t: str(t.get("criado") or t.get("data") or ""), reverse=True)
                return self._json(dados)
            if len(rota) == 2 and rota[0] == "acompanhar" and NOME_OK.match(rota[1]):
                if not (EPISODIOS / rota[1] / "episodio.json").is_file() and not self.fila.ultimo_do_episodio(rota[1]):
                    return self._erro(404, "episódio não encontrado")
                return self._json(acompanhar(rota[1], self.fila))
            if len(rota) == 2 and rota[0] == "flow" and NOME_OK.match(rota[1]):
                return self._json(flow_get(rota[1]))
            if len(rota) == 2 and rota[0] == "cenas" and NOME_OK.match(rota[1]):
                return self._json(cenas_get(rota[1]))
            if len(rota) == 2 and rota[0] == "meta" and NOME_OK.match(rota[1]):
                from . import ponte_meta
                ponte_meta.episodio_valido(rota[1])
                return self._json({"pendentes": ponte_meta.pendentes(rota[1]), "recentes": ponte_meta.recentes(rota[1]),
                                   "url": ponte_meta.META_URL})
            if len(rota) == 3 and rota[0] == "cenas" and rota[2] == "alternativas" and NOME_OK.match(rota[1]):
                from . import revisao_cenas
                ep = _ep_flow(rota[1])
                ident = (parse_qs(u.query).get("id") or [""])[-1]
                alts = revisao_cenas.alternativas(ep, ident)
                for a in alts:
                    a["quadro"] = _url(rota[1], a["quadro"]) if a.get("quadro") else None
                return self._json({"itens": alts})
            if rota == ["flow-contas"]:
                from . import ponte_flow
                return self._json(ponte_flow.resumo_cotas())
            if rota == ["gemini"]:
                from . import imagens_gemini
                return self._json(imagens_gemini.resumo())
            if rota == ["estado"]:
                trabalhos = [self.fila.resumo(t) for t in self.fila.trabalhos[-30:]]
                return self._json({"ocupado": self.fila.ocupado(), "trabalhos": trabalhos})
            if rota == ["canais"]:
                return self._json(canais())
            if len(rota) == 3 and rota[0] == "canal" and rota[2] == "relatorio" and NOME_OK.match(rota[1]):
                p = PERFIS / "estilos" / f"{rota[1]}.md"
                return self._json({"markdown": p.read_text(encoding="utf-8") if p.exists() else ""})
            if rota == ["episodios"]:
                return self._json(episodios(self.fila))
            if len(rota) == 2 and rota[0] == "episodio" and NOME_OK.match(rota[1]):
                return self._json(detalhe(rota[1], self.fila))
            if len(rota) == 3 and rota[0] == "episodio" and rota[2] == "imagens" and NOME_OK.match(rota[1]):
                from .episodio import Episodio
                from .imagens_usuario import listar
                return self._json(listar(Episodio.abrir(rota[1])))
            if len(rota) == 2 and rota[0] == "trabalho":
                t = self.fila.obter(rota[1])
                if not t:
                    return self._erro(404, "trabalho não encontrado")
                desde = int((parse_qs(u.query).get("desde") or ["0"])[0])
                linhas = list(t["linhas"])
                inicio_buffer = t["n"] - len(linhas)
                novas = linhas[max(0, desde - inicio_buffer):]
                return self._json({**self.fila.resumo(t), "linhas": novas, "n": t["n"]})
            if rota == ["config"]:
                return self._json(configuracao())
            return self._erro(404, "rota não encontrada")
        except ErroFluxo as e:
            return self._erro(400, str(e))

    def do_PUT(self):
        if not self._host_ok() or not secrets.compare_digest(self.headers.get("X-FV-Token") or "", self.token):
            return self._erro(403, "Acesso local inválido.")
        u = urlparse(self.path)
        rota = u.path.strip("/").split("/")
        if len(rota) != 4 or rota[:2] != ["api", "lote"] or rota[3] != "arquivo":
            return self._erro(404, "rota não encontrada")
        from .lote import CHUNK, parte
        try:
            params = parse_qs(u.query)
            n = int(self.headers.get("Content-Length", 0))
            if not 0 < n <= CHUNK:
                raise ValueError("Parte excede o limite de 8 MB.")
            indice, offset = (int(params[k][0]) for k in ("indice", "offset"))
            bloco = self.rfile.read(n)
            if len(bloco) != n:
                raise ValueError("Envio interrompido.")
            return self._json(parte(rota[2], indice, offset, bloco))
        except (ValueError, KeyError, OSError) as e:
            return self._erro(400, str(e))

    # ---- POST
    def do_POST(self):
        if not self._host_ok():
            return self._erro(403, "host não permitido")
        if not secrets.compare_digest(self.headers.get("X-FV-Token") or "", self.token):
            return self._erro(403, "token inválido (recarregue a página)")
        rota = [p for p in urlparse(self.path).path.split("/") if p][1:]
        if rota == ["roteiro-docx"]:
            from .producao_guiada import texto_docx
            try:
                n=int(self.headers.get("Content-Length", 0))
                if not 0 < n <= 8*1024*1024: raise ErroFluxo("Limite de 8 MB para roteiro.")
                return self._json({"texto":texto_docx(self.rfile.read(n))})
            except (ErroFluxo,ValueError) as e:
                return self._erro(400,str(e))
        if rota == ["trilhas", "importar"]:
            try:
                return self._json(self._importar_trilha())
            except (ErroFluxo, ValueError, OSError) as e:
                return self._erro(400, str(e))
        if len(rota) == 3 and rota[0] == "canal" and rota[2] in ("capa", "avatar") and NOME_OK.match(rota[1]):
            try:  # corpo é a própria imagem
                from .canal_visual import salvar_upload
                tipo_img = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                n = int(self.headers.get("Content-Length") or 0)
                if not tipo_img.startswith("image/") or not 0 < n <= 15 * 1024 * 1024:
                    raise ErroFluxo("envie uma imagem (JPG, PNG ou WebP) de até 15 MB")
                return self._json({"url": salvar_upload(rota[1], rota[2], self.rfile.read(n))})
            except ErroFluxo as e:
                return self._erro(400, str(e))
        if len(rota) == 3 and rota[0] == "episodio" and rota[2] in ("imagens", "imagens-remover") and NOME_OK.match(rota[1]):
            try:  # imagens do usuário: o corpo do envio é a própria imagem
                from urllib.parse import unquote as _unq
                from .episodio import Episodio
                from . import imagens_usuario
                ep = Episodio.abrir(rota[1])
                n = int(self.headers.get("Content-Length") or 0)
                if rota[2] == "imagens-remover":
                    d = json.loads(self.rfile.read(n).decode("utf-8") or "{}") if 0 < n <= 10000 else {}
                    return self._json(imagens_usuario.remover(ep, str(d.get("id") or "")))
                tipo_img = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                if not tipo_img.startswith("image/") or not 0 < n <= imagens_usuario.LIMITE_MB * 1024 * 1024:
                    raise ErroFluxo(f"envie uma imagem (JPG, PNG ou WebP) de até {imagens_usuario.LIMITE_MB} MB")
                par = (self.headers.get("X-Paragrafo") or "").strip()
                item = imagens_usuario.importar(ep, self.rfile.read(n), _unq(self.headers.get("X-Nome-Arquivo") or ""),
                                                int(par) if par.isdigit() else None)
                return self._json(item)
            except (ErroFluxo, ValueError) as e:
                return self._erro(400, str(e))
        if len(rota) == 3 and rota[0] == "cenas" and rota[2] == "imagem" and NOME_OK.match(rota[1]):
            try:  # revisão de cenas: o corpo é a imagem que vai para a cena X-Cena
                from urllib.parse import unquote as _unq
                from . import revisao_cenas
                ep = _ep_cenas(rota[1], self.fila)
                n = int(self.headers.get("Content-Length") or 0)
                tipo_img = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                if not tipo_img.startswith("image/") or not 0 < n <= revisao_cenas.LIMITE_IMAGEM_MB * 1024 * 1024:
                    raise ErroFluxo(f"envie uma imagem (JPG, PNG ou WebP) de até {revisao_cenas.LIMITE_IMAGEM_MB} MB")
                revisao_cenas.usar_imagem(ep, str(self.headers.get("X-Cena") or ""), self.rfile.read(n),
                                          _unq(self.headers.get("X-Nome-Arquivo") or ""))
                return self._json(cenas_get(rota[1]))
            except (ErroFluxo, ValueError) as e:
                return self._erro(400, str(e))
        if len(rota) == 3 and rota[0] == "episodio" and rota[2] == "narracao-arquivo" and NOME_OK.match(rota[1]):
            try:  # corpo é o próprio arquivo de áudio (pode ter dezenas de MB), não JSON
                return self._json(self._importar_narracao(rota[1]))
            except ErroFluxo as e:
                return self._erro(400, str(e))
        try:
            if rota == ["lote"] or len(rota) == 3 and rota[0] == "lote" and rota[2] == "concluir":
                from . import lote
                try:
                    if rota == ["lote"]:
                        n = int(self.headers.get("Content-Length", 0))
                        if not 0 < n <= 1024 * 1024:
                            raise ValueError("Lista de arquivos excede o limite.")
                        return self._json(lote.criar(json.loads(self.rfile.read(n))))
                    return self._json(lote.concluir(rota[1]))
                except (TypeError, ValueError, OSError) as e:
                    return self._erro(400, str(e))
            d = self._corpo()
            if len(rota) == 2 and rota[0] == "abertura" and NOME_OK.fullmatch(rota[1]):
                with self.fila.lock:
                    return self._json(self._abertura(rota[1], d))
            if rota == ["reservar"]:
                from .producao_guiada import reservar
                return self._json(reservar(d))
            if len(rota)==3 and rota[0]=="canal" and rota[2]=="estilo":
                from .producao_guiada import salvar_estilo
                return self._json({"estilo_video":salvar_estilo(rota[1],d)})
            if rota == ["trilhas"]:
                from . import trilhas
                if d.get("acao") != "aplicar":
                    return self._json(trilhas.post(d))
                nome = str(d.get("episodio") or "")
                with self.fila.lock:
                    if self.fila.ativo_do_episodio(nome):
                        raise ErroFluxo("Aguarde a tarefa ativa antes de trocar a trilha.")
                    resultado = trilhas.post(d)
                    if resultado.get("reexportar"):
                        resultado["trabalho"] = self._enfileirar_reexportacao(
                            nome, ["produzir", nome, "--de", "render", "--reexportar"], f"Reexportar com a trilha · {nome}")
                    return self._json(resultado)
            if len(rota) == 3 and rota[0] == "edicao" and NOME_OK.fullmatch(rota[1]):
                from . import edicao
                nome = rota[1]
                if rota[2] == "rascunho":
                    return self._json(edicao.salvar_rascunho(nome, d))
                if rota[2] == "previa":
                    with self.fila.lock:
                        if self.fila.ativo_do_episodio(nome):
                            raise ErroFluxo("Aguarde a tarefa ativa deste episódio para gerar uma prévia.")
                        def enfileirar_previa(args):
                            tarefa = self.fila.adicionar("previa", args, f"Prévia de revisão · {nome}", nome)
                            return self.fila.resumo(tarefa)
                        return self._json(edicao.enfileirar_previa(nome, d, enfileirar_previa))
                if rota[2] == "aplicar":
                    with self.fila.lock:
                        if self.fila.ativo_do_episodio(nome):
                            raise ErroFluxo("Aguarde a tarefa ativa antes de aplicar o rascunho.")
                        def enfileirar(args):
                            return self._enfileirar_reexportacao(nome, args, f"Renderizar edição · {nome}")
                        return self._json(edicao.aplicar(nome, d, enfileirar))
            if len(rota) == 2 and rota[0] == "studio":
                if rota[1] == "qualidade":
                    from .studio_qualidade import previsao
                    return self._json(previsao(d))
                if rota[1] == "mover":
                    cmd = comando_transicao(d)
                    t = self.fila.adicionar("produzir", cmd, f"Avançar {cmd[1]}", cmd[1])
                    return self._json(self.fila.resumo(t))
                dados = studio_post(rota[1], d)
                if rota[1] == "automacoes" and isinstance(dados, dict):
                    args = dados.get("comando") or dados.get("args")
                    if isinstance(args, list) and len(args) > 1 and args[0] in ("produzir", "pesquisar"):
                        item = dados.get("item") or {}
                        episodio = item.get("episodio") or dados.get("episodio")
                        t = self.fila.adicionar("automacao", args, f"Automação · {episodio}", episodio, item)
                        return self._json({**dados, "trabalho": self.fila.resumo(t)})
                if rota[1] == "midia" and isinstance(dados, dict) and dados.get("comando"):
                    args = dados["comando"]
                    nome = d.get("episodio")
                    if args[0] == "trocar" and nome and NOME_OK.fullmatch(nome):
                        from .abertura_editorial import ativa

                        com_aprovacao = ativa(self._episodio_abertura(nome))
                        with self.fila.lock:
                            t = self.fila.adicionar("midia", args, f"Trocar mídia · {nome}", nome)
                            if com_aprovacao:
                                r = self.fila.adicionar("abertura", ["abertura", nome, "--preparar"],
                                                        f"Preparar abertura · {nome}", nome, depende_de=t["id"])
                            else:
                                r = self.fila.adicionar("produzir", ["produzir", nome, "--de", "render"],
                                                        f"Renderizar {nome}", nome, depende_de=t["id"])
                        return self._json({**dados, "trabalho": self.fila.resumo(t), "render": self.fila.resumo(r)})
                return self._json(dados)
            if rota == ["produzir"]:
                return self._json(self._produzir(d))
            if rota == ["colar-chat"]:
                from .colar_chat import separar
                return self._json(separar(d.get("texto") or ""))
            if rota == ["produzir-lote"]:
                return self._json(self._produzir_lote(d))
            if len(rota) == 3 and rota[0] == "canal" and NOME_OK.match(rota[1]) and rota[2] == "mistura":
                return self._json({"mistura": salvar_mistura_canal(rota[1], d)})
            if len(rota) == 3 and rota[0] == "canal" and NOME_OK.match(rota[1]) and rota[2] in ("visual-auto", "visual-remover"):
                from . import canal_visual
                if rota[2] == "visual-auto":
                    return self._json(canal_visual.gerar_automatico(rota[1], bool(d.get("capa", True)),
                                                                    bool(d.get("avatar", True)), d.get("nome")))
                canal_visual.remover(rota[1], d.get("tipo", ""))
                return self._json({"ok": True})
            if len(rota) == 3 and rota[0] == "episodio" and NOME_OK.match(rota[1]):
                nome, acao = rota[1], rota[2]
                if acao == "excluir":
                    return self._json(excluir_episodio(nome, self.fila))
                if acao == "mistura":  # % de imagens só deste vídeo; refaz a partir da mídia
                    if not (EPISODIOS / nome / "episodio.json").is_file():
                        raise ErroFluxo("Episódio não encontrado.")
                    m = validar_mistura(d)
                    args = ["produzir", nome, "--de", "midia", "--imagens-pct",
                            "auto" if m["imagens_pct"] is None else str(m["imagens_pct"]), "--origem-imagens", m["origem_imagens"]]
                    opcoes = self._opcoes_reset({**m, "episodio": nome, "apos_reset": d.get("apos_reset")})
                    t = self.fila.adicionar("produzir", args, f"Mistura {nome}", nome, **opcoes)
                    return self._json({**self.fila.resumo(t), "mistura": m})
                if acao == "retomar":
                    if not (EPISODIOS / nome / "episodio.json").is_file():
                        raise ErroFluxo("Episódio não encontrado.")
                    args = ["produzir", nome]
                    from .estudio import ETAPAS
                    for campo in ("de", "ate"):
                        if d.get(campo):
                            if d[campo] not in ETAPAS:
                                raise ErroFluxo("Etapa inválida.")
                            args += [f"--{campo}", d[campo]]
                    voz = d.get("voz")
                    if voz in ("piper", "windows", "elevenlabs"):
                        args += ["--voz", voz]
                    from .roteirista import PROVEDORES_LLM
                    if d.get("llm") in PROVEDORES_LLM:
                        args += ["--llm", d["llm"]]
                    if d.get("de") and d.get("ate") and ETAPAS.index(d["de"]) > ETAPAS.index(d["ate"]):
                        raise ErroFluxo("A etapa final deve vir depois da inicial.")
                    for e in d.get("refazer") or []:
                        if e not in ETAPAS:
                            raise ErroFluxo("Etapa inválida.")
                        args += ["--refazer", e]
                    t = self.fila.adicionar("produzir", args, f"Retomar {nome}", nome)
                    return self._json(self.fila.resumo(t))
                if acao == "escolher":
                    return self._json(escolher(nome, d.get("titulo"), d.get("thumbnail")))
                if acao == "abrir":
                    return self._json({"pasta": abrir_pasta(nome)})
            if len(rota) == 3 and rota[0] == "flow" and NOME_OK.match(rota[1]):
                return self._json(flow_post(rota[1], rota[2], d, self.fila))
            if len(rota) == 3 and rota[0] == "cenas" and NOME_OK.match(rota[1]):
                return self._json(cenas_post(rota[1], rota[2], d, self.fila))
            if len(rota) == 3 and rota[0] == "meta" and NOME_OK.match(rota[1]):
                from . import ponte_meta
                ep = ponte_meta.episodio_valido(rota[1])
                if rota[2] == "pedir":
                    return self._json(ponte_meta.pedir(ep, str(d.get("alvo") or ""), d.get("cena") or None,
                                                       (d.get("texto") or "").strip()[:80] or None,
                                                       (d.get("descricao") or "").strip()[:400] or None))
                if rota[2] == "cancelar":
                    return self._json(ponte_meta.cancelar(str(d.get("id") or "")))
                raise ErroFluxo("ação inválida")
            if rota == ["flow-contas"]:
                from . import ponte_flow
                if d.get("acao") == "remover":
                    return self._json(ponte_flow.remover_conta(str(d.get("id") or "")))
                if d.get("acao") == "abrir":
                    return self._json(ponte_flow.abrir_flow(d.get("id") or None))
                return self._json(ponte_flow.salvar_conta(d))
            if rota == ["canal"]:
                nome = (d.get("nome") or "").strip().lower().replace(" ", "-")
                refs = [r.strip() for r in d.get("referencias") or [] if r.strip()]
                if not NOME_OK.match(nome) or not 1 <= len(refs) <= 5:
                    raise ErroFluxo("nome do canal (letras, números, - e _) e de 1 a 5 links de referência")
                args = ["canal", nome, *sum((["--referencia", r] for r in refs), [])]
                for campo in ("nicho", "publico", "idioma"):
                    if d.get(campo):
                        args += [f"--{campo}", d[campo]]
                args += ["--minutos", str(d.get("minutos") or 8)]
                if d.get("forcar"):
                    args.append("--forcar")
                return self._json(self.fila.resumo(self.fila.adicionar("canal", args, f"Canal {nome}")))
            if rota == ["acervo", "importar"]:
                if not d.get("pasta"):
                    raise ErroFluxo("informe a pasta onde estão os arquivos baixados")
                args = ["acervo", "importar", d["pasta"], "--origem", d.get("origem") or "mixkit"]
                args += ["--restrito"] if d.get("restrito") else []
                args += ["--mover"] if d.get("mover") else []
                args += ["--todos"] if d.get("todos") else []
                return self._json(self.fila.resumo(self.fila.adicionar("acervo", args, "Importar para o acervo")))
            if rota == ["acervo", "indexar"]:
                return self._json(self.fila.resumo(self.fila.adicionar("acervo", ["acervo", "indexar"], "Indexar acervo")))
            if len(rota) == 3 and rota[0] == "trabalho" and rota[2] == "cancelar":
                return self._json({"cancelado": self.fila.cancelar(rota[1])})
            if rota == ["config", "abrir-env"]:
                return self._json({"arquivo": abrir_env()})
            return self._erro(404, "rota não encontrada")
        except (ErroFluxo, ValueError, json.JSONDecodeError) as e:
            return self._erro(400, str(e))

    @staticmethod
    def _episodio_abertura(nome):
        from .episodio import Episodio

        pasta = EPISODIOS / nome
        if not (pasta / "episodio.json").is_file():
            raise ErroFluxo("Episódio não encontrado.")
        return Episodio(pasta)

    def _enfileirar_reexportacao(self, nome, args, titulo):
        from .abertura_editorial import estado

        abertura = estado(self._episodio_abertura(nome))
        if abertura["ativa"] and abertura["estado"] != "aprovada":
            trabalho = self.fila.adicionar("abertura", ["abertura", nome, "--preparar"], f"Preparar abertura · {nome}", nome)
        else:
            trabalho = self.fila.adicionar("produzir", args, titulo, nome)
        return self.fila.resumo(trabalho)

    def _abertura(self, nome, dados):
        from . import abertura_editorial

        ep = self._episodio_abertura(nome)
        if self.fila.ativo_do_episodio(nome):
            raise ErroFluxo("Aguarde a tarefa ativa deste episódio.")
        if dados.get("acao") == "preparar":
            if not abertura_editorial.ativa(ep) or not ep.timeline.is_file():
                raise ErroFluxo("Monte a timeline antes de preparar a abertura.")
            trabalho = self.fila.adicionar("abertura", ["abertura", nome, "--preparar"], f"Preparar abertura · {nome}", nome)
            return {"trabalho": self.fila.resumo(trabalho)}
        if dados.get("acao") == "aprovar":
            def continuar():
                tarefa = self.fila.adicionar("produzir", ["produzir", nome, "--de", "render"], f"Finalizar · {nome}", nome)
                return self.fila.resumo(tarefa)
            return abertura_editorial.aprovar(ep, dados, continuar)
        raise ErroFluxo("Ação de abertura inválida.")

    @staticmethod
    def _opcoes_reset(dados: dict) -> dict:
        if dados.get("apos_reset") is not True:
            return {}
        from .studio_qualidade import previsao
        sugerido = previsao(dados).get("sugerido_em")
        if not sugerido:
            raise ErroFluxo("A cota atual já cobre a previsão. Use Produzir para iniciar agora.")
        return {"iniciar_em": datetime.fromisoformat(sugerido)}

    def _produzir_lote(self, d: dict) -> dict:
        """Várias produções de uma vez: cada item herda as opções comuns; uma falha não impede as outras."""
        itens = d.get("itens")
        if not isinstance(itens, list) or not itens:
            raise ErroFluxo("envie ao menos um item no lote")
        if len(itens) > LIMITE_LOTE:
            raise ErroFluxo(f"o lote aceita até {LIMITE_LOTE} produções por vez")
        comum = d.get("comum") if isinstance(d.get("comum"), dict) else {}
        criados, erros = [], []
        for i, item in enumerate(itens, 1):
            if not isinstance(item, dict):
                erros.append({"item": i, "erro": "item inválido"})
                continue
            pedido = {**comum, **{k: v for k, v in item.items() if v not in (None, "")}}
            pedido.pop("nome", None)
            pedido.pop("reserva", None)
            try:
                r = self._produzir(pedido)
                criados.append({"item": i, "episodio": r["episodio"], "id": r["id"], "titulo": r.get("titulo"),
                                "iniciar_em": r.get("iniciar_em")})
            except ErroFluxo as e:
                erros.append({"item": i, "erro": str(e)})
        return {"criados": criados, "erros": erros}

    def _produzir(self, d: dict) -> dict:
        from .estudio import ETAPAS, _nome_livre
        canal = (d.get("canal") or "").strip()
        tema = (d.get("tema") or "").strip()
        ref = (d.get("referencia") or "").strip()
        roteiro = (d.get("roteiro") or "").strip()
        if not NOME_OK.match(canal) or not (PERFIS / f"{canal}.json").exists():
            raise ErroFluxo("escolha um canal")
        if not tema and not ref and not roteiro:
            raise ErroFluxo("escreva o tema, cole o seu roteiro ou um vídeo de referência")
        if roteiro and len([b for b in re.split(r"\n\s*\n", roteiro) if b.strip()]) < 3:
            raise ErroFluxo("o roteiro precisa de pelo menos 3 parágrafos, separados por uma linha em branco")
        if roteiro and not tema:
            tema = " ".join(roteiro.split()[:12])
        if ref and not re.match(r"^https?://(www\.|m\.)?(youtube\.com|youtu\.be)/", ref):
            raise ErroFluxo("a referência precisa ser um link do YouTube")
        agendamento = self._opcoes_reset(d)
        if d.get("iniciar_as"):
            agendamento = {"iniciar_em": proxima_hora(d["iniciar_as"])}
        nome = (d.get("nome") or "").strip()
        if d.get("reserva"):
            from .producao_guiada import validar_reserva
            validar_reserva(nome,d["reserva"],canal)
            if self.fila.ativo_do_episodio(nome): raise ErroFluxo("Esta produção já está na fila.")
        else:
            nome = nome if nome and NOME_OK.fullmatch(nome) and not (EPISODIOS / nome).exists() else _nome_livre(tema or ref)
        if self.fila.ativo_do_episodio(nome):
            nome = f"{nome[:68]}-{secrets.token_hex(3)}"
        if d.get("ideia") and not d.get("reserva"):
            ideias = studio_get("ideias", {"id": d["ideia"]})["items"]
            if not ideias or ideias[0]["perfil"] != canal:
                raise ErroFluxo("A ideia selecionada pertence a outro canal ou foi removida.")
            ideia = studio_post("ideias", {"acao":"promover", "id":d["ideia"], "nome_episodio":nome})["item"]
            nome = ideia["episodio"]
        from .estilos_video import opcoes
        ajustes = opcoes(d)
        args = ["produzir", nome, "--canal", canal]
        revisar_abertura = d.get("revisar_abertura", False)
        if type(revisar_abertura) is not bool:
            raise ErroFluxo("Informe se a abertura precisa de aprovação.")
        if revisar_abertura:
            args.append("--revisar-abertura")
        if d.get("revisar_cenas") is True:
            args.append("--revisar-cenas")
        for chave, valor in ajustes.items():
            flag = "--" + ("estilo" if chave == "id" else chave.replace("_","-"))
            if type(valor) is bool:
                if valor: args.append(flag)
            else:
                args += [flag, str(valor)]
        if tema:
            args += ["--tema", tema]
        if ref:
            args += ["--referencia", ref]
        if d.get("duracao"):
            args += ["--duracao", str(float(d["duracao"]))]
        from .roteirista import PROVEDORES_LLM
        if d.get("llm") in PROVEDORES_LLM:
            args += ["--llm", d["llm"]]
        if d.get("voz") in ("piper", "windows", "elevenlabs"):
            args += ["--voz", d["voz"]]
        if d.get("ate") in ETAPAS:
            args += ["--ate", d["ate"]]
        elif revisar_abertura:
            args += ["--ate", "timeline"]
        if d.get("trilha_clima"):
            from .trilhas import clima
            args += ["--trilha-clima", clima(d["trilha_clima"], estrito=True)]
        if d.get("imagens_pct") not in (None, "") or d.get("origem_imagens"):
            m = validar_mistura(d)
            args += ["--imagens-pct", "auto" if m["imagens_pct"] is None else str(m["imagens_pct"]),
                     "--origem-imagens", m["origem_imagens"]]
        if roteiro:  # o texto vai por arquivo (pode ser longo e ter aspas, quebras de linha etc.)
            entrada = RAIZ / "painel_entradas" / f"{nome}.txt"
            entrada.parent.mkdir(exist_ok=True)
            entrada.write_text(roteiro + "\n", encoding="utf-8")
            args += ["--roteiro-arquivo", str(entrada)]
        if d.get("metadados"):  # título, descrição e tags vindos do "Colar do chat"
            from .colar_chat import metadados_validos
            meta = metadados_validos(d["metadados"])
            if meta:
                arq = RAIZ / "painel_entradas" / f"{nome}.meta.json"
                arq.parent.mkdir(exist_ok=True)
                arq.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
                args += ["--metadados-arquivo", str(arq)]
        t = self.fila.adicionar("produzir", args, tema or ref, nome, **agendamento)
        return {**self.fila.resumo(t), "episodio": nome}


LIMITE_LOTE = 50


def proxima_hora(texto: str, agora: datetime | None = None) -> datetime:
    """'23:30' -> a próxima vez que o relógio local marcar 23:30 (hoje ou amanhã)."""
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", str(texto or ""))
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        raise ErroFluxo("horário inválido: use HH:MM, por exemplo 23:00")
    agora = agora or datetime.now().astimezone()
    alvo = agora.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0, microsecond=0)
    if alvo <= agora:
        alvo += timedelta(days=1)
    return alvo


class ServidorExclusivo(ThreadingHTTPServer):
    """No Windows, o allow_reuse_address padrão deixa dois servidores na mesma porta (o mais antigo atende).
    Aqui a porta é exclusiva: um segundo painel falha com 'porta ocupada' em vez de abrir uma versão velha."""
    allow_reuse_address = False

    def server_bind(self):
        import socket
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def garantir_garimpo() -> str:
    """Se GARIMPO_PANEL_URL não responde e GARIMPO_PASTA aponta para o Minerador, sobe `npm run serve` lá
    (só o painel, sem o ciclo automático de coleta), numa janela minimizada própria que segue aberta."""
    import urllib.request
    from .config import chave
    url, pasta = chave("GARIMPO_PANEL_URL"), chave("GARIMPO_PASTA")
    if not url:
        return "Garimpo não configurado (GARIMPO_PANEL_URL no .env)"
    try:
        urllib.request.urlopen(url.rstrip("/") + "/", timeout=4).close()  # a raiz responde rápido; /api consulta o banco
        return f"Garimpo já está no ar em {url}"
    except Exception:
        pass
    if not pasta or not (Path(pasta) / "package.json").is_file():
        return f"Garimpo fora do ar em {url} (defina GARIMPO_PASTA no .env para o painel subir sozinho)"
    if os.name == "nt":
        subprocess.Popen(["cmd", "/c", "start", "Garimpo", "/min", "cmd", "/c", "npm run serve"], cwd=pasta)
    else:
        subprocess.Popen(["npm", "run", "serve"], cwd=pasta, start_new_session=True)
    return f"subindo o Garimpo em {url} (janela minimizada 'Garimpo')"


def _pasta_do_painel(porta: int) -> Path | None:
    from urllib.request import urlopen
    try:
        with urlopen(f"http://127.0.0.1:{porta}/api/painel-local", timeout=1) as resposta:
            dados = json.loads(resposta.read(8192))
            if dados.get("studio_os") is True and isinstance(dados.get("pasta"), str):
                return Path(dados["pasta"]).resolve()
    except (OSError, ValueError, AttributeError):
        pass
    if os.name != "nt":
        return None
    # Versões antigas não têm /api/painel-local. O Python da .venv identifica a pasta que o iniciou.
    try:
        conexoes = subprocess.run(["netstat", "-ano", "-p", "tcp"], capture_output=True, text=True,
                                  errors="replace", timeout=2, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    dono = re.search(rf"(?m)^\s*TCP\s+(?:127\.0\.0\.1|0\.0\.0\.0):{porta}\s+\S+\s+LISTENING\s+(\d+)\s*$",
                     conexoes.stdout)
    if not dono:
        return None
    script = (
        "[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)\n"
        f"$p = Get-CimInstance Win32_Process -Filter 'ProcessId={int(dono[1])}'\n"
        "if ($p.CommandLine -match 'fv\\.py\"?\\s+painel\\b') {\n"
        "$pp = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $p.ParentProcessId)\n"
        "foreach ($exe in @($p.ExecutablePath, $pp.ExecutablePath)) {\n"
        "if ($exe -match '^(.*)[\\\\/]\\.venv[\\\\/]Scripts[\\\\/]python\\.exe$') { $Matches[1]; break }\n"
        "} }\n"
    )
    try:
        resultado = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                                   capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=4, check=False)
        local = resultado.stdout.strip()
        return Path(local) if local and Path(local).is_absolute() else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def servir(porta: int = 8765, abrir: bool = True) -> None:
    if not (PASTA_WEB / "index.html").exists():
        raise ErroFluxo(f"arquivos do painel não encontrados em {PASTA_WEB}")
    Painel.token = secrets.token_urlsafe(24)
    Painel.porta = porta
    try:
        srv = ServidorExclusivo(("127.0.0.1", porta), Painel)
    except OSError as e:
        pasta = _pasta_do_painel(porta)
        if pasta is not None:
            mensagem = (f"O Studio OS já está aberto em http://localhost:{porta}/." if pasta == RAIZ.resolve()
                        else f"Existe um painel antigo rodando em {pasta} na porta {porta}. Use --porta para abrir outra instância.")
            raise ErroFluxo(mensagem) from e
        raise ErroFluxo(f"porta {porta} ocupada (o painel já está aberto? use --porta)") from e
    Painel.fila = Fila(RAIZ / "studio_dados" / "fila.sqlite3")
    from .config import chave as _chave
    if (_chave("FLOW_VIGIAR") or "1").strip() != "0":
        VigiaFlow(Painel.fila)
    srv.daemon_threads = True
    url = f"http://127.0.0.1:{porta}/"
    print(f"Painel do estúdio em {url}  (Ctrl+C para fechar)", flush=True)
    from .config import chave
    if (chave("GARIMPO_AUTO") or "").strip() == "1":  # desligado por padrão: a pesquisa saiu do painel
        try:
            print(f"[garimpo] {garantir_garimpo()}", flush=True)
        except Exception as e:  # o painel abre mesmo se o Garimpo não subir
            print(f"[garimpo] não consegui verificar: {e}", flush=True)
    if abrir:
        import webbrowser
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        print("\npainel fechado", flush=True)
    finally:
        srv.server_close()
        if Painel.fila and Painel.fila._proc:
            _matar_arvore(Painel.fila._proc.pid)
        time.sleep(0.2)
