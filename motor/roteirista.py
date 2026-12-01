"""Roteiro e metadados por LLM: texto da narração, buscas de imagem, títulos, descrição, tags e thumbnail.

Provedores (perfil -> estudio.llm.provedor):
  claude  SDK oficial da Anthropic; chave ANTHROPIC_API_KEY no ambiente ou no .env do projeto
  codex   CLI oficial autenticado com sua conta ChatGPT
  ollama  modelo local (ollama serve), sem custo
  manual  grava o pedido em trabalho/pedido_roteiro.md; quem escrever devolve roteiro.json no episódio
  auto    claude se houver chave; senão ollama, se estiver rodando; senão manual

Saídas no episódio: roteiro.json (resposta estruturada) e roteiro.txt (narração com diretivas @busca/@titulo).
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path
from textwrap import shorten

from .config import chave, veio_do_env
from .episodio import Episodio
from .trilhas import CLIMAS, clima
from .util import EPISODIOS, ErroFluxo, gravar_json, ler_json, log

NOMES_IDIOMA = {"pt": "português do Brasil", "en": "inglês (EUA)", "es": "espanhol (América Latina)",
                "fr": "francês", "de": "alemão", "it": "italiano"}
INTRODUCAO = {"pt": "Introdução", "es": "Introducción", "en": "Intro", "fr": "Introduction", "de": "Einleitung",
              "it": "Introduzione"}
PARTE = {"pt": "Parte", "es": "Parte", "en": "Part", "fr": "Partie", "de": "Teil", "it": "Parte"}
MARCA_PADRAO = "Cole aqui o roteiro."

ESQUEMA_ROTEIRO = {
    "type": "object",
    "properties": {
        "paragrafos": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "capitulo": {"type": "string"},
                "texto": {"type": "string"},
                "busca": {"type": "string"},
                "busca_alternativa": {"type": "string"},
            },
            "required": ["capitulo", "texto", "busca", "busca_alternativa"],
            "additionalProperties": False,
        }},
        "ganchos": {"type": "array", "items": {
            "type": "object",
            "properties": {"formula": {"type": "string"}, "texto": {"type": "string"}},
            "required": ["formula", "texto"],
            "additionalProperties": False,
        }},
        "clima": {"type": "string", "enum": list(CLIMAS)},
        "titulos": {"type": "array", "items": {"type": "string"}},
        "descricao": {"type": "string"},
        "tags": {"type": "array", "items": {"type": "string"}},
        "thumbnail": {
            "type": "object",
            "properties": {"texto": {"type": "string"}, "busca": {"type": "string"}},
            "required": ["texto", "busca"],
            "additionalProperties": False,
        },
    },
    "required": ["paragrafos", "ganchos", "clima", "titulos", "descricao", "tags", "thumbnail"],
    "additionalProperties": False,
}

SISTEMA = """Você é roteirista de um canal do YouTube sem rosto: narração em off sobre vídeos de banco de imagens.
Escreva roteiros ORIGINAIS, falados, prontos para uma voz sintética ler.

Texto da narração:
- Idioma: {idioma}. Frases curtas e médias, ritmo de conversa. Sem listas, markdown, emojis, colchetes,
  indicações de cena ou "narrador:".
- Escreva números, datas e siglas por extenso, do jeito que devem ser falados.
- Só afirme fatos amplamente estabelecidos. Nada de citações inventadas ou estatísticas duvidosas; se não tiver
  certeza de um detalhe, fale de forma geral.
- Nunca copie frases de vídeos de referência: use-os só para entender o assunto e o ângulo.
- O primeiro parágrafo é o gancho (até 25 segundos). Regras do gancho:
{regras_gancho}
- Termine com uma conclusão e um convite leve para se inscrever ou comentar.

"ganchos": 3 versões ALTERNATIVAS do primeiro parágrafo, cada uma com uma fórmula diferente desta lista (ponha o
id em "formula"), do mesmo tamanho do primeiro parágrafo e sem repetir o texto dele:
{formulas_gancho}

Cada parágrafo vira um bloco de imagens:
- 35 a 80 palavras.
- "busca": em INGLÊS, 4 a 10 palavras descrevendo uma cena de vídeo de banco que ilustre literalmente o parágrafo
  (assunto, ação, lugar). Concreta e filmável. Sem nomes de pessoas, marcas, logotipos, textos ou números.
- "busca_alternativa": em inglês, uma cena mais genérica do mesmo tema, para quando a primeira não tiver resultado.
- "capitulo": título curto (2 a 5 palavras) quando o parágrafo abre uma nova parte do vídeo, e "" nos demais.
  O primeiro parágrafo não abre capítulo. Use de 3 a 6 capítulos.

Metadados, no idioma da narração:
- "titulos": 5 opções curiosas e honestas (o vídeo entrega o que o título promete).
- "descricao": 2 ou 3 parágrafos (500 a 1000 caracteres) com as palavras que as pessoas buscam; sem links, sem
  horários de capítulos (são adicionados depois) e no máximo 3 hashtags no final.
