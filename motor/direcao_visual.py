"""Direção local baseada na fala e na procedência registrada das fontes."""
from __future__ import annotations

import re
from bisect import bisect_left, bisect_right
from collections import defaultdict, deque
from dataclasses import dataclass, replace
from math import isfinite

from .estilos_video import ESTILOS_COM_COLAGEM, ESTILOS_COM_DIRECAO_VISUAL
from .habilidades import preparar_item
from .util import ErroFluxo

VERSAO = 1
_RESPIRO_CORTE = .35
_ADIAR_MAX = .8  # quanto um número pode atrasar para caber no take seguinte (estilos de corte rápido)

_NAVIO_FLUTUA = re.compile(r"\b(?:navio|barco|embarcação|cargueiro) flutua\b|\b(?:ship|boat) floats\b", re.I)
_EQUILIBRIO = re.compile(
    r"\bempuxo (?:da água )?equilibra o peso\b|\bpeso (?:do (?:navio|barco) )?é igual ao empuxo\b"
    r"|\bpeso (?:dele )?puxa (?:para|pra) baixo e a água empurra (?:para|pra) cima com a mesma força\b"
    r"|\bbuoyancy balances (?:its |the )?weight\b|\bweight is equal to (?:the )?buoyant force\b", re.I,
)
_CONTRASTE_FLUTUACAO = re.compile(
    r"\b(?P<navio>navio|cargueiro|barco) de aço (?:(?:consegue|consere|pode) )?flutua(?:r)?\b"
    r"[^.!?]{0,44}\b(?P<parafuso>parafuso) de aço afunda\b", re.I,
)
_ANO = re.compile(
    r"\b(?:em|desde|até|in|since|until|by)\s+((?:1[0-9]|20)[0-9]{2})\b"
    r"(?![.,:/-]\d|\s*(?:%|km\b|kg\b|metros?\b|pessoas\b|toneladas?\b|tons?\b"
    r"|years?\b|anos\b|mil\b|million\b|milhões\b|dólares\b|dollars\b))", re.I,
)
_EVENTO = re.compile(r"[,\s]+([^,;.!?]+)(?=[,;.!?]|$)")
_ACERVO = re.compile(
    r"\b(?:arquivos?|archives?|archival|cinemateca|hemeroteca|biblioteca nacional|library of congress)\b",
    re.I,
)
_UNIDADE = (
    r"%|por cento\b|percent\b|toneladas?\b|tonnes?\b|tons?\b|kg\b|quilos?\b|"
    r"quilogramas?\b|quilômetros?\b|kilometers?\b|km\b|metros?\b|met(?:ers?|res?)\b|"
    r"litros?\b|lit(?:ers?|res?)\b|anos\b|years\b|gotas?\b|drops?\b|pessoas\b|people\b"
)
_CARDINAIS = {
    "um": 1, "uma": 1, "dois": 2, "duas": 2, "três": 3, "quatro": 4, "cinco": 5, "seis": 6,
    "sete": 7, "oito": 8, "nove": 9, "dez": 10, "onze": 11, "doze": 12, "treze": 13, "catorze": 14,
    "quatorze": 14, "quinze": 15, "dezesseis": 16, "dezessete": 17, "dezoito": 18, "dezenove": 19,
    "vinte": 20, "trinta": 30, "quarenta": 40, "cinquenta": 50, "sessenta": 60, "setenta": 70,
    "oitenta": 80, "noventa": 90, "cem": 100, "cento": 100,
    "duzentos": 200, "trezentos": 300, "quatrocentos": 400, "quinhentos": 500, "seiscentos": 600,
    "setecentos": 700, "oitocentos": 800, "novecentos": 900,
}
_CARDINAIS.update({n[:-2] + "as": v for n, v in list(_CARDINAIS.items()) if v >= 200})
_ESCALAS = {"mil": 1000, "milhão": 1000000, "milhões": 1000000, "thousand": 1000, "million": 1000000}
_ALGARISMOS = r"(?:\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d+)?)"
_CARDINAL = "|".join(sorted(_CARDINAIS, key=len, reverse=True))
_ESCALA = "|".join(_ESCALAS)
_QUANTIDADE = re.compile(
    rf"(?<![\w.,/+−-])(?P<rotulo>(?:(?:mais de|menos de|cerca de|até|quase|pelo menos|"
    rf"aproximadamente|more than|less than|about|up to|nearly|at least)\s+)?"
    rf"(?P<numero>-?{_ALGARISMOS}(?:\s+(?:{_ESCALA}))?|"
    rf"(?:{_CARDINAL})(?:\s+e\s+(?:{_CARDINAL})){{0,2}}(?:\s+(?:{_ESCALA}))?|(?:{_ESCALA}))"
    rf"\s*(?:{_UNIDADE}))", re.I,
)
_CONTEXTO_NUMERICO = re.compile(
    rf"(?:\b(?:entre|between|menos|minus|uns|alguns)\s+|\d[.,:/-]\s*|"
    rf"\b(?:{_ALGARISMOS}|{_CARDINAL}|{_ESCALA})(?:\s*(?:{_UNIDADE}))?"
    rf"\s*(?:[-–—]|\b(?:e|a|até|and|to)\b)\s*)$", re.I,
)
_SEGUE_INTERVALO = re.compile(
    rf"\s+(?:e|a|até|and|to)\s+(?:\d|(?:{_CARDINAL}|{_ESCALA})\b)", re.I,
)


