"""Predefinições aplicadas em tempo de leitura, preservando os ajustes originais do canal."""
from copy import deepcopy
from .util import ErroFluxo, mesclar

MOTORES = ("algoritmo", "claude-code", "claude", "codex", "openai", "ollama")
ESTILOS_COM_DIRECAO_VISUAL = ("explicador-visual", "documentario-arquivo", "documentario-vox", "explicador-dinamico",
                              "minimal-tipografico", "colagem-papel", "misterio-noir", "neon-tech", "retro-vhs")
ESTILOS_COM_COLAGEM = ("documentario-vox", "colagem-papel")


def _ia(texto: str) -> dict:
    """Visual das imagens geradas por IA (Cloudflare, Gemini, prompts da Ponte Flow) para o estilo."""
    return {"estudio": {"cartoes_capitulo": False, "midia": {"ia": {"estilo": texto}}}}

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
    # ---- estilos originais do estúdio (02/12/2026): cada um muda ritmo, cor, tipografia, legenda e o visual da IA
    "explicador-dinamico": dict(
        nome="Explicador dinâmico", descricao="Cortes rápidos, zoom de impacto e legenda palavra a palavra.",
        motor="algoritmo", somente_proprio=False, legenda="palavra", tipografia="Impact",
        habilidades=["numero_grande", "texto_cinetico", "linha_do_tempo", "comparacao"],
        limites_por_minuto={"numero_grande": 4, "linha_do_tempo": 1},
        ajuste={"identidade": {"cor_primaria": "#ffd400", "cor_secundaria": "#ff3d7f", "cor_fundo": "#111111",
                               "cor_texto": "#ffffff", "fonte_texto": "Arial Black"},
                "ritmo": {"take_medio_s": 2.3, "take_min_s": 1.2, "take_max_s": 3.4,
                          "variacao": [1.0, 0.7, 1.3, 0.85, 1.15], "transicao": "corte", "transicao_s": 0},
                "efeitos": {"movimentos": ["punch", "zoom_in", "deriva_dir", "punch", "zoom_out"], "zoom": 1.16,
                            "flash_apos_motion": True},
                "legendas": {"fonte": "Impact", "tamanho": 64, "maiusculas": True, "cor": "#ffffff",
                             "cor_destaque": "#ffd400", "espessura_contorno": 4},
                **_ia("bold vivid photograph, punchy saturated colors, dramatic lighting, one clear subject, "
                      "dynamic angle, no text, no letters, no watermark, no logo")}),
    "minimal-tipografico": dict(
        nome="Minimalista tipográfico", descricao="Calmo, muito espaço vazio e números grandes na tela.",
        motor="algoritmo", somente_proprio=False, legenda="discreta", tipografia="Georgia",
        habilidades=["numero_grande", "texto_cinetico", "linha_do_tempo"],
        limites_por_minuto={"numero_grande": 3, "linha_do_tempo": 1},
        ajuste={"identidade": {"cor_primaria": "#111111", "cor_secundaria": "#8a8a8a", "cor_fundo": "#f4f2ee",
                               "cor_texto": "#111111", "fonte_texto": "Segoe UI"},
                "ritmo": {"take_medio_s": 6.0, "take_min_s": 3.5, "take_max_s": 8.0,
                          "variacao": [1.0, 1.1, 0.9], "transicao": "fade", "transicao_s": 0.5},
                "efeitos": {"movimentos": ["zoom_in", "nenhum", "deriva_esq"], "zoom": 1.04, "velocidade": 0.8},
                **_ia("minimalist clean photograph, soft daylight, muted neutral palette, a single small subject, "
                      "large empty negative space, calm and quiet, no text, no letters, no watermark, no logo")}),
    "colagem-papel": dict(
        nome="Colagem de papel", descricao="Recortes de papel, fotos antigas e anotações sobre fundo kraft.",
        motor="algoritmo", somente_proprio=False, legenda="bloco", tipografia="Georgia",
        habilidades=["colagem_editorial", "legenda_nome", "linha_do_tempo", "numero_grande"],
        limites_por_minuto={"colagem_editorial": 3, "legenda_nome": 2, "linha_do_tempo": 1, "numero_grande": 2},
        ajuste={"identidade": {"cor_primaria": "#c8452f", "cor_secundaria": "#2f4858", "cor_fundo": "#d9c4a0",
                               "cor_texto": "#1d1a16", "fonte_texto": "Georgia"},
                "ritmo": {"take_medio_s": 3.8, "take_min_s": 2.2, "take_max_s": 5.2,
                          "variacao": [1.0, 0.8, 1.2, 0.9], "transicao": "corte", "transicao_s": 0},
                "efeitos": {"movimentos": ["deriva_esq", "zoom_in", "deriva_dir", "nenhum"], "zoom": 1.07},
                "legendas": {"fonte": "Georgia", "fundo_caixa": True, "cor": "#1d1a16", "contorno": "#f3e9d2",
                             "negrito": True},
                **_ia("handmade paper cutout collage, torn paper edges, vintage photo cutouts, kraft paper texture, "
                      "tape and paper clips, warm muted tones, no readable text, no watermark, no logo")}),
    "misterio-noir": dict(
        nome="Mistério noir", descricao="Preto e branco, sombras duras e ritmo lento para casos e enigmas.",
        motor="algoritmo", somente_proprio=False, legenda="discreta", tipografia="Times New Roman",
        habilidades=["legenda_nome", "linha_do_tempo", "citacao_documento"],
        limites_por_minuto={"legenda_nome": 2, "linha_do_tempo": 1},
        ajuste={"identidade": {"cor_primaria": "#e8e2d4", "cor_secundaria": "#9b1c1c", "cor_fundo": "#0b0b0b",
                               "cor_texto": "#e8e2d4", "fonte_texto": "Georgia"},
                "ritmo": {"take_medio_s": 5.2, "take_min_s": 3.0, "take_max_s": 7.0,
                          "variacao": [1.0, 1.2, 0.85], "transicao": "fade", "transicao_s": 0.4},
                "efeitos": {"movimentos": ["zoom_in", "deriva_dir", "zoom_in"], "zoom": 1.06, "velocidade": 0.85},
                **_ia("film noir black and white photograph, hard shadows, venetian blind light, rain and fog, "
                      "high contrast, mysterious atmosphere, anonymous figures, no text, no watermark, no logo")}),
    "neon-tech": dict(
        nome="Neon tecnologia", descricao="Fundo escuro, brilho ciano e roxo, ideal para tecnologia e futuro.",
        motor="algoritmo", somente_proprio=False, legenda="palavra", tipografia="Bahnschrift",
        habilidades=["numero_grande", "texto_cinetico", "comparacao", "linha_do_tempo"],
        limites_por_minuto={"numero_grande": 3, "linha_do_tempo": 1},
        ajuste={"identidade": {"cor_primaria": "#22e4ff", "cor_secundaria": "#a855f7", "cor_fundo": "#070814",
                               "cor_texto": "#e6f7ff", "fonte_texto": "Bahnschrift"},
                "ritmo": {"take_medio_s": 3.0, "take_min_s": 1.6, "take_max_s": 4.5,
                          "variacao": [1.0, 0.8, 1.2, 0.9], "transicao": "corte", "transicao_s": 0},
                "efeitos": {"movimentos": ["zoom_in", "deriva_esq", "punch", "zoom_out"], "zoom": 1.1},
                "legendas": {"fonte": "Bahnschrift", "tamanho": 58, "cor": "#ffffff", "cor_destaque": "#22e4ff",
                             "contorno": "#070814"},
                **_ia("futuristic scene at night, glowing cyan and purple neon light, dark background, sleek "
                      "technology, reflections, cinematic, no text, no letters, no watermark, no logo")}),
    "retro-vhs": dict(
        nome="Retrô VHS", descricao="Cara de fita dos anos 90: cores lavadas, letreiro de câmera e nostalgia.",
        motor="algoritmo", somente_proprio=False, legenda="bloco", tipografia="Consolas",
        habilidades=["linha_do_tempo", "legenda_nome", "numero_grande"],
        limites_por_minuto={"linha_do_tempo": 1, "legenda_nome": 2, "numero_grande": 2},
        ajuste={"identidade": {"cor_primaria": "#ff4fd8", "cor_secundaria": "#3de0ff", "cor_fundo": "#1a1026",
                               "cor_texto": "#f8f1ff", "fonte_texto": "Consolas"},
                "ritmo": {"take_medio_s": 3.6, "take_min_s": 2.0, "take_max_s": 5.0,
                          "variacao": [1.0, 0.85, 1.2], "transicao": "fade", "transicao_s": 0.2},
                "efeitos": {"movimentos": ["deriva_dir", "zoom_out", "deriva_esq"], "zoom": 1.06},
                "legendas": {"fonte": "Consolas", "maiusculas": True, "fundo_caixa": True, "cor": "#f8f1ff",
                             "contorno": "#1a1026"},
                **_ia("1990s VHS camcorder still, washed out colors, soft focus, slight color bleeding, scanlines, "
                      "nostalgic home video look, no text, no timestamp, no watermark, no logo")}),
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
    if estilo.get("ajuste"):  # estilos novos: cores, ritmo, movimento, legenda e visual da IA definidos no preset
        ajuste = mesclar(ajuste, estilo["ajuste"])
        if estilo.get("tipografia"):
            ajuste.setdefault("identidade", {})["fonte_titulo"] = estilo["tipografia"]
    return mesclar(perfil, ajuste)
