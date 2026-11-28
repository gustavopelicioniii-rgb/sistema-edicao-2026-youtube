"""Aprende o estilo de edição de vídeos de referência do YouTube e grava um perfil de canal.

O que é medido (nada da referência entra no vídeo final):
- ritmo: duração dos planos (PySceneDetect) -> take médio/mínimo/máximo e variação;
- cor: paleta dominante (k-means) e saturação/brilho -> identidade visual;
- movimento: fluxo óptico entre dois quadros do mesmo plano -> zoom, deriva ou câmera parada;
- fala: palavras por minuto (legenda do YouTube ou faster-whisper) -> tamanho do roteiro e velocidade da voz;
- estrutura: duração total e capítulos -> duração alvo.
Com um LLM disponível, as transcrições viram um guia de estilo (tom, gancho, estrutura): o padrão, não o conteúdo.
"""
from __future__ import annotations

import math
import statistics
from datetime import date
from pathlib import Path

from .util import PERFIS, RAIZ, ErroFluxo, exigir, gravar_json, log, rodar

PASTA_REF = RAIZ / "referencias"          # vídeos de referência em baixa resolução (cache, fora do git)
PASTA_ESTILOS = PERFIS / "estilos"        # relatórios das medições (fora do glob de perfis)
ACENTO_PADRAO = "#f5c518"
FUNDO_PADRAO = "#0c0c0e"


def _limitar(x: float, a: float, b: float) -> float:
    return max(a, min(b, x))


def percentil(valores: list[float], p: float) -> float:
    v = sorted(valores)
    if not v:
        raise ValueError("lista vazia")
    k = (len(v) - 1) * p / 100
    a, b = math.floor(k), math.ceil(k)
    return v[a] + (v[b] - v[a]) * (k - a)


# ------------------------------------------------------------------ ritmo
def ritmo_de_cortes(duracoes: list[float]) -> tuple[dict, dict]:
    """Durações dos planos -> (bloco 'ritmo' do perfil, medidas para o relatório)."""
    d = [x for x in duracoes if 0.2 <= x <= 60]
    if len(d) < 5:
        raise ErroFluxo(f"só {len(d)} planos medidos: a referência é curta demais ou quase sem cortes")
    med = statistics.median(d)
    p15, p85 = percentil(d, 15), percentil(d, 85)
    medio = _limitar(med, 0.8, 12.0)
    tmin = _limitar(min(p15, medio * 0.8), 0.6, medio)
    tmax = _limitar(max(p85, medio * 1.25), medio, 20.0)
    # variação = forma da distribuição (quantis / mediana), intercalando curtos e longos como na referência;
    # a sequência crua do começo não serve: o gancho quase sempre corta mais rápido que o resto do vídeo
    quantis = (50, 25, 75, 40, 65, 15, 85, 55)
    variacao = [round(_limitar(percentil(d, q) / med, 0.55, 1.8), 2) for q in quantis]
    lento = med > 5.0
    ritmo = {"take_medio_s": round(medio, 2), "take_min_s": round(tmin, 2), "take_max_s": round(tmax, 2),
             "variacao": variacao, "transicao": "fade" if lento else "corte", "transicao_s": 0.35 if lento else 0.0}
    medidas = {"planos": len(d), "mediana_s": round(med, 2), "p15_s": round(p15, 2), "p85_s": round(p85, 2),
               "cortes_por_minuto": round(60 / statistics.mean(d), 1)}
    return ritmo, medidas


# ------------------------------------------------------------------ cor
def cor_hex(bgr) -> str:
    b, g, r = (int(round(float(x))) for x in bgr)
    return f"#{r:02x}{g:02x}{b:02x}"


def paleta(pixels_bgr, k: int = 6) -> list[dict]:
    """k-means nos pixels (N×3, BGR) -> cores com peso, saturação e brilho (0–255), da mais frequente à menos."""
    import cv2
    import numpy as np
    px = np.asarray(pixels_bgr, dtype=np.float32).reshape(-1, 3)
    if len(px) > 40000:
        px = px[np.random.default_rng(7).choice(len(px), 40000, replace=False)]
    k = max(1, min(k, len(px)))
    criterio = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.5)
    _, rot, centros = cv2.kmeans(px, k, None, criterio, 3, cv2.KMEANS_PP_CENTERS)
    pesos = np.bincount(rot.ravel(), minlength=k) / len(rot)
    hsv = cv2.cvtColor(centros.reshape(1, -1, 3).astype(np.uint8), cv2.COLOR_BGR2HSV).reshape(-1, 3)
    out = [{"cor": cor_hex(c), "peso": round(float(p), 4), "h": int(h[0]), "s": int(h[1]), "v": int(h[2])}
           for c, p, h in zip(centros, pesos, hsv)]
    return sorted(out, key=lambda x: -x["peso"])