@dataclass
class Proposta:
    inicio: float
    habilidade: str
    props: dict
    evidencia: dict
    duracao: float = 0  # 0 indica sobreposição no take existente.


class Fala:
    def __init__(self, palavras: list[dict], origem: str):
        self.palavras = palavras
        self.origem = origem
        self.inicios, self.fins = [], []
        posicao = 0
        for palavra in palavras:
            self.inicios.append(posicao)
            posicao += len(palavra["p"])
            self.fins.append(posicao)
            posicao += 1
        self.texto = " ".join(w["p"] for w in palavras)

    def evidencia(self, a: int, b: int) -> dict:
        primeira = self.palavras[bisect_right(self.fins, a)]
        ultima = self.palavras[bisect_left(self.inicios, b) - 1]
        return {"origem": self.origem, "texto": self.texto[a:b],
                "inicio": primeira["inicio"], "fim": ultima["fim"]}


def _falas(paragrafos, inicios, fins, palavras, duracao, tempos_exatos):
    reais = []
    for palavra in palavras:
        texto, a, b = palavra.get("p"), palavra.get("inicio"), palavra.get("fim")
        if (isinstance(texto, str) and texto.strip() and type(a) in (int, float)
                and type(b) in (int, float) and 0 <= a <= b and isfinite(b) and a < duracao):
            reais.append({"p": texto.strip(), "inicio": a, "fim": min(b, duracao)})
    if reais:
        return [Fala(sorted(reais, key=lambda w: w["inicio"]), "transcricao")]
    origem = "roteiro_paragrafo" if tempos_exatos else "roteiro_estimado"
    falas = []
    for par, a, b in zip(paragrafos, inicios, fins):
        tokens = par["texto"].split()
        b = min(b, duracao)
        if tokens and b > a:
            passo = (b - a) / len(tokens)
            falas.append(Fala([{"p": t, "inicio": round(a + i * passo, 3),
                                "fim": round(a + (i + 1) * passo, 3)}
                               for i, t in enumerate(tokens)], origem))
    return falas


def _valor(numero, idioma):
    partes = numero.lower().split()
    escala = _ESCALAS.get(partes[-1], 1)
    if escala != 1:
        partes.pop()
    coeficiente = " ".join(partes)
    if not partes:
        return escala
    if not re.fullmatch(_ALGARISMOS, coeficiente.removeprefix("-")):
        return escala * sum(_CARDINAIS[p] for p in partes if p != "e")
    if idioma.startswith("en"):
        coeficiente = coeficiente.replace(",", "")
    elif "," in coeficiente or re.fullmatch(r"-?\d{1,3}(?:\.\d{3})+", coeficiente):
        coeficiente = coeficiente.replace(".", "").replace(",", ".")
    return escala * float(coeficiente)


def _numeros(fala, idioma):
    for m in _QUANTIDADE.finditer(fala.texto):
        if (_CONTEXTO_NUMERICO.search(fala.texto[max(0, m.start() - 50):m.start()])
                or _SEGUE_INTERVALO.match(fala.texto, m.end())):
            continue
        valor = _valor(m["numero"], idioma)
        rotulo = m["rotulo"]
        if abs(valor) > 1_000_000_000 or len(rotulo) > 52:
            continue
        evidencia = fala.evidencia(*m.span("rotulo"))
        yield Proposta(evidencia["inicio"], "numero_grande", {"valor": valor, "rotulo": rotulo}, evidencia)


