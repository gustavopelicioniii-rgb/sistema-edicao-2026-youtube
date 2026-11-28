"""Ganchos: as 21 fórmulas e a nota de gancho do youtube-agent-skill (MIT, Jake Schincariol), adaptadas para pt-BR.

A nota tem 5 propriedades de 0 a 100 (especificidade, fala com você, o que está em jogo, curiosidade, tamanho) e o
veredito é 60% a média + 40% a pior delas: um gancho com quatro pontos fortes e um morto vaza pelo morto.
Como no original: nota baixa é motivo para olhar de novo; nota alta não é promessa de audiência.
Créditos e licença: motor/dados/LICENCA_youtube-agent-skill.txt.
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

DADOS = Path(__file__).resolve().parent / "dados" / "ganchos_youtube_agent_skill.json"

# id da fórmula original -> (nome em português, forma)
FORMULAS_PT = {
    "the-statistic": ("O número", "um dado que o espectador não sabia, dito sem rodeio, e a consequência"),
    "someone-elses-result": ("O resultado de alguém", "o resultado de uma pessoa, empresa ou lugar real, e depois como aconteceu"),
    "the-mistake": ("O erro", "o erro que o espectador provavelmente está cometendo agora"),
    "contrarian-flip": ("A virada", "diga o que todo mundo acredita e mostre por que está errado"),
    "the-reveal": ("A revelação", "prometa mostrar algo específico e mostre"),
    "the-superlative": ("O superlativo", "o maior, o pior ou o mais rápido de uma categoria"),
    "the-clock": ("O relógio", "a resposta tem prazo: em quanto tempo acontece"),
    "i-tried-it": ("Eu testei", "uma experiência em primeira pessoa, com o custo dito"),
    "the-question": ("A pergunta", "a pergunta exata que a pessoa digitaria na busca"),
    "the-before-after": ("Antes e depois", "dois estados e um corte entre eles"),
    "the-teardown": ("A desmontagem", "abrir uma coisa real por dentro, em público"),
    "the-stack": ("A combinação", "duas coisas conhecidas juntas num resultado"),
    "the-warning": ("O alerta", "um custo que o espectador está prestes a pagar"),
    "the-list": ("A lista", "um conjunto contado, com o número já na primeira frase"),
    "the-receipt": ("A prova", "mostre a prova primeiro, explique depois"),
    "the-insider": ("Os bastidores", "algo que só quem está dentro sabe"),
    "the-impossible": ("O impossível", "afirme algo que parece mentira e prove"),
    "the-comparison": ("A comparação", "duas opções com nome, uma vence"),
    "the-origin": ("A origem", "de onde um resultado veio de verdade"),
    "the-deadline": ("O prazo", "algo vai mudar numa data"),
    "the-direct-address": ("Fala direta", "chame o espectador certo nas primeiras seis palavras"),
}

REGRAS_PT = [
    "Confirme o título na primeira frase: gancho que ignora o próprio título faz a pessoa sair aos 8 segundos.",
    "Uma ideia só. Gancho com duas promessas não cumpre nenhuma.",
    "Específico vence grande: um número, um nome ou uma data valem mais que 'enorme' ou 'incrível'.",
    "Abra uma pergunta que o espectador não consegue fechar sozinho e prove que a resposta vem no vídeo.",
    "Nunca comece se apresentando nem pedindo inscrição.",
]


def formulas_originais() -> list[dict]:
    return json.loads(DADOS.read_text(encoding="utf-8"))["hooks"]


def lista_para_prompt() -> str:
    return "\n".join(f"  - {fid}: {nome} — {forma}" for fid, (nome, forma) in FORMULAS_PT.items())


def _norm(t: str) -> str:
    return unicodedata.normalize("NFKD", t.lower()).encode("ascii", "ignore").decode()


def palavras(t: str) -> list[str]:
    return re.findall(r"[a-z0-9%$]+", _norm(t))


def _conjunto(*ws: str) -> set[str]:
    return {_norm(w) for w in ws}


ENCHIMENTO = _conjunto("basicamente", "literalmente", "tipo", "realmente", "muito", "entao", "pessoal", "galera", "ola",
                       "oi", "bem", "vindo", "vindos", "hoje", "video", "inscreva", "canal",
                       "basically", "actually", "literally", "just", "really", "very", "guys", "hey", "welcome",
                       "today", "subscribe", "channel")
VAGAS = _conjunto("incrível", "incríveis", "inacreditável", "insano", "louco", "absurdo", "chocante", "segredo",
                  "segredos", "poderoso", "definitivo", "melhor", "revolucionário", "épico", "surreal", "fantástico",
                  "amazing", "incredible", "insane", "crazy", "huge", "massive", "secret", "ultimate", "best")
NUMEROS = _conjunto("cem", "cento", "mil", "milhão", "milhões", "bilhão", "bilhões", "trilhão", "dúzia", "metade",
                    "dobro", "triplo", "metros", "quilômetros", "toneladas", "quilos", "litros", "graus", "século",
                    "séculos", "anos", "meses", "dias", "horas", "minutos", "segundos", "percent", "%")
VOCE = _conjunto("você", "vocês", "seu", "sua", "seus", "suas", "te", "contigo", "you", "your", "yourself")
EM_JOGO = _conjunto("perder", "perdeu", "perde", "perdem", "desperdiçar", "erro", "errado", "erra", "falhar", "falha",
                    "quebrar", "quebrou", "custo", "custa", "custou", "risco", "pare", "nunca", "morrer", "morte",
                    "morreu", "perigo", "perigoso", "afundar", "afunda", "acabar", "acabou", "fim",
                    "lose", "lost", "waste", "fail", "risk", "never", "die", "dead", "stop")
CURIOSO = _conjunto("por", "como", "qual", "quais", "quando", "onde", "ate", "mas", "ninguém", "quase", "exceto",
                    "motivo", "razão", "verdade", "explica",
                    "why", "how", "what", "which", "until", "but", "nobody", "almost", "reason")
FECHA = re.compile(r"\b(porque|então|ou seja|because|so that|which means)\b", re.I)
DIGITO = re.compile(r"\d")

PROPRIEDADES = ("especificidade", "fala_com_voce", "em_jogo", "curiosidade", "tamanho")
COMO_MELHORAR = {
    "especificidade": "troque um adjetivo por um número, um nome ou uma data",
    "fala_com_voce": "diga 'você' nas seis primeiras palavras",
    "em_jogo": "diga o que a pessoa perde se continuar sem saber disso",
    "curiosidade": "corte a metade da frase que já responde a pergunta",
    "tamanho": "de 9 a 24 palavras: leia em voz alta e pare onde acabar o fôlego",
}


def especificidade(t: str) -> int:
    w = palavras(t)
    if not w:
        return 0
    nums = len(DIGITO.findall(t)) // 2 + sum(1 for x in w if x in NUMEROS)
    s = 34 + min(nums, 3) * 22 - sum(1 for x in w if x in VAGAS) * 16 - sum(1 for x in w if x in ENCHIMENTO) * 5
    s += min(18, 6 * sum(1 for x in t.split()[1:] if x[:1].isupper()))  # nomes próprios no meio da frase
    return max(0, min(100, s))


def fala_com_voce(t: str) -> int:
    w = palavras(t)
    n = sum(1 for x in w if x in VOCE)
    primeiro = 30 if any(x in VOCE for x in w[:6]) else 0
    return max(0, min(100, 26 + n * 20 + primeiro))


def em_jogo(t: str) -> int:
    w = palavras(t)
    n = sum(1 for x in w if x in EM_JOGO)
    concreto = 14 if DIGITO.search(t) or any(x in NUMEROS for x in w) else 0
    return max(0, min(100, 22 + n * 26 + concreto))


def curiosidade(t: str) -> int:
    w = palavras(t)
    n = sum(1 for x in w if x in CURIOSO)
    pergunta = 18 if "?" in t else 0
    fechada = -18 if FECHA.search(t) else 0  # gancho que se responde sozinho não deixa nada em aberto
    return max(0, min(100, 24 + n * 17 + pergunta + fechada))


def tamanho(t: str) -> int:
    n = len(palavras(t))
    if n == 0:
        return 0
    if 9 <= n <= 24:
        return 100
    if n < 9:
        return max(30, 100 - (9 - n) * 11)
    return max(10, 100 - (n - 24) * 7)


def abertura(texto: str, max_palavras: int = 28) -> str:
    """A parte do parágrafo que funciona como gancho falado: as primeiras frases, até ~10 segundos."""
    frases = re.split(r"(?<=[.!?…])\s+", texto.strip())
    out = []
    for f in frases:
        if out and len(" ".join(out + [f]).split()) > max_palavras:
            break
        out.append(f)
    return " ".join(out) or texto


def nota(texto: str) -> dict:
    t = abertura(texto)
    partes = {"especificidade": especificidade(t), "fala_com_voce": fala_com_voce(t), "em_jogo": em_jogo(t),
              "curiosidade": curiosidade(t), "tamanho": tamanho(t)}
    vals = list(partes.values())
    veredito = round(0.6 * (sum(vals) / len(vals)) + 0.4 * min(vals))
    fraca = min(partes, key=partes.get)
    return {"nota": veredito, "faixa": "forte" if veredito >= 72 else "boa" if veredito >= 55 else "fraca",
            "propriedades": partes, "mais_fraca": fraca, "como_melhorar": COMO_MELHORAR[fraca], "trecho": t}


def escolher(paragrafo: str, alternativas: list[dict], margem: int = 5) -> dict:
    """Dá nota ao 1º parágrafo e às versões alternativas; troca só se uma alternativa ganhar por 'margem' pontos."""
    original = {"formula": "original", "texto": paragrafo, **nota(paragrafo)}
    avaliadas = [{"formula": a.get("formula", ""), "texto": a["texto"], **nota(a["texto"])}
                 for a in alternativas if a.get("texto")]
    melhor = max(avaliadas, key=lambda a: a["nota"], default=None)
    escolhido = melhor if melhor and melhor["nota"] >= original["nota"] + margem else original
    return {"original": original, "alternativas": avaliadas, "escolhido": escolhido,
            "trocou": escolhido is not original}