def identidade_da_paleta(pal: list[dict], sat_media: float, rapido: bool) -> dict:
    """Cor de acento = a mais saturada e clara entre as que aparecem de verdade; fundo = a mais escura."""
    vivas = [c for c in pal if c["peso"] >= 0.03 and c["s"] >= 90 and c["v"] >= 90]
    vivas.sort(key=lambda c: -(c["s"] * c["v"]))
    acento = vivas[0]["cor"] if vivas else ACENTO_PADRAO
    secundaria = "#a0a0a0"
    if vivas:
        h0 = vivas[0]["h"]
        outra = next((c for c in vivas[1:] if min(abs(c["h"] - h0), 180 - abs(c["h"] - h0)) >= 25), None)
        if outra:
            secundaria = outra["cor"]
    escura = min(pal, key=lambda c: c["v"]) if pal else None
    fundo = escura["cor"] if escura and escura["v"] <= 60 else FUNDO_PADRAO
    neon = sat_media >= 85 or rapido
    return {"cor_primaria": acento, "cor_secundaria": secundaria, "cor_fundo": fundo, "cor_texto": "#ffffff",
            "fonte_titulo": "Impact" if neon else "Georgia", "fonte_texto": "Arial" if neon else "Georgia",
            "estilo": "neon" if neon else "sobrio"}


def medir_cores(video: Path, tempos: list[float]) -> dict:
    import cv2
    import numpy as np
    cap = cv2.VideoCapture(str(video))
    blocos, sats, lums = [], [], []
    for t in tempos:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, q = cap.read()
        if not ok:
            continue
        p = cv2.resize(q, (96, 54), interpolation=cv2.INTER_AREA)
        hsv = cv2.cvtColor(p, cv2.COLOR_BGR2HSV)
        sats.append(float(hsv[..., 1].mean()))
        lums.append(float(hsv[..., 2].mean()))
        blocos.append(p.reshape(-1, 3))
    cap.release()
    if not blocos:
        raise ErroFluxo(f"não consegui ler quadros de {video.name}")
    return {"pixels": np.concatenate(blocos), "saturacao": round(statistics.mean(sats), 1),
            "brilho": round(statistics.mean(lums), 1), "amostras": len(blocos)}


# ------------------------------------------------------------------ movimento
def classificar_movimento(fx: float, radial: float, mag: float) -> str:
    """Medianas do fluxo óptico (px a cada 0,5 s num quadro de 192 px de largura) -> tipo de movimento."""
    if mag < 0.25 or (abs(fx) < 0.6 and abs(radial) < 0.3):
        return "estatico"
    if abs(radial) >= 0.3 and abs(radial) >= abs(fx) * 0.6:
        return "zoom_in" if radial > 0 else "zoom_out"
    return "deriva"