def _empuxos(fala):
    for m in _EQUILIBRIO.finditer(fala.texto):
        janela_a, janela_b = max(0, m.start() - 110), min(len(fala.texto), m.end() + 110)
        navio = _NAVIO_FLUTUA.search(fala.texto, janela_a, janela_b)
        if not navio:
            continue
        evidencia = fala.evidencia(min(navio.start(), m.start()), max(navio.end(), m.end()))
        if evidencia["fim"] - evidencia["inicio"] > 12:
            continue
        nome_empuxo = re.search(r"empuxo|buoyancy|buoyant force", m[0], re.I)
        empuxo = nome_empuxo[0] if nome_empuxo else "Empuxo"
        peso = re.search(r"peso|weight", m[0], re.I)[0]
        ancora = fala.evidencia(*m.span())["inicio"]
        yield Proposta(ancora, "empuxo", {"titulo": navio[0], "empuxo": empuxo, "peso": peso,
                                         "contexto": m[0]}, evidencia, 4.5)


def _contrastes(fala):
    for m in _CONTRASTE_FLUTUACAO.finditer(fala.texto):
        evidencia = fala.evidencia(*m.span())
        if evidencia["inicio"] < 8 and evidencia["fim"] - evidencia["inicio"] <= 12:
            yield Proposta(evidencia["inicio"], "contraste_flutuacao",
                           {"navio": m["navio"].capitalize(), "objeto": m["parafuso"].capitalize()}, evidencia, 4)


def _cronologias(falas):
    anterior = None
    for fala in falas:
        for m in _ANO.finditer(fala.texto):
            atual = fala.evidencia(*m.span())
            marco = {"data": m[1]}
            evento = _EVENTO.match(fala.texto, m.end())
            if evento:
                trecho = evento[1].strip()
                if len(trecho) <= 60 and len(trecho.split()) >= 3 and not _ANO.search(trecho):
                    marco["texto"] = trecho
                    atual = fala.evidencia(m.start(), evento.end())
            if anterior:
                primeiro, marco_anterior = anterior
                if marco["data"] > marco_anterior["data"] and atual["inicio"] - primeiro["inicio"] <= 18:
                    evidencia = {"origem": atual["origem"], "inicio": primeiro["inicio"],
                                 "fim": atual["fim"], "trechos": [primeiro, atual]}
                    yield Proposta(atual["inicio"], "linha_do_tempo", {"marcos": [marco_anterior, marco]}, evidencia, 3.8)
            anterior = atual, marco


def _arquivo(fid, fontes, metadados):
    registrada = fontes.get(fid, {})
    ficha = metadados.get(fid, {})
    if (not fid or fid.startswith("ia_")
            or ficha.get("provedor") in ("ia", "pexels", "pixabay")):
        return None
    for campo, nome in (("midia.origem", ficha.get("origem")), ("fonte.canal", registrada.get("canal")),
                        ("fonte.origem", registrada.get("origem"))):
        if isinstance(nome, str) and 1 <= len(nome.strip()) <= 48 and _ACERVO.search(nome):
            props = {"nome": nome.strip()}
            titulo = registrada.get("titulo_original")
            if isinstance(titulo, str) and 1 <= len(titulo.strip()) <= 72:
                props["descricao"] = titulo.strip()
            return props, {"origem": "metadados", "fonte": fid, "campo": campo, "texto": nome.strip()}
    return None


def _propostas(itens, falas, estilo, idioma, arquivos):
    if estilo == "explicador-visual":
        for fala in falas:
            yield from _contrastes(fala)
            yield from _empuxos(fala)
            yield from _numeros(fala, idioma)
    else:
        for item in itens:
            if item.get("fonte") in arquivos:
                props, evidencia = arquivos[item["fonte"]]
                yield Proposta(item["inicio"], "legenda_nome", props, evidencia)
        for fala in falas:  # números grandes: só entram nos estilos que liberam "numero_grande" com limite
            yield from _numeros(fala, idioma)
    yield from _cronologias(falas)


