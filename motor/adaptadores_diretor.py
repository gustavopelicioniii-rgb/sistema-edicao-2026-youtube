"""Transportes do diretor. Uma invocação representa um passe autorizado."""
import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from .config import chave
from .rede import post_json
from .roteirista import claude_code_cli
from .util import ErroFluxo


def _blocos(texto, imagens):
    blocos = [{"type": "text", "text": texto}]
    for mime, dados in imagens:
        blocos.append({"type": "image", "source": {"type": "base64", "media_type": mime,
                       "data": base64.b64encode(dados).decode("ascii")}})
    return blocos


def _chave(nome):
    valor = chave(nome)
    if not valor:
        raise ErroFluxo(f"Configure {nome} para usar este provedor.")
    return valor


def claude(sistema, texto, imagens, modelo):
    corpo = {"model": modelo or "claude-opus-5-5", "max_tokens": 8192, "system": sistema,
             "messages": [{"role": "user", "content": _blocos(texto, imagens)}]}
    r = post_json("https://api.anthropic.com/v1/messages", corpo, {
        "x-api-key": _chave("ANTHROPIC_API_KEY"), "anthropic-version": "2023-06-01"
    }, tentativas=1)
    return json.loads("".join(b["text"] for b in r["content"] if b["type"] == "text"))


def openai(sistema, texto, imagens, modelo):
    partes = [{"type": "text", "text": texto}]
    for mime, dados in imagens:
        url = f"data:{mime};base64," + base64.b64encode(dados).decode("ascii")
        partes.append({"type": "image_url", "image_url": {"url": url}})
    corpo = {"model": modelo or "gpt-4o", "response_format": {"type": "json_object"},
             "messages": [{"role": "system", "content": sistema}, {"role": "user", "content": partes}]}
    r = post_json("https://api.openai.com/v1/chat/completions", corpo,
                  {"Authorization": "Bearer " + _chave("OPENAI_API_KEY")}, tentativas=1)
    return json.loads(r["choices"][0]["message"]["content"])


def ollama(sistema, texto, imagens, modelo):
    modelo = modelo or "gemma3:4b"
    if "cloud" in modelo.lower():
        raise ErroFluxo("Selecione um modelo instalado localmente no Ollama.")
    mensagem = {"role": "user", "content": texto}
    if imagens:
        mensagem["images"] = [base64.b64encode(d).decode("ascii") for _, d in imagens]
    r = post_json("http://127.0.0.1:11434/api/chat", {
        "model": modelo, "format": "json", "stream": False,
        "messages": [{"role": "system", "content": sistema}, mensagem]
    }, tentativas=1)
    return json.loads(r["message"]["content"])


def _executar(args, entrada, pasta):
    r = _rodar_cli(args, entrada, pasta, 300)
    if r.returncode:
        texto = (r.stderr + "\n" + r.stdout).lower()
        if any(s in texto for s in ("usage limit", "rate limit", "quota exceeded", "usage_limit_reached")):
            raise ErroFluxo("O plano chegou ao limite de uso. Aguarde a renovação da cota ou selecione outro motor.")
        raise ErroFluxo("CLI recusou o pedido. Confira o login oficial e o limite do plano.")
    return r.stdout


def _rodar_cli(args, entrada, pasta, timeout):
    # Executáveis oficiais autenticados pelo operador, sem chaves de API herdadas.
    env = {k: v for k, v in os.environ.items() if k.upper() not in {
        "OPENAI_API_KEY", "CODEX_API_KEY", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN",
        "ANTHROPIC_BASE_URL", "OPENAI_BASE_URL", "CLAUDE_CODE_USE_BEDROCK",
        "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY"}}
    try:
        return subprocess.run(args, input=entrada, cwd=pasta, env=env, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired as e:
        raise ErroFluxo("A operação no assistente excedeu o tempo de espera.") from e


def claude_code(sistema, texto, imagens, modelo):
    cmd = claude_code_cli()
    if not cmd or os.environ.get("CLAUDECODE"):
        raise ErroFluxo("Claude Code indisponível neste processo.")
    args = [*cmd, "-p", "--tools", "", "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
            "--no-session-persistence", "--max-turns", "1", "--input-format", "stream-json",
            "--output-format", "stream-json", "--verbose", "--system-prompt", sistema]
    if modelo:
        args.extend(["--model", modelo])
    evento = {"type": "user", "message": {"role": "user", "content": _blocos(texto, imagens)}}
    with tempfile.TemporaryDirectory() as pasta:
        saida = _executar(args, json.dumps(evento) + "\n", pasta)
    for linha in saida.splitlines():
        evento = json.loads(linha)
        if evento.get("type") == "result" and not evento.get("is_error"):
            return json.loads(evento["result"])
    raise ErroFluxo("Claude Code não concluiu o passe.")


def codex_executavel():
    exe = shutil.which("codex")
    return exe if exe and not exe.lower().endswith((".bat", ".cmd")) else None


def codex_login_status():
    exe = codex_executavel()
    if not exe:
        return "ausente"
    try:
        with tempfile.TemporaryDirectory() as pasta:
            r = _rodar_cli([exe, "login", "status"], None, pasta, 4)
    except (OSError, ErroFluxo):
        return "indisponivel"
    return "chatgpt" if r.returncode == 0 and "logged in using chatgpt" in (r.stdout + r.stderr).lower() else "login"


def codex(sistema, texto, imagens, modelo, *, esquema=None):
    exe = codex_executavel()
    if not exe:
        raise ErroFluxo("Instale o executável oficial do Codex.")
    with tempfile.TemporaryDirectory() as pasta:
        saida = Path(pasta, "resposta.json")
        args = [exe, "exec", "--ephemeral", "--ignore-user-config", "--skip-git-repo-check",
                "--sandbox", "read-only", "-c", 'forced_login_method="chatgpt"',
                "-c", "features.shell_tool=false", "-c", 'web_search="disabled"', "-o", str(saida)]
        if esquema is not None:
            caminho = Path(pasta, "esquema.json")
            caminho.write_text(json.dumps(esquema, ensure_ascii=False), encoding="utf-8")
            args.extend(["--output-schema", str(caminho)])
        if modelo:
            args.extend(["--model", modelo])
        for i, (mime, dados) in enumerate(imagens):
            extensao = "jpg" if mime == "image/jpeg" else "png"
            arquivo = Path(pasta, f"miniatura-{i}.{extensao}")
            arquivo.write_bytes(dados)
            args.extend(["--image", str(arquivo)])
        _executar([*args, "-"], sistema + "\n" + texto, pasta)
        try:
            resposta = json.loads(saida.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise ErroFluxo("O Codex não devolveu um roteiro no formato esperado.") from e
        if not isinstance(resposta, dict):
            raise ErroFluxo("O Codex não devolveu um objeto JSON.")
        return resposta


ADAPTADORES = {"claude": claude, "claude-code": claude_code, "openai": openai,
               "codex": codex, "ollama": ollama}