def medir_movimento(video: Path, cenas: list[dict], max_amostras: int = 40) -> dict:
    import cv2
    import numpy as np
    uteis = [c for c in cenas if c["fim"] - c["inicio"] >= 1.2]
    if not uteis:
        return {}
    passo = max(1, len(uteis) // max_amostras)
    cap = cv2.VideoCapture(str(video))
    cont: dict[str, int] = {}

    def quadro(t):
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, q = cap.read()
        if not ok:
            return None
        g = cv2.cvtColor(q, cv2.COLOR_BGR2GRAY)
        return cv2.resize(g, (192, int(192 * g.shape[0] / g.shape[1])), interpolation=cv2.INTER_AREA)

    for c in uteis[::passo][:max_amostras]:
        t0 = c["inicio"] + 0.3 * (c["fim"] - c["inicio"])
        t1 = min(t0 + 0.5, c["fim"] - 0.05)
        a, b = quadro(t0), quadro(t1)
        if a is None or b is None or a.shape != b.shape:
            continue
        f = cv2.calcOpticalFlowFarneback(a, b, None, 0.5, 3, 15, 3, 5, 1.2, 0)
        h, w = a.shape
        ys, xs = np.mgrid[0:h, 0:w]
        dx, dy = xs - w / 2, ys - h / 2
        r = np.sqrt(dx ** 2 + dy ** 2)
        m = r > 10
        radial = (f[..., 0] * dx + f[..., 1] * dy)[m] / r[m]
        tipo = classificar_movimento(float(np.median(f[..., 0])), float(np.median(radial)),
                                     float(np.median(np.hypot(f[..., 0], f[..., 1]))))
        cont[tipo] = cont.get(tipo, 0) + 1
    cap.release()
    return cont


def movimentos_do_estilo(cont: dict) -> list[str]:
    """Contagem de movimentos -> rodízio de 'efeitos.movimentos' (vazio se a referência quase não mexe a câmera)."""
    total = sum(cont.values())
    if not total:
        return []
    mov = total - cont.get("estatico", 0)
    if mov / total < 0.3:
        return []
    filas = {}
    for tipo, nomes in (("zoom_in", ["zoom_in"]), ("deriva", ["deriva_esq", "deriva_dir"]),
                        ("zoom_out", ["zoom_out"]), ("estatico", ["nenhum"])):
        n = round(6 * cont.get(tipo, 0) / total)
        filas[tipo] = [nomes[i % len(nomes)] for i in range(n)]
    seq = []  # intercala os tipos para o mesmo movimento não se repetir em sequência
    while any(filas.values()):
        for fila in filas.values():
            if fila:
                seq.append(fila.pop(0))
    return seq or ["zoom_in", "zoom_out"]


# ------------------------------------------------------------------ fala
def ppm_da_legenda(linhas: list[dict]) -> float | None:
    """Palavras por minuto a partir das linhas da legenda (com início em segundos)."""
    if len(linhas) < 10:
        return None
    palavras = sum(len(l["texto"].split()) for l in linhas)
    janela = float(linhas[-1]["inicio"]) - float(linhas[0]["inicio"])
    if janela < 30:
        return None
    return round(float(_limitar(palavras / (janela / 60), 80, 240)), 1)


def ppm_da_transcricao(trans: dict) -> float | None:
    w = trans.get("palavras") or []
    if len(w) < 30:
        return None
    janela = float(w[-1]["fim"]) - float(w[0]["inicio"])
    return round(float(_limitar(len(w) / (janela / 60), 80, 240)), 1) if janela > 20 else None


# ------------------------------------------------------------------ referência
def baixar_referencia(url: str, vid: str, pasta: Path, minutos: float | None) -> Path:
    """Baixa em 480p (só para medir). Com 'minutos', baixa apenas o começo do vídeo."""
    pasta.mkdir(parents=True, exist_ok=True)
    existente = sorted(pasta.glob(f"{vid}*.mp4"))
    if existente:
        return existente[0]
    fmt = "bv*[height<=480][vcodec^=avc1]+ba/bv*[height<=480]+ba/b[height<=480]/b"
    cmd = [exigir("yt-dlp"), url, "-f", fmt, "--merge-output-format", "mp4", "--no-playlist", "--restrict-filenames",
           "--no-overwrites", "-o", str(pasta / f"{vid}.%(ext)s")]
    if minutos:
        cmd += ["--download-sections", f"*0-{int(minutos * 60)}"]
    log(f"[canal] baixando referência {vid} em 480p" + (f" (primeiros {minutos:g} min)" if minutos else ""))
    rodar(cmd, silencioso=False)
    achados = sorted(pasta.glob(f"{vid}*.mp4"))
    if not achados:
        raise ErroFluxo(f"download da referência {url} não gerou MP4")
    return achados[0]


def idiomas_legenda(idioma: str | None) -> str:
    base = {"pt": "pt,pt-BR,pt-orig", "es": "es,es-419,es-orig", "en": "en,en-US,en-orig"}
    prim = base.get((idioma or "pt")[:2], f"{idioma},{idioma}-orig")
    return ",".join(dict.fromkeys((prim + "," + base["en"]).split(",")))


def analisar_referencia(url: str, minutos: float | None, idioma: str | None) -> dict:
    from .analise import detectar_cenas, transcrever
    from .youtube import ler_video
    info = ler_video(url, PASTA_REF / "_leitura", idiomas_legenda(idioma))
    vid = info["id"]
    pasta = PASTA_REF / vid
    video = baixar_referencia(url, vid, pasta, minutos)
    cenas = detectar_cenas(video, 27.0, 0.4, pasta / "cenas.json")
    dur_planos = [c["fim"] - c["inicio"] for c in cenas[:-1]] or [c["fim"] - c["inicio"] for c in cenas]
    meios = [(c["inicio"] + c["fim"]) / 2 for c in cenas]
    tempos = meios[:: max(1, len(meios) // 150)][:150]
    cores = medir_cores(video, tempos)
    movimento = medir_movimento(video, cenas)
    transcricao = info.get("transcricao") or []
    ppm, fonte_ppm = ppm_da_legenda(transcricao), "legenda do YouTube"
    if ppm is None:  # sem legenda (ou incompleta): transcreve o áudio no idioma do próprio vídeo
        try:
            trans = transcrever(video, None, "base", "auto", pasta / "transcricao.json")
            ppm, fonte_ppm = ppm_da_transcricao(trans), "faster-whisper"
            if len(trans.get("segmentos") or []) > len(transcricao):
                transcricao = [{"inicio": s["inicio"], "texto": s["texto"]} for s in trans["segmentos"]]
        except Exception as e:  # sem fala, ou falha de decodificação: segue sem medir
            log(f"[canal] fala não medida em {vid}: {e}")
            ppm, fonte_ppm = None, "não medido"
    gancho = [c["fim"] - c["inicio"] for c in cenas if c["inicio"] < 30]
    return {
        "id": vid, "url": info.get("url") or url, "titulo": info.get("titulo"), "canal": info.get("canal"),
        "views": info.get("views"), "duracao": info.get("duracao"), "idioma": info.get("idioma"),
        "capitulos": info.get("capitulos") or [], "transcricao": transcricao,
        "planos": dur_planos, "gancho_mediana_s": round(statistics.median(gancho), 2) if gancho else None,
        "cores": cores, "movimento": movimento, "ppm": ppm, "fonte_ppm": fonte_ppm,
        "analisado_ate_s": round(cenas[-1]["fim"], 1) if cenas else None,
    }


# ------------------------------------------------------------------ guia de estilo (LLM)
ESQUEMA_GUIA = {
    "type": "object",
    "properties": {
        "nicho": {"type": "string"},
        "publico": {"type": "string"},
        "tom": {"type": "string"},
        "gancho": {"type": "string"},
        "estrutura": {"type": "string"},
        "linguagem": {"type": "string"},
        "recursos": {"type": "string"},
        "cta": {"type": "string"},
        "evitar": {"type": "string"},
        "ideias_de_temas": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["nicho", "publico", "tom", "gancho", "estrutura", "linguagem", "recursos", "cta", "evitar",
                 "ideias_de_temas"],
    "additionalProperties": False,
}


def guia_de_estilo(refs: list[dict], idioma: str, cfg_llm: dict, nicho: str = "") -> dict | None:
    from .roteirista import NOMES_IDIOMA, chamar_llm, provedor_disponivel
    prov = provedor_disponivel(cfg_llm)
    if prov == "manual":
        log("[canal] sem LLM disponível (ANTHROPIC_API_KEY ou Ollama): guia de estilo não gerado")
        return None
    blocos = []
    for r in refs:
        texto = " ".join(l["texto"] for l in r["transcricao"])
        palavras = texto.split()
        caps = "; ".join(c["titulo"] for c in r["capitulos"][:12]) or "sem capítulos"
        cpm = round(60 * len(r["planos"]) / max(1.0, sum(r["planos"])), 1) if r["planos"] else "?"
        blocos.append(f"### {r['titulo']} ({r['canal']}, {r['views'] or '?'} views)\n"
                      f"Medido: duração {round((r['duracao'] or 0) / 60, 1)} min, {cpm} cortes por minuto, "
                      f"{r['ppm'] or '?'} palavras por minuto\n"
                      f"Capítulos: {caps}\nTranscrição (início):\n{' '.join(palavras[:2200]) or 'indisponível'}")
    sistema = ("Você é um editor-chefe de canais do YouTube. Descreva o ESTILO de roteiro de um canal a partir de "
               "transcrições de vídeos de referência: tom, como o gancho prende, como o vídeo é estruturado, nível de "
               "linguagem, recursos retóricos, chamada para ação e o que evitar. Descreva padrões, nunca o conteúdo: não "
               "cite frases das transcrições nem fatos específicos delas. Duração, cortes e velocidade da fala já foram "
               "medidos (linha 'Medido'): não os estime nem os contradiga. O roteiro do canal será lido por uma voz "
               "sintética: descreva o estilo falado e não recomende emojis, hashtags nem formatação no texto. "
               "Escreva em português do Brasil.")
    pedido = (f"Idioma do canal: {NOMES_IDIOMA.get(idioma, idioma)}.\n"
              + (f"Nicho informado pelo dono do canal: {nicho}.\n" if nicho else "")
              + "Em 'ideias_de_temas', sugira 8 temas NOVOS no mesmo nicho (não repita os das referências).\n\n"
              + "\n\n".join(blocos))
    log(f"[canal] gerando guia de estilo com {prov}")
    try:
        return chamar_llm(sistema, pedido, ESQUEMA_GUIA, cfg_llm, prov)
    except ErroFluxo as e:
        log(f"[canal] guia de estilo não gerado: {e}")
        return None


# ------------------------------------------------------------------ perfil
def montar_perfil(nome: str, refs: list[dict], idioma: str, formato: str, guia: dict | None,
                  nicho: str, publico: str) -> tuple[dict, dict]:
    import numpy as np
    todos = [d for r in refs for d in r["planos"]]
    ritmo, medidas_ritmo = ritmo_de_cortes(todos)
    rapido = medidas_ritmo["mediana_s"] < 2.3
    pixels = np.concatenate([r["cores"]["pixels"] for r in refs])
    sat = statistics.mean(r["cores"]["saturacao"] for r in refs)
    pal = paleta(pixels)
    ident = identidade_da_paleta(pal, sat, rapido)
    cont: dict[str, int] = {}
    for r in refs:
        for k, v in r["movimento"].items():
            cont[k] = cont.get(k, 0) + v
    movs = movimentos_do_estilo(cont)
    ppms = [r["ppm"] for r in refs if r["ppm"]]
    ppm = round(statistics.median(ppms)) if ppms else 150
    duracoes = [r["duracao"] for r in refs if r.get("duracao")]
    dur_alvo = int(_limitar(round(statistics.median(duracoes) / 60), 1, 30)) if duracoes else 8
    guia = guia or {}
    perfil = {
        "_comentario": (f"Gerado por 'fv canal' em {date.today().isoformat()} a partir de "
                        f"{len(refs)} referência(s). Medidas em perfis/estilos/{nome}.md. Ajuste à vontade."),
        "idioma": idioma,
        "formato": formato,
        "identidade": ident,
        "ritmo": ritmo,
        "legendas": {
            "ativas": True, "modo": "palavra" if rapido else "bloco", "fonte": "Arial Black" if rapido else ident["fonte_texto"],
            "tamanho": 58 if rapido else 50, "negrito": True, "maiusculas": rapido, "cor": "#ffffff",
            "cor_destaque": ident["cor_primaria"], "contorno": "#000000", "espessura_contorno": 5 if rapido else 3,
            "max_caracteres": 28 if rapido else 42, "max_linhas": 1 if rapido else 2,
        },
        "efeitos": {"movimentos": movs, "zoom": 1.08},
        "audio": {"trilha_db": -22 if rapido else -24},
        "estudio": {
            "nicho": nicho or guia.get("nicho", ""),
            "publico": publico or guia.get("publico", ""),
            "tom": guia.get("tom") or "narrativo, claro e curioso",
            "guia": guia,
            "duracao_alvo_min": dur_alvo,
            "palavras_por_minuto": ppm,
            "referencias": [{"url": r["url"], "titulo": r["titulo"], "canal": r["canal"], "views": r["views"],
                             "duracao_s": r["duracao"]} for r in refs],
        },
    }
    medidas = {"ritmo": medidas_ritmo, "paleta": pal, "saturacao_media": round(sat, 1), "movimento": cont,
               "palavras_por_minuto": ppms, "duracoes_s": duracoes,
               "por_referencia": [{k: r[k] for k in ("id", "url", "titulo", "canal", "views", "duracao", "ppm",
                                                     "fonte_ppm", "gancho_mediana_s", "analisado_ate_s", "movimento")}
                                  | {"planos": len(r["planos"]), "capitulos": len(r["capitulos"]),
                                     "saturacao": r["cores"]["saturacao"], "brilho": r["cores"]["brilho"]}
                                  for r in refs]}
    return perfil, medidas


def relatorio_md(nome: str, perfil: dict, medidas: dict) -> str:
    r, ident = medidas["ritmo"], perfil["identidade"]
    linhas = [f"# Estilo medido — {nome}", "", f"Gerado por `fv canal` em {date.today().isoformat()}.", "",
              "## Referências", ""]
    for x in medidas["por_referencia"]:
        linhas.append(f"- [{x['titulo']}]({x['url']}) — {x['canal']}, {x['views'] or '?'} views, "
                      f"{round((x['duracao'] or 0) / 60)} min; analisados {x['analisado_ate_s']} s, {x['planos']} planos, "
                      f"fala {x['ppm'] or '—'} ppm ({x['fonte_ppm']}), gancho com corte a cada {x['gancho_mediana_s'] or '—'} s")
    linhas += ["", "## Medidas e o que virou perfil", "",
               "| Medida | Valor | No perfil |", "|---|---|---|",
               f"| Duração dos planos (mediana / p15 / p85) | {r['mediana_s']} / {r['p15_s']} / {r['p85_s']} s | "
               f"take {perfil['ritmo']['take_medio_s']} s (mín {perfil['ritmo']['take_min_s']}, máx {perfil['ritmo']['take_max_s']}) |",
               f"| Cortes por minuto | {r['cortes_por_minuto']} | variação {perfil['ritmo']['variacao']} |",
               f"| Saturação média (0–255) | {medidas['saturacao_media']} | estilo `{ident['estilo']}` |",
               f"| Paleta dominante | {', '.join(c['cor'] for c in medidas['paleta'])} | acento {ident['cor_primaria']}, fundo {ident['cor_fundo']} |",
               f"| Movimento de câmera (amostras) | {medidas['movimento']} | movimentos {perfil['efeitos']['movimentos'] or 'nenhum'} |",
               f"| Fala (palavras/min) | {medidas['palavras_por_minuto'] or 'não medida'} | {perfil['estudio']['palavras_por_minuto']} ppm |",
               f"| Duração dos vídeos | {[round(d / 60, 1) for d in medidas['duracoes_s']]} min | alvo {perfil['estudio']['duracao_alvo_min']} min |",
               "", "## Heurísticas (confira)", "",
               "- Transição `fade` só quando a mediana dos planos passa de 5 s; caso contrário, corte seco.",
               "- Legenda palavra a palavra, em maiúsculas, quando o corte é rápido (mediana < 2,3 s).",
               "- O movimento é estimado pelo fluxo óptico; movimento do próprio assunto pode parecer câmera.",
               ""]
    guia = perfil["estudio"].get("guia") or {}
    if guia:
        linhas += ["## Guia de estilo do roteiro (LLM)", ""]
        for k in ("nicho", "publico", "tom", "gancho", "estrutura", "linguagem", "recursos", "cta", "evitar"):
            if guia.get(k):
                linhas.append(f"- **{k}**: {guia[k]}")
        if guia.get("ideias_de_temas"):
            linhas += ["", "### Ideias de temas", *[f"- {t}" for t in guia["ideias_de_temas"]]]
    return "\n".join(linhas) + "\n"


def criar_canal(nome: str, urls: list[str], nicho: str = "", publico: str = "", idioma: str | None = None,
                minutos: float | None = 8, formato: str = "horizontal", usar_llm: bool = True,
                forcar: bool = False) -> Path:
    from .episodio import PERFIL_BASE
    destino = PERFIS / f"{nome}.json"
    if destino.exists() and not forcar:
        raise ErroFluxo(f"perfil {destino.name} já existe (use --forcar para medir de novo e sobrescrever)")
    if not 1 <= len(urls) <= 5:
        raise ErroFluxo("use de 1 a 5 vídeos de referência")
    refs = []
    for u in urls:
        log(f"[canal] referência: {u}")
        refs.append(analisar_referencia(u, minutos, idioma))
    idioma = (idioma or next((r["idioma"] for r in refs if r.get("idioma")), None) or "pt")[:2].lower()
    guia = guia_de_estilo(refs, idioma, PERFIL_BASE["estudio"]["llm"], nicho) if usar_llm else None
    perfil, medidas = montar_perfil(nome, refs, idioma, formato, guia, nicho, publico)
    gravar_json(destino, perfil)
    PASTA_ESTILOS.mkdir(parents=True, exist_ok=True)
    gravar_json(PASTA_ESTILOS / f"{nome}.json", medidas)
    (PASTA_ESTILOS / f"{nome}.md").write_text(relatorio_md(nome, perfil, medidas), encoding="utf-8")
    log(f"[canal] perfil gravado: {destino}")
    log(f"[canal] relatório: {PASTA_ESTILOS / (nome + '.md')}")
    return destino