def _colagens(itens, paragrafos, fontes, metadados, arquivos):
    ultimo = -25
    vistos = set()
    for item in itens:
        fid = item.get("fonte")
        par = item.get("paragrafo") or 0
        if (item["tipo"] != "clipe" or not 1 <= par <= len(paragrafos) or par in vistos
                or fid in arquivos or item.get("revisar") or item["inicio"] - ultimo < 25
                or not 3.05 <= item["fim"] - item["inicio"] <= 6.9
                or item["saida"] > fontes.get(fid, {}).get("duracao", 0) + .001):
            continue
        dire = next((d for d in paragrafos[par - 1]["diretivas"] if d["nome"] == "destaque"), {})
        args = dire.get("args") or []
        props = dict(zip(("texto", "selo", "fonte"), (s.strip() for s in args[:3])))
        props = {k: texto for k, texto in props.items() if texto}
        ficha = metadados.get(fid, {})
        if ficha.get("editorial_ilustracao") or ficha.get("gerada_por_ia") or fid.startswith("ia_"):
            props.setdefault("fonte", "Ilustração")
        evidencia = {"origem": "roteiro_paragrafo", "texto": props.get("texto") or "Imagem de apoio",
                     "inicio": item["inicio"], "fim": item["fim"]}
        yield Proposta(item["inicio"], "colagem_editorial", props, evidencia)
        vistos.add(par)
        ultimo = item["inicio"]


def _protegido(item, manuais, metadados):
    ficha = metadados.get(item.get("fonte"), {})
    return (item["tipo"] != "clipe" or item.get("selecao") == "manual"
            or item.get("paragrafo") in manuais or ficha.get("catalogo_id") or ficha.get("automatico") is False)


def _fatia(item, inicio, fim, id_):
    velocidade = item.get("velocidade") or 1
    entrada = item["entrada"] + (inicio - item["inicio"]) * velocidade
    return {**item, "id": id_, "inicio": inicio, "fim": fim, "entrada": round(entrada, 3),
            "saida": round(entrada + (fim - inicio) * velocidade, 3)}


def _motion(proposta, base, id_, inicio, fim, fontes, fundo=None):
    props = dict(proposta.props)
    midias = {}
    if fundo:
        props["entrada_texto_s"] = round(proposta.inicio - inicio, 3)
        midias["fundo"] = {"fonte": base["fonte"], "entrada": base["entrada"]}
    item = {"id": id_, "tipo": "motion", "habilidade": proposta.habilidade, "inicio": inicio, "fim": fim,
            "paragrafo": base["paragrafo"], "props": props, "midias": midias, "origem": "automatica",
            "revisar": bool(fundo and base.get("revisar")),
            "motivo": base["motivo"] if fundo and base.get("revisar") else "Direção visual automática",
            "direcao_visual": {"evidencia": proposta.evidencia, "ancora_s": proposta.inicio}}
    # O render faz a mesma validação e conversão de props. A timeline guarda as props públicas.
    item["template"] = preparar_item(item, fontes)["template"]
    return item


def _sobrepor(proposta, item, fontes, velocidade):
    limite = fontes.get(item["fonte"], {}).get("duracao", 0)
    if (item["fim"] - proposta.inicio < 1.4 - 1e-6 or item["fim"] - item["inicio"] > 12
            or item.get("velocidade", velocidade) != 1 or item["saida"] > limite + .001):
        return None
    return _motion(proposta, item, item["id"], item["inicio"], item["fim"], fontes, fundo=True)


def _inserir(proposta, itens, pos, fontes, permite_substituir, id_):
    base = itens[pos]
    inicio = round(proposta.inicio, 3)
    if inicio - base["inicio"] < _RESPIRO_CORTE:
        inicio = base["inicio"]
    alvo = round(inicio + proposta.duracao, 3)
    ultimo = pos
    while (itens[ultimo]["fim"] < alvo and ultimo + 1 < len(itens)
           and itens[ultimo + 1]["paragrafo"] == base["paragrafo"]
           and itens[ultimo + 1]["inicio"] == itens[ultimo]["fim"]
           and permite_substituir(itens[ultimo + 1])):
        ultimo += 1
    fim_base = itens[ultimo]["fim"]
    fim = fim_base if fim_base - alvo < _RESPIRO_CORTE else alvo
    minimo = 2.05 if proposta.habilidade == "empuxo" else 2.6
    if fim - inicio < minimo:
        return None
    grupo = []
    if inicio > base["inicio"]:
        grupo.append(_fatia(base, base["inicio"], inicio, base["id"]))
    grupo.append(_motion(proposta, base, id_, inicio, fim, fontes))
    if fim < fim_base:
        final = itens[ultimo]
        resto_id = id_ + "_fim" if grupo[0]["id"] == final["id"] else final["id"]
        grupo.append(_fatia(final, fim, fim_base, resto_id))
    return ultimo, grupo


