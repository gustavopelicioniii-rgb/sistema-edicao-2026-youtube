"""Predefinições aplicadas em tempo de leitura, preservando os ajustes originais do canal."""
from copy import deepcopy
from .util import ErroFluxo, mesclar

MOTORES = ("algoritmo", "claude-code", "claude", "codex", "openai", "ollama")
ESTILOS_COM_DIRECAO_VISUAL = ("explicador-visual", "documentario-arquivo", "documentario-vox")

PRESETS = {
    "documentario-vox": dict(
        nome="Documentário / Vox", motor="algoritmo", somente_proprio=False,
        habilidades=["colagem_editorial", "legenda_nome", "linha_do_tempo", "cartao_titulo",
                     "cartao_data", "comparacao", "citacao_documento", "texto_cinetico", "numero_grande"],
        limites_por_minuto={"colagem_editorial": 2, "legenda_nome": 2, "linha_do_tempo": 1},
        legenda="discreta", tipografia="Georgia", mistura="canal"),
    "montagem-propria": dict(nome="Montagem com meu material", motor="algoritmo", somente_proprio=True,
        habilidades=["movimento","transicoes","cor","legenda_nome"], limites_por_minuto={}, textura="", trilha="",
        legenda="canal", tipografia="", lut="", mistura="propria"),
    "explicador-visual": dict(
        nome="Explicador visual", motor="algoritmo", somente_proprio=False,
        habilidades=["empuxo", "contraste_flutuacao", "linha_do_tempo", "numero_grande"],
        limites_por_minuto={"empuxo": 1, "contraste_flutuacao": 1, "linha_do_tempo": 1, "numero_grande": 3},
    ),
    "documentario-arquivo": dict(
        nome="Documentário de arquivo", motor="algoritmo", somente_proprio=False,
        habilidades=["legenda_nome", "linha_do_tempo"],
        limites_por_minuto={"legenda_nome": 3, "linha_do_tempo": 1},
    ),
}

# legendas: como o canal, em blocos, palavra destacada (karaokê), discretas (minimalistas) ou desligadas
LEGENDAS = ("canal", "bloco", "palavra", "discreta", "desligada")


def opcoes(d):
    out = {}
    for campo, valores in (("estilo", ("canal", *PRESETS)), ("motor", MOTORES),
                           ("formato", ("horizontal","vertical","ambos")), ("legenda", LEGENDAS)):
        v = d.get(campo)
        if v is None or v == "": continue
        if v not in valores: raise ErroFluxo(f"{campo} inválido: {v}")
        out["id" if campo == "estilo" else campo] = v
    for campo in ("revisor","autorizar_ia"):
        if campo in d and d[campo] is not None:
            if not isinstance(d[campo], bool): raise ErroFluxo(f"{campo} deve ser verdadeiro ou falso")
            out[campo] = d[campo]
    if d.get("teto_chamadas") is not None:
        n = d["teto_chamadas"]
        if type(n) is not int or not 0 <= n <= 1000: raise ErroFluxo("Teto deve estar entre 0 e 1000 chamadas")
        out["teto_chamadas"] = n
    return out

def resolver(perfil, canal, episodio):
    dados = dict(canal.get("estilo_video") or {})
    novos = dict((episodio or {}).get("estilo_video") or {})
    if novos.get("id") == "canal": novos.pop("id")
    if novos.get("id") and novos["id"] != dados.get("id"): dados = {}
    dados.update(novos)
    if not dados: return perfil
    estilo = mesclar(deepcopy(PRESETS.get(dados.get("id"), {})), dados)
    ajuste = {"estilo_video":estilo}
    fmt = estilo.get("formato")
    if fmt: ajuste["formato"] = "horizontal" if fmt == "ambos" else fmt
    if estilo.get("legenda") == "discreta": ajuste["legendas"] = {"ativas":True,"modo":"bloco","tamanho":42,"negrito":False}
    if estilo.get("legenda") == "bloco": ajuste["legendas"] = {"ativas":True,"modo":"bloco"}
    if estilo.get("legenda") == "palavra": ajuste["legendas"] = {"ativas":True,"modo":"palavra","negrito":True}
    if estilo.get("legenda") == "desligada": ajuste["legendas"] = {"ativas":False}
    if estilo.get("tipografia"): ajuste["identidade"] = {"fonte_titulo":estilo["tipografia"]}
    if estilo.get("somente_proprio"):
        ajuste["efeitos"] = {"movimentos":["zoom_in","deriva_dir","zoom_out"],"zoom":1.06}
        ajuste["estudio"] = {"midia":{"provedores":[], "mistura":{"imagens_pct":100,"origem_imagens":"usuario"}}}
    elif estilo.get("id") == "documentario-vox":
        ajuste["identidade"] = {"cor_fundo": "#f1e7d3", "cor_texto": "#172a2d",
                                "cor_primaria": "#a23830", "cor_secundaria": "#355e5e",
                                "fonte_titulo": estilo["tipografia"], "fonte_texto": "Arial"}
        ajuste["ritmo"] = {"take_medio_s": 4.6, "take_min_s": 2.7, "take_max_s": 6.2,
                          "variacao": [0.73, 1.22, 0.91, 1.18, 1.04], "transicao": "corte", "transicao_s": 0}
        ajuste["efeitos"] = {"movimentos": ["zoom_in", "deriva_esq", "zoom_out", "deriva_dir", "nenhum"], "zoom": 1.08}
        ajuste["estudio"] = {"cartoes_capitulo": False, "midia": {"ia": {"estilo": (
            "Landscape 16:9 documentary editorial illustration, neutral light, graphite and vintage photo cutout, "
            "matte grain, one strong subject with room around it, muted petrol and sand, original anonymous objects "
            "or locations, no typography, handwriting, watermark, logos, readable text, or identifiable faces."
        )}}}
    elif estilo.get("id") in ESTILOS_COM_DIRECAO_VISUAL:
        ajuste["estudio"] = {"cartoes_capitulo": False}
    return mesclar(perfil, ajuste)
