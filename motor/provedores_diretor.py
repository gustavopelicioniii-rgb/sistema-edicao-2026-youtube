"""Contrato da story 3.4. Cada produção compartilha uma única SessaoDiretor."""
import json
import os
import shutil
import subprocess
import threading
import time

from .adaptadores_diretor import ADAPTADORES
from .config import chave
from .roteirista import claude_code_cli
from .util import ErroFluxo


DESTINOS = {"algoritmo": "Motor local", "ollama": "Ollama local (127.0.0.1:11434)",
            "openai": "OpenAI API", "claude": "Anthropic API",
            "claude-code": "Anthropic via Claude Code", "codex": "OpenAI via Codex CLI"}


def provedores(*, codex_validado=False):
    """Estado da configuração local. A sondagem do modelo é explícita em testar()."""
    exe = shutil.which("codex")
    configurado = {"algoritmo": True, "ollama": True, "openai": bool(chave("OPENAI_API_KEY")),
                   "claude": bool(chave("ANTHROPIC_API_KEY")),
                   "claude-code": bool(claude_code_cli() and not os.getenv("CLAUDECODE")),
                   "codex": bool(codex_validado is True and exe and not exe.lower().endswith((".cmd", ".bat")))}
    return [{"id": p, "destino": destino, "configurado": configurado[p],
             "externo": p not in ("algoritmo", "ollama")} for p, destino in DESTINOS.items()]


def _miniaturas(pacote, economico):
    if economico:
        return []
    dados = pacote.get("miniaturas", [])
    if not isinstance(dados, (list, tuple)):
        raise ErroFluxo("miniaturas deve ser uma lista.")
    imagens = []
    for item in dados:
        if isinstance(item, bytes) and item.startswith(b"\xff\xd8\xff"):
            mime = "image/jpeg"
        elif isinstance(item, bytes) and item.startswith(b"\x89PNG\r\n\x1a\n"):
            mime = "image/png"
        else:
            raise ErroFluxo("Forneça miniaturas JPEG ou PNG em bytes.")
        imagens.append((mime, item))
    return imagens


class SessaoDiretor:
    def __init__(self, provedor, *, max_chamadas, max_imagens, consentimento=None,
                 economico=False, modelo=None, codex_validado=False):
        if provedor not in DESTINOS:
            raise ErroFluxo("Provedor de edição desconhecido.")
        if any(type(n) is not int or n < 0 for n in (max_chamadas, max_imagens)):
            raise ErroFluxo("Os tetos devem ser inteiros não negativos.")
        self.provedor = provedor
        self.max_chamadas = max_chamadas
        self.max_imagens = max_imagens
        self.consentimento = dict(consentimento or {})
        self.economico = economico
        self.modelo = modelo
        self.codex_validado = codex_validado
        self.chamadas = self.imagens = 0
        self._lock = threading.Lock()

    def estimar(self, pacotes):
        contagens = [] if self.provedor == "algoritmo" else [
            len(_miniaturas(p, self.economico)) for p in pacotes]
        chamadas, imagens = len(contagens), sum(contagens)
        com_visao = sum(1 for n in contagens if n)
        with self._lock:
            cabe = (chamadas + self.chamadas <= self.max_chamadas and
                    imagens + self.imagens <= self.max_imagens)
        return {"provedor": self.provedor, "destino": DESTINOS[self.provedor],
                "chamadas": chamadas, "imagens": imagens, "chamadas_texto": chamadas - com_visao,
                "chamadas_visao": com_visao, "cabe": cabe}

    def dirigir(self, pacote):
        if self.provedor == "algoritmo":
            raise ErroFluxo("Use a montagem local por algoritmo.")
        if self.provedor == "codex" and self.codex_validado is not True:
            raise ErroFluxo("Codex aguarda validação local do login e do uso pelo operador.")
        if not isinstance(pacote, dict) or not isinstance(pacote.get("pedido"), dict):
            raise ErroFluxo("O pacote deve conter pedido editorial em formato de objeto.")
        esquema, sistema = pacote.get("esquema"), pacote.get("sistema")
        if not isinstance(esquema, dict) or not isinstance(sistema, str):
            raise ErroFluxo("Informe o esquema de saída e a instrução do passe.")
        imagens = _miniaturas(pacote, self.economico)
        if self.provedor != "ollama":
            c = self.consentimento
            if (c.get("provedor") != self.provedor or c.get("texto") is not True or
                    (imagens and c.get("imagens") is not True)):
                raise ErroFluxo("Falta consentimento para os dados e o destino deste passe.")
        try:
            texto = json.dumps({"pedido": pacote["pedido"], "esquema": esquema},
                               ensure_ascii=False, allow_nan=False)
        except (ValueError, TypeError) as e:
            raise ErroFluxo("Pedido ou esquema incompatível com JSON.") from e
        with self._lock:
            if self.chamadas >= self.max_chamadas or self.imagens + len(imagens) > self.max_imagens:
                raise ErroFluxo("Teto por vídeo atingido.")
            self.chamadas += 1
            self.imagens += len(imagens)
        try:
            resultado = ADAPTADORES[self.provedor](
                sistema + "\nDevolva apenas um objeto JSON conforme o esquema.", texto, imagens, self.modelo)
        except (OSError, subprocess.SubprocessError, LookupError, TypeError, ValueError) as e:
            raise ErroFluxo("Transporte indisponível ou resposta inválida do diretor.") from e
        if not isinstance(resultado, dict):
            raise ErroFluxo("A resposta do diretor deve ser um objeto JSON.")
        return resultado

    def testar(self):
        inicio = time.monotonic()
        if self.provedor != "algoritmo":
            r = self.dirigir({"sistema": "Responda com ok igual a true.", "pedido": {},
                              "esquema": {"type": "object", "properties": {"ok": {"type": "boolean"}},
                                          "required": ["ok"]}})
            if r.get("ok") is not True:
                raise ErroFluxo("Resposta de teste inválida.")
        return {"provedor": self.provedor, "tempo_ms": round((time.monotonic() - inicio) * 1000)}