def aplicar(timeline, perfil, *, paragrafos, inicios, fins, palavras, duracao_voz,
            tempos_exatos, fontes, metadados, manuais):
    """Insere motion no fluxo existente, com evidência auditável por item."""
    estilo = perfil.get("estilo_video") or {}
    id_estilo = estilo.get("id")
    if id_estilo not in ESTILOS_COM_DIRECAO_VISUAL or timeline.get("sincronizado"):
        return timeline
    if timeline.get("direcao_visual"):
        return timeline
    resultado = {**timeline, "direcao_visual": {"versao": VERSAO, "estilo": id_estilo, "motor": "algoritmo"}}
    # O render de motion é mudo. Preservar a faixa dos clipes quando ela faz parte da edição.
    if timeline.get("audio_fontes"):
        return resultado
    itens = list(timeline["video"])
    arquivos = {}
    if id_estilo in ("documentario-arquivo", "documentario-vox"):
        for fid in fontes:
            arquivo = _arquivo(fid, fontes, metadados)
            if arquivo:
                arquivos[fid] = arquivo
    falas = _falas(paragrafos, inicios, fins, palavras, duracao_voz, tempos_exatos)
    propostas = list(_propostas(itens, falas, id_estilo, timeline["idioma"], arquivos))
    if id_estilo in ESTILOS_COM_COLAGEM:
        livres = [item for item in itens if not _protegido(item, manuais, metadados)]
        propostas.extend(_colagens(livres, paragrafos, fontes, metadados, arquivos))
    propostas.sort(key=lambda p: p.inicio)
    limites = estilo.get("limites_por_minuto", {})
    habilidades = estilo.get("habilidades", [])
    ocorrencias = defaultdict(deque)
    arquivos_exibidos = set()
    velocidade = float(perfil.get("efeitos", {}).get("velocidade") or 1)

    def permite_substituir(item):
        return item.get("fonte") not in arquivos and not _protegido(item, manuais, metadados)

    ids = {i["id"] for i in itens}
    proximo_id = 1
    for proposta in propostas:
        hab = proposta.habilidade
        recentes = ocorrencias[hab]
        while recentes and proposta.inicio - recentes[0] >= 60:
            recentes.popleft()
        if hab not in habilidades or len(recentes) >= limites.get(hab, 0):
            continue
        pos = bisect_right(itens, proposta.inicio, key=lambda i: i["inicio"]) - 1
        if pos < 0:
            continue
        base = itens[pos]
        if proposta.inicio >= base["fim"] or _protegido(base, manuais, metadados):
            continue
        fid = base.get("fonte")
        if hab == "legenda_nome" and fid in arquivos_exibidos:
            continue
        try:
            if proposta.duracao:
                if not permite_substituir(base):
                    continue
                id_ = f"dv{proximo_id:03d}"
                while id_ in ids or id_ + "_fim" in ids:
                    proximo_id += 1
                    id_ = f"dv{proximo_id:03d}"
                insercao = _inserir(proposta, itens, pos, fontes, permite_substituir, id_)
                if not insercao:
                    continue
                ultimo, grupo = insercao
                itens[pos:ultimo + 1] = grupo
                ids.update(i["id"] for i in grupo)
                proximo_id += 1
            else:
                sobreposicao = _sobrepor(proposta, base, fontes, velocidade)
                seguinte = itens[pos + 1] if pos + 1 < len(itens) else None
                if (not sobreposicao and seguinte and 0 <= seguinte["inicio"] - proposta.inicio <= _ADIAR_MAX
                        and not _protegido(seguinte, manuais, metadados)):
                    # corte rápido: o take acabou logo depois da fala; o número entra no take seguinte
                    pos, base = pos + 1, seguinte
                    sobreposicao = _sobrepor(replace(proposta, inicio=seguinte["inicio"]), base, fontes, velocidade)
                if not sobreposicao:
                    continue
                itens[pos] = sobreposicao
                if hab == "legenda_nome":
                    arquivos_exibidos.add(fid)
        except ErroFluxo:
            # Quando a habilidade não aceita a proposta, fica o take escolhido pela montagem.
            continue
        recentes.append(proposta.inicio)
    return {**resultado, "video": itens}