- "tags": 10 a 15 termos de busca.
- "titulos": prefira até 60 caracteres (a busca no computador corta perto disso; no celular, perto de 40), com o
  assunto nas primeiras palavras e, quando couber, um número, nome ou data.
- "thumbnail.texto": 2 a 4 palavras de impacto sobre o tema deste vídeo, com palavras DIFERENTES das do título
  (a thumbnail diz o que o título não diz); marque com *asteriscos* a palavra a destacar.
- "thumbnail.busca": em inglês, a cena mais forte para a thumbnail (concreta, com um assunto em primeiro plano)."""


# ------------------------------------------------------------------ provedores
def _ollama_host() -> str:
    return (chave("OLLAMA_HOST") or "http://127.0.0.1:11434").rstrip("/")


def ollama_modelos() -> list[str] | None:
    """Modelos instalados no Ollama, ou None se ele não estiver rodando."""
    from .rede import get_json
    try:
        return [m["name"] for m in get_json(f"{_ollama_host()}/api/tags", timeout=3).get("models", [])]
    except ErroFluxo:
        return None


PROVEDORES_LLM = ("auto", "claude", "claude-code", "codex", "ollama", "manual")


def provedor_disponivel(cfg: dict) -> str:
    p = (cfg.get("provedor") or "auto").lower()
    if p not in PROVEDORES_LLM:
        raise ErroFluxo(f"provedor de LLM desconhecido: {p} (use {', '.join(PROVEDORES_LLM)})")
    if p != "auto":
        return p
    if chave("ANTHROPIC_API_KEY"):
        return "claude"
    if claude_code_cli() and not os.environ.get("CLAUDECODE"):
        return "claude-code"
    if ollama_modelos() is not None:
        return "ollama"
    return "manual"


# ------------------------------------------------------------------ Claude Code (usa o seu plano Pro/Max)
def claude_code_cli() -> list[str] | None:
    """Comando do Claude Code instalado. Prefere 'node cli.js' (no Windows o claude.cmd passaria os argumentos
    pelo cmd.exe, que estraga aspas e chaves do JSON)."""
    import shutil
    appdata = os.environ.get("APPDATA")
    if appdata:
        cli = Path(appdata) / "npm" / "node_modules" / "@anthropic-ai" / "claude-code" / "cli.js"
        node = shutil.which("node")
        if cli.exists() and node:
            return [node, str(cli)]
    exe = shutil.which("claude")
    return [exe] if exe and not exe.lower().endswith((".cmd", ".bat")) else None


def _json_da_resposta(envelope: dict) -> dict:
    if isinstance(envelope.get("structured_output"), dict):
        return envelope["structured_output"]
    texto = str(envelope.get("result") or "").strip()
    m = re.search(r"\{.*\}", texto, flags=re.S)
    if not m:
        raise ErroFluxo(f"o Claude Code não devolveu JSON: {texto[:300]}")
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError as e:
        raise ErroFluxo(f"JSON inválido do Claude Code: {e}") from e


def _claude_code(sistema: str, pedido: str, esquema: dict, cfg: dict) -> dict:
    """Roda `claude -p` (o Claude Code, produto da Anthropic) com o seu login: conta nos limites do seu plano,
    sem chave de API. Uso pessoal: num produto vendido, cada cliente usa a própria chave de API."""
    import subprocess
    cmd = claude_code_cli()
    if not cmd:
        raise ErroFluxo("Claude Code não encontrado: instale com 'npm install -g @anthropic-ai/claude-code' e faça login")
    if os.environ.get("CLAUDECODE"):
        raise ErroFluxo("o Claude Code não roda dentro de outra sessão do Claude Code: abra o painel pelo "
                        "Estudio.cmd (ou rode o fv num terminal comum)")
    # O --json-schema entrega o resultado por uma ferramenta interna; por isso as ferramentas não são todas
    # desligadas (--tools ""), e sim as que mexem em arquivos, terminal ou web, numa pasta vazia.
    args = [*cmd, "-p", "--output-format", "json", "--no-session-persistence",
            "--disallowedTools", "Bash", "Edit", "Write", "MultiEdit", "NotebookEdit", "Read", "Glob", "Grep",
            "WebFetch", "WebSearch", "Task",
            "--system-prompt", sistema, "--json-schema", json.dumps(esquema, ensure_ascii=False)]
    if cfg.get("claude_code_modelo"):
        args += ["--model", cfg["claude_code_modelo"]]
    if cfg.get("esforco") in ("low", "medium", "high"):
        args += ["--effort", cfg["esforco"]]
    # sem chave de API no ambiente, o Claude Code usa o login do seu plano (e não cobra a API)
    tirar = {"ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"}
    if not veio_do_env("ANTHROPIC_BASE_URL"):  # endereço herdado de outro programa (ex.: proxy do app do Claude)
        tirar.add("ANTHROPIC_BASE_URL")
    env = {k: v for k, v in os.environ.items() if k not in tirar}
    log("[roteiro] Claude Code (seu plano; conta nos limites de uso)")
    import tempfile
    try:
        with tempfile.TemporaryDirectory(prefix="fv-claude-") as vazia:
            r = subprocess.run(args, input=pedido, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", env=env, cwd=vazia, timeout=900)
    except subprocess.TimeoutExpired as e:
        raise ErroFluxo("o Claude Code passou de 15 minutos sem responder") from e
    try:
        envelope = json.loads(r.stdout)
    except json.JSONDecodeError:
        raise ErroFluxo(f"Claude Code falhou ({r.returncode}): {(r.stderr or r.stdout).strip()[-500:]}")
    if envelope.get("is_error") or r.returncode != 0:
        msg = str(envelope.get("result") or envelope.get("subtype") or r.stderr)[:500]
        if re.search(r"limit|quota|usage", msg, re.I):
            msg += " — limite do plano atingido; tente mais tarde ou use outro provedor (--llm)"
        raise ErroFluxo(f"Claude Code respondeu com erro: {msg}")
    return _json_da_resposta(envelope)


def _texto_final(msg) -> str:
    """Texto da resposta; se houve troca de modelo (fallback), vale só o que veio depois da troca."""
    partes = []
    for b in msg.content:
        if b.type == "fallback":
            partes = []
        elif b.type == "text":
            partes.append(b.text)
    return "".join(partes)


def _claude(sistema: str, pedido: str, esquema: dict, cfg: dict) -> dict:
    try:
        import anthropic
    except ImportError as e:
        raise ErroFluxo("SDK da Anthropic não instalado: .venv\\Scripts\\python -m pip install anthropic") from e
    api_key = chave("ANTHROPIC_API_KEY")
    if not api_key:
        raise ErroFluxo("falta ANTHROPIC_API_KEY (no ambiente ou no .env do projeto)")
    extra = {}
    if not veio_do_env("ANTHROPIC_BASE_URL"):  # não herda o endereço de outro programa (ex.: um proxy local)
        extra["base_url"] = "https://api.anthropic.com"
    client = anthropic.Anthropic(api_key=api_key, **extra)
    modelo = cfg.get("modelo") or "claude-opus-5-5"
    try:
        with client.beta.messages.stream(
            model=modelo,
            max_tokens=32000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": cfg.get("esforco") or "medium",
                           "format": {"type": "json_schema", "schema": esquema}},
            system=sistema,
            messages=[{"role": "user", "content": pedido}],
        ) as stream:
            msg = stream.get_final_message()
    except anthropic.AuthenticationError as e:
        raise ErroFluxo("ANTHROPIC_API_KEY inválida") from e
    except anthropic.RateLimitError as e:
        raise ErroFluxo("limite de uso da API da Anthropic atingido; tente de novo em alguns minutos") from e
    except anthropic.APIStatusError as e:
        raise ErroFluxo(f"API da Anthropic respondeu {e.status_code}: {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise ErroFluxo(f"sem conexão com a API da Anthropic: {e}") from e
    if msg.stop_reason == "refusal":
        det = getattr(msg, "stop_details", None)
        raise ErroFluxo(f"o modelo recusou o pedido ({getattr(det, 'category', None) or 'sem categoria'}); "
                        "mude o tema ou reescreva o pedido")
    if msg.stop_reason == "max_tokens":
        raise ErroFluxo("resposta cortada por max_tokens; reduza a duração alvo")
    u = msg.usage
    log(f"[roteiro] {msg.model}: {u.input_tokens} tokens de entrada, {u.output_tokens} de saída")
    try:
        return json.loads(_texto_final(msg))
    except json.JSONDecodeError as e:
        raise ErroFluxo(f"resposta sem JSON válido (stop_reason={msg.stop_reason})") from e


def _ollama(sistema: str, pedido: str, esquema: dict, cfg: dict) -> dict:
    from .rede import post_json
    modelos = ollama_modelos()
    if modelos is None:
        raise ErroFluxo("Ollama não está rodando: abra o app Ollama ou rode 'ollama serve'")
    modelo = cfg.get("ollama_modelo") or "gemma3:4b"
    if not any(m == modelo or m.split(":")[0] == modelo for m in modelos):
        raise ErroFluxo(f"modelo '{modelo}' não está no Ollama (instalados: {', '.join(modelos) or 'nenhum'}). "
                        f"Rode: ollama pull {modelo}")
    log(f"[roteiro] Ollama {modelo} (local; pode levar alguns minutos na CPU)")
    r = post_json(f"{_ollama_host()}/api/chat", {
        "model": modelo, "stream": False, "format": esquema,
        "messages": [{"role": "system", "content": sistema}, {"role": "user", "content": pedido}],
        "options": {"temperature": float(cfg.get("temperatura", 0.7)), "num_ctx": 16384, "num_predict": 8192},
    }, timeout=3600, tentativas=1)
    try:
        return json.loads(r["message"]["content"])
    except (KeyError, json.JSONDecodeError) as e:
        raise ErroFluxo(f"Ollama devolveu JSON inválido: {str(r)[:300]}") from e


def chamar_llm(sistema: str, pedido: str, esquema: dict, cfg: dict, provedor: str | None = None) -> dict:
    prov = provedor or provedor_disponivel(cfg)
    if prov == "claude":
        return _claude(sistema, pedido, esquema, cfg)
    if prov == "claude-code":
        return _claude_code(sistema, pedido, esquema, cfg)
    if prov == "codex":
        from .adaptadores_diretor import codex

        log("[roteiro] GPT via Codex (login ChatGPT; usa os limites da conta)")
        return codex(sistema, pedido, [], cfg.get("codex_modelo"), esquema=esquema)
    if prov == "ollama":
        return _ollama(sistema, pedido, esquema, cfg)
    raise ErroFluxo("nenhum LLM disponível: defina ANTHROPIC_API_KEY no .env do projeto ou abra o Ollama")


# ------------------------------------------------------------------ pedido
def metas(perfil: dict, duracao_min: float | None) -> dict:
    est = perfil["estudio"]
    dur = float(duracao_min or est["duracao_alvo_min"])
    ppm = float(est["palavras_por_minuto"])
    palavras = int(round(dur * ppm))
    return {"duracao_min": dur, "ppm": ppm, "palavras": palavras,
            "paragrafos_min": max(4, round(palavras / 75)), "paragrafos_max": max(5, round(palavras / 45))}


def titulos_do_canal(perfil_nome: str, exceto: str = "", limite: int = 30) -> list[str]:
    """Títulos de vídeos anteriores do mesmo canal (para o LLM não repetir tema)."""
    out = []
    for cfg_p in sorted(EPISODIOS.glob("*/episodio.json")):
        pasta = cfg_p.parent
        if pasta.name == exceto:
            continue
        try:
            if ler_json(cfg_p).get("perfil") != perfil_nome or not (pasta / "roteiro.json").exists():
                continue
            r = ler_json(pasta / "roteiro.json")
        except (ErroFluxo, json.JSONDecodeError):
            continue
        t = (r.get("titulos") or [None])[0] or (r.get("_gerado") or {}).get("tema")
        if t:
            out.append(t)
    return out[-limite:]


def montar_pedido(perfil: dict, tema: str | None, referencia: dict | None, duracao_min: float | None,
                  evitar: list[str]) -> tuple[str, str, dict]:
    est = perfil["estudio"]
    idioma = perfil["idioma"]
    m = metas(perfil, duracao_min)
    guia = est.get("guia") or {}
    linhas = [f"Canal: {est.get('nicho') or 'não informado'}",
              f"Público: {est.get('publico') or 'geral'}",
              f"Tom: {est.get('tom') or 'narrativo'}",
              "No campo clima, escolha um clima de trilha que combine com o roteiro: " + ", ".join(CLIMAS) + "."]
    rotulos = {"gancho": "Gancho", "estrutura": "Estrutura", "linguagem": "Linguagem", "recursos": "Recursos",
               "cta": "Chamada para ação", "evitar": "Evitar"}
    itens = [f"- {r}: {guia[k]}" for k, r in rotulos.items() if guia.get(k)]
    if itens:
        linhas += ["Guia de estilo do canal (aprendido de vídeos de referência):", *itens]
    linhas += ["", f"Duração alvo: {m['duracao_min']:g} min a {m['ppm']:g} palavras por minuto. Escreva cerca de "
                   f"{m['palavras']} palavras no total, em {m['paragrafos_min']} a {m['paragrafos_max']} parágrafos.", ""]
    if tema:
        linhas.append(f"Tema do vídeo: {tema}")
    if referencia:
        caps = "; ".join(c["titulo"] for c in referencia.get("capitulos", [])[:15]) or "sem capítulos"
        transc = " ".join(" ".join(l["texto"] for l in referencia.get("transcricao", [])).split()[:1800])
        linhas += ["", "Vídeo de referência para modelar (use o assunto e o ângulo; NÃO copie frases nem a ordem exata):",
                   f"Título: {referencia.get('titulo')} | Canal: {referencia.get('canal')} | Views: {referencia.get('views')}",
                   f"Capítulos: {caps}", f"Transcrição (início): {transc or 'indisponível'}"]
        if not tema:
            linhas.append("Tema do vídeo: o mesmo assunto da referência, com um ângulo próprio e informação nova.")
    if evitar:
        linhas += ["", "Títulos que o canal já usou (não repita o tema nem o título):", *[f"- {t}" for t in evitar]]
    from .ganchos import REGRAS_PT, lista_para_prompt
    sistema = SISTEMA.format(idioma=NOMES_IDIOMA.get(idioma, idioma),
                             regras_gancho="\n".join(f"  - {r}" for r in REGRAS_PT),
                             formulas_gancho=lista_para_prompt())
    return sistema, "\n".join(linhas), m


def aplicar_melhor_gancho(dados: dict) -> dict:
    """Nota do youtube-agent-skill (pt-BR) no 1º parágrafo e nos ganchos alternativos; fica com o melhor."""
    from .ganchos import escolher
    alternativas = [{"formula": str(g.get("formula", "")), "texto": limpar_texto(g.get("texto", ""))}
                    for g in dados.get("ganchos") or [] if isinstance(g, dict)]
    r = escolher(dados["paragrafos"][0]["texto"], alternativas)
    if r["trocou"]:
        dados["paragrafos"][0]["texto"] = r["escolhido"]["texto"]
        log(f"[roteiro] gancho trocado: '{r['escolhido']['formula']}' nota {r['escolhido']['nota']} "
            f"(o original tinha {r['original']['nota']})")
    else:
        log(f"[roteiro] gancho original mantido: nota {r['original']['nota']} ({r['original']['faixa']})")
    dados["ganchos"] = r["alternativas"]
    dados["gancho"] = {k: r["escolhido"][k] for k in ("formula", "nota", "faixa", "propriedades", "mais_fraca",
                                                      "como_melhorar")} | {"trocou": r["trocou"],
                                                                           "nota_original": r["original"]["nota"]}
    return dados


# ------------------------------------------------------------------ validação
_DIRETIVA_PROIBIDA = re.compile(r"[;|=@]")


def sem_emoji(t: str) -> str:
    """Remove emojis e símbolos gráficos (a voz sintética lê ou engasga com eles)."""
    import unicodedata
    return "".join(c for c in t if unicodedata.category(c) not in ("So", "Cs", "Co", "Cn") and c not in "‍️")


def limpar_texto(t: str) -> str:
    t = re.sub(r"\[[^\]]*\]", " ", t or "")                    # [música], [pausa]
    t = re.sub(r"^\s*(narrador|narração|narrator)\s*:\s*", "", t, flags=re.I)
    t = re.sub(r"[*_#`>]+", "", sem_emoji(t))                   # markdown e emojis
    t = re.sub(r"\s+([,.!?;:])", r"\1", re.sub(r"\s+", " ", t)).strip()
    return t.lstrip("@/ ")                                      # não pode virar diretiva nem comentário


def _significativas(texto: str) -> set[str]:
    import unicodedata
    t = unicodedata.normalize("NFKD", texto.lower()).encode("ascii", "ignore").decode()
    return {w for w in re.findall(r"[a-z]+", t) if len(w) >= 4}


def texto_thumbnail(texto: str, titulos: list[str], pars: list[dict]) -> str:
    """Texto da thumbnail precisa ter a ver com o vídeo; se não tiver (modelo copiou um exemplo), sai do título."""
    texto = re.sub(r"\s+", " ", sem_emoji(texto or "")).strip()
    if len(texto.replace("*", "").split()) > 5:
        texto = " ".join(texto.split()[:4])
    base = _significativas(" ".join(titulos) + " " + " ".join(p["texto"] for p in pars))
    if texto and _significativas(texto.replace("*", "")) & base:
        return texto
    palavras = [w for w in re.split(r"\s+", titulos[0].split(":")[0]) if w][:5]
    if not palavras:
        return texto
    i = max(range(len(palavras)), key=lambda k: len(palavras[k]))
    palavras[i] = f"*{palavras[i].strip('*')}*"
    return " ".join(palavras)


def limpar_busca(b: str) -> str:
    b = _DIRETIVA_PROIBIDA.sub(",", b or "")
    b = re.sub(r"[\"'“”‘’*_#`]", "", sem_emoji(b))  # aspas, markdown e emojis atrapalham a busca
    b = re.sub(r"\s+", " ", b).strip(" ,.")
    return b[:100]


def limpar_titulo(t: str) -> str:
    t = re.sub(r"\s+", " ", (t or "").strip().strip("\"'“”"))
    return t[:100]


def validar(dados: dict) -> dict:
    if not isinstance(dados, dict):
        raise ErroFluxo("resposta do LLM não é um objeto JSON")
    pars = []
    for p in dados.get("paragrafos") or []:
        texto = limpar_texto(p.get("texto", ""))
        if not texto:
            continue
        busca = limpar_busca(p.get("busca", "")) or limpar_busca(p.get("busca_alternativa", ""))
        pars.append({"capitulo": _DIRETIVA_PROIBIDA.sub(",", limpar_titulo(p.get("capitulo", "")))[:60],
                     "texto": texto, "busca": busca,
                     "busca_alternativa": limpar_busca(p.get("busca_alternativa", ""))})
    if len(pars) < 3:
        raise ErroFluxo(f"roteiro com só {len(pars)} parágrafo(s) válido(s)")
    if pars[0]["capitulo"]:
        pars[0]["capitulo"] = ""  # o 1º capítulo (0:00) é a introdução, criada na publicação
    titulos = [t for t in (limpar_titulo(x) for x in dados.get("titulos") or []) if t]
    if not titulos:
        raise ErroFluxo("roteiro sem títulos")
    vistos, tags = set(), []
    for t in dados.get("tags") or []:
        t = re.sub(r"\s+", " ", str(t).replace("#", "").replace(",", " ")).strip()
        if t and t.lower() not in vistos:
            vistos.add(t.lower())
            tags.append(t[:60])
    thumb = dados.get("thumbnail") or {}
    return {**{k: v for k, v in dados.items() if k.startswith("_") or k in ("ganchos", "gancho")},
            "paragrafos": pars, "clima": clima(dados.get("clima")), "titulos": [sem_emoji(t).strip() for t in titulos],
            "descricao": str(dados.get("descricao", "")).strip()[:4500], "tags": tags,
            "thumbnail": {"texto": texto_thumbnail(str(thumb.get("texto", "")), titulos, pars),
                          "busca": limpar_busca(thumb.get("busca", "")) or pars[0]["busca"]}}


def contar_palavras(dados: dict) -> int:
    return sum(len(p["texto"].split()) for p in dados["paragrafos"])


# ------------------------------------------------------------------ roteiro.txt
def roteiro_txt(dados: dict, perfil: dict) -> str:
    g = dados.get("_gerado") or {}
    idioma = perfil["idioma"]
    linhas = [f"// Roteiro gerado por 'fv roteiro' ({g.get('provedor', '?')}/{g.get('modelo', '?')}) em {g.get('data', '?')}.",
              f"// Tema: {g.get('tema') or '(da referência)'}",
              "// Edite à vontade: linhas @ valem para o parágrafo seguinte; linha em branco separa parágrafos.",
              "// Depois de editar o texto, rode 'fv produzir <episodio>' (a narração é refeita)."]
    cartoes = bool(perfil["estudio"].get("cartoes_capitulo"))
    colagens = (perfil.get("estilo_video") or {}).get("id") == "documentario-vox"
    n_cap = 0
    for i, p in enumerate(dados["paragrafos"]):
        linhas.append("")
        if colagens:
            titulo = p["capitulo"] if i else (dados.get("titulos") or [""])[0]
            destaque = shorten(_DIRETIVA_PROIBIDA.sub("–", titulo), width=72, placeholder="…")
            if destaque:
                linhas.append(f"@destaque: {destaque}")
        if p["capitulo"] and i > 0:
            n_cap += 1
            if cartoes:
                linhas.append(f"@titulo: {p['capitulo']} ; sobrescrito={PARTE.get(idioma, 'Parte')} {n_cap}")
        if p["busca"]:
            linhas.append(f"@busca: {p['busca']}")
        linhas.append(p["texto"])
    return "\n".join(linhas) + "\n"


def _roteiro_txt_e_padrao(ep: Episodio) -> bool:
    if not ep.roteiro.exists():
        return True
    txt = ep.roteiro.read_text(encoding="utf-8").strip()
    return not txt or txt.startswith(MARCA_PADRAO)  # um roteiro já gerado pode ter edições suas: nunca é "padrão"


def gravar_roteiro_txt(ep: Episodio, dados: dict, perfil: dict, forcar: bool = False) -> Path:
    if not _roteiro_txt_e_padrao(ep):
        if not forcar:
            log("[roteiro] roteiro.txt tem texto seu: mantido (use --forcar para substituir pelo roteiro.json)")
            return ep.roteiro
        (ep.trabalho / "roteiro.anterior.txt").parent.mkdir(parents=True, exist_ok=True)
        (ep.trabalho / "roteiro.anterior.txt").write_text(ep.roteiro.read_text(encoding="utf-8"), encoding="utf-8")
    ep.roteiro.write_text(roteiro_txt(dados, perfil), encoding="utf-8")
    return ep.roteiro


def _pedido_manual(ep: Episodio, sistema: str, pedido: str) -> Path:
    p = ep.trabalho / "pedido_roteiro.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("# Pedido de roteiro (modo manual)\n\n"
                 f"Responda SÓ com um JSON neste formato e salve como `{ep.pasta / 'roteiro.json'}`. "
                 "Depois rode `fv produzir` de novo.\n\n"
                 f"## Esquema\n\n```json\n{json.dumps(ESQUEMA_ROTEIRO, ensure_ascii=False, indent=2)}\n```\n\n"
                 f"## Instruções\n\n{sistema}\n\n## Pedido\n\n{pedido}\n", encoding="utf-8")
    return p


ARQ_TEXTO_USUARIO = "roteiro_usuario.txt"

SISTEMA_METADADOS = """Você recebe o roteiro PRONTO de um vídeo do YouTube sem rosto (narração em off sobre vídeos
de banco). NÃO reescreva nem resuma o texto: ele já está aprovado. Sua tarefa é preparar a produção:

- "paragrafos": exatamente um item para cada parágrafo numerado, na mesma ordem. Em "texto", copie o parágrafo
  igual ao original. "busca": em INGLÊS, 4 a 10 palavras descrevendo uma cena de vídeo de banco que ilustre o
  parágrafo literalmente (assunto, ação, lugar), sem nomes de pessoas, marcas ou textos. "busca_alternativa": uma
  cena mais genérica do mesmo tema. "capitulo": título curto (2 a 5 palavras) quando o parágrafo abre uma nova parte
  do vídeo e "" nos demais; o primeiro parágrafo não abre capítulo; use de 3 a 6 capítulos se o texto permitir.
- "clima": selecione, entre os valores do esquema, o clima que combina com o tom do roteiro.
- Metadados no idioma {idioma}: "titulos" (5 opções de até 70 caracteres, honestas), "descricao" (2 ou 3 parágrafos,
  500 a 1000 caracteres, sem links, no máximo 3 hashtags no final), "tags" (10 a 15), "thumbnail.texto" (2 a 4
  palavras de impacto sobre o tema, com *asteriscos* na palavra de destaque) e "thumbnail.busca" (em inglês, a cena
  mais forte para a thumbnail). "ganchos": lista vazia (o texto do usuário não é reescrito)."""


def paragrafos_do_texto(texto: str) -> list[str]:
    """Texto colado pelo usuário -> parágrafos (linha em branco separa; linhas @ e // são ignoradas)."""
    pars, atual = [], []
    for linha in texto.replace("\r\n", "\n").split("\n"):
        s = linha.strip()
        if s.startswith(("@", "//")):
            continue
        if not s:
            if atual:
                pars.append(" ".join(atual))
                atual = []
            continue
        atual.append(s)
    if atual:
        pars.append(" ".join(atual))
    return [limpar_texto(p) for p in pars if limpar_texto(p)]


def mesclar_texto_usuario(dados: dict, pars_usuario: list[str]) -> dict:
    """O texto do usuário manda: o LLM só contribui buscas, capítulos e metadados (alinhados pela ordem)."""
    do_llm = dados.get("paragrafos") or []
    reserva = limpar_busca((dados.get("thumbnail") or {}).get("busca", "")) or "documentary b-roll footage"
    out = []
    for i, texto in enumerate(pars_usuario):
        p = do_llm[i] if i < len(do_llm) else {}
        out.append({"capitulo": "" if i == 0 else p.get("capitulo", ""), "texto": texto,
                    "busca": p.get("busca") or p.get("busca_alternativa") or reserva,
                    "busca_alternativa": p.get("busca_alternativa", "")})
    return {**dados, "paragrafos": out}


def _gerar_do_texto(ep: Episodio, perfil: dict, cfg: dict, prov: str, pars_usuario: list[str]) -> dict:
    sistema = SISTEMA_METADADOS.format(idioma=NOMES_IDIOMA.get(perfil["idioma"], perfil["idioma"]))
    pedido = f"Roteiro com {len(pars_usuario)} parágrafos:\n\n" + "\n\n".join(
        f"[{i}] {t}" for i, t in enumerate(pars_usuario, 1))
    if prov == "manual":
        p = _pedido_manual(ep, sistema, pedido)
        raise ErroFluxo(f"sem LLM para as buscas e metadados: responda o pedido em {p} ou abra o Ollama")
    log(f"[roteiro] roteiro seu ({len(pars_usuario)} parágrafos): {prov} prepara buscas, capítulos e metadados")
    tentativas = 2 if prov == "ollama" else 1
    for k in range(tentativas):
        try:
            return validar(mesclar_texto_usuario(chamar_llm(sistema, pedido, ESQUEMA_ROTEIRO, cfg, prov), pars_usuario))
        except ErroFluxo as e:
            if k == tentativas - 1:
                raise
            log(f"[roteiro] resposta inválida ({e}); tentando de novo")


def gerar(ep: Episodio, tema: str | None = None, referencia: str | None = None, duracao_min: float | None = None,
          provedor: str | None = None, forcar: bool = False) -> dict:
    perfil = ep.perfil()
    destino = ep.pasta / "roteiro.json"
    texto_usuario = ep.pasta / ARQ_TEXTO_USUARIO
    if texto_usuario.exists() and (forcar or not destino.exists()):
        pars_usuario = paragrafos_do_texto(texto_usuario.read_text(encoding="utf-8"))
        if len(pars_usuario) < 3:
            raise ErroFluxo("o roteiro colado precisa de pelo menos 3 parágrafos (separe com uma linha em branco)")
        cfg = dict(perfil["estudio"]["llm"])
        if provedor:
            cfg["provedor"] = provedor
        if perfil.get("estilo_video", {}).get("somente_proprio"):
            prov = "local"
            titulo = str(ep.config.get("titulo") or ep.nome)[:70]
            dados = validar(mesclar_texto_usuario({
                "titulos":[titulo], "descricao":" ".join(pars_usuario)[:1000], "tags":[],
                "thumbnail":{"texto":" ".join(titulo.split()[:4]), "busca":""},
            }, pars_usuario))
        else:
            prov = provedor_disponivel(cfg)
            dados = _gerar_do_texto(ep, perfil, cfg, prov, pars_usuario)
        n = contar_palavras(dados)
        modelo = (cfg.get("codex_modelo") or "padrão da conta") if prov == "codex" else (
            cfg.get("ollama_modelo") if prov == "ollama" else cfg.get("modelo"))
        dados["_gerado"] = {"provedor": prov, "modelo": modelo,
                            "data": datetime.now().strftime("%Y-%m-%d %H:%M"),
                            "tema": (ep.config.get("estudio") or {}).get("tema"), "texto_do_usuario": True,
                            "palavras": n, "duracao_estimada_min": round(n / float(perfil["estudio"]["palavras_por_minuto"]), 1)}
        gravar_json(destino, dados)
        gravar_roteiro_txt(ep, dados, perfil, forcar=True)
        log(f"[roteiro] seu texto: {len(dados['paragrafos'])} parágrafos, {n} palavras -> roteiro.txt + roteiro.json")
        return dados
    if destino.exists() and not forcar:
        dados = validar(ler_json(destino))
        if _roteiro_txt_e_padrao(ep):
            gravar_roteiro_txt(ep, dados, perfil)
        log(f"[roteiro] usando roteiro.json existente ({contar_palavras(dados)} palavras; --forcar para gerar outro)")
        return dados
    est = ep.config.get("estudio") or {}
    tema = tema or est.get("tema")
    referencia = referencia or est.get("referencia")
    duracao_min = duracao_min or est.get("duracao_min")
    if not tema and not referencia:
        raise ErroFluxo("informe o tema (--tema) ou um vídeo para modelar (--referencia)")
    cfg = dict(perfil["estudio"]["llm"])
    if provedor:
        cfg["provedor"] = provedor
    ref_info = None
    if referencia:
        from .youtube import ler_video
        log(f"[roteiro] lendo a referência {referencia} (sem baixar vídeo)")
        ref_info = ler_video(referencia, ep.trabalho / "leitura")
    sistema, pedido, m = montar_pedido(perfil, tema, ref_info, duracao_min, titulos_do_canal(perfil["nome"], ep.nome))
    prov = provedor_disponivel(cfg)
    if prov == "manual":
        p = _pedido_manual(ep, sistema, pedido)
        raise ErroFluxo(f"sem LLM disponível. Defina ANTHROPIC_API_KEY no .env do projeto, abra o Ollama, "
                        f"ou responda o pedido em {p} salvando roteiro.json no episódio")
    log(f"[roteiro] gerando com {prov}: ~{m['palavras']} palavras ({m['duracao_min']:g} min a {m['ppm']:g} ppm)")
    tentativas = 2 if prov == "ollama" else 1
    for k in range(tentativas):
        try:
            dados = validar(chamar_llm(sistema, pedido, ESQUEMA_ROTEIRO, cfg, prov))
            break
        except ErroFluxo as e:
            if k == tentativas - 1:
                raise
            log(f"[roteiro] resposta inválida ({e}); tentando de novo")
    dados = aplicar_melhor_gancho(dados)
    n = contar_palavras(dados)
    if n < m["palavras"] * 0.6:
        log(f"[roteiro] AVISO: {n} palavras (alvo {m['palavras']}): o vídeo ficará com ~{n / m['ppm']:.1f} min")
    modelo_usado = {"claude": cfg.get("modelo"), "claude-code": cfg.get("claude_code_modelo") or "padrão do plano",
                    "codex": cfg.get("codex_modelo") or "padrão da conta",
                    "ollama": cfg.get("ollama_modelo")}.get(prov)
    dados["_gerado"] = {"provedor": prov, "modelo": modelo_usado,
                        "data": datetime.now().strftime("%Y-%m-%d %H:%M"), "tema": tema, "referencia": referencia,
                        "palavras": n, "duracao_estimada_min": round(n / m["ppm"], 1)}
    gravar_json(destino, dados)
    gravar_roteiro_txt(ep, dados, perfil, forcar=True)
    log(f"[roteiro] {len(dados['paragrafos'])} parágrafos, {n} palavras -> {ep.roteiro.name} + roteiro.json")
    return dados
