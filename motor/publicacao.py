"""Pacote de publicação: título, descrição com capítulos, tags, thumbnail e créditos.

Regras do YouTube aplicadas: título até 100 caracteres (aviso acima de 70, que costuma ser cortado na busca),
descrição até 5000, tags até 500 caracteres no total, capítulos com o 1º em 0:00, pelo menos 3 e cada um com
10 s ou mais. Saídas: saida/publicacao.json e saida/PUBLICAR.md (para copiar e colar no YouTube Studio).
"""
from __future__ import annotations

import re
from pathlib import Path

from .episodio import Episodio
from .trilhas import creditos_timeline
from .util import ErroFluxo, duracao, gravar_json, ler_json, log

ROTULOS = {
    "pt": {"cap": "Capítulos", "cred": "Créditos", "banco": "Vídeos de banco", "musica": "Música", "autores": "autores",
           "e": " e ", "ia": "Algumas imagens deste vídeo foram geradas por inteligência artificial."},
    "es": {"cap": "Capítulos", "cred": "Créditos", "banco": "Videos de archivo", "musica": "Música", "autores": "autores",
           "e": " y ", "ia": "Algunas imágenes de este video fueron generadas con inteligencia artificial."},
    "en": {"cap": "Chapters", "cred": "Credits", "banco": "Stock footage", "musica": "Music", "autores": "creators",
           "e": " and ", "ia": "Some images in this video were generated with artificial intelligence."},
}


def itens_de_ia(midia: dict, timeline: dict | None = None) -> list[dict]:
    """Lista as imagens de IA usadas no corte, incluindo fundos de motion."""
    if timeline is None:
        em_uso = {f for p in (midia.get("paragrafos") or {}).values() for f in p.get("fontes", [])}
    else:
        cenas = timeline["video"]
        em_uso = {cena.get("fonte") for cena in cenas}
        em_uso.update(ref.get("fonte") for cena in cenas for ref in (cena.get("midias") or {}).values())
    return [it for fid, it in (midia.get("itens") or {}).items() if it.get("gerada_por_ia") and fid in em_uso]
SITES = {"pexels": ("Pexels", "https://www.pexels.com"), "pixabay": ("Pixabay", "https://pixabay.com")}


def _origem(c: dict) -> tuple[str, str | None]:
    nome, site = SITES.get(c.get("provedor"), (c.get("provedor"), None))
    return c.get("origem") or nome or "?", c.get("site") or site


def bloco_creditos(creditos: list[dict], rot: dict) -> str:
    """Créditos agrupados por origem (Pexels, Pixabay, Mixkit…), com autores quando o banco informa."""
    linhas = []
    for tipo, rotulo in (("video", rot["banco"]), ("musica", rot["musica"])):
        itens = [c for c in creditos if c.get("tipo", "video") == tipo]
        if not itens:
            continue
        origens = rot["e"].join(f"{n} ({s})" if s else n for n, s in dict.fromkeys(_origem(c) for c in itens))
        autores = ", ".join(dict.fromkeys(c["autor"] for c in itens if c.get("autor")))
        linhas.append(f"{rotulo}: {origens}" + (f" — {rot['autores']}: {autores}" if autores else "") + ".")
    return f"{rot['cred']}:\n" + "\n".join(linhas) if linhas else ""


def bloco_creditos_trilha(timeline: dict, rot: dict) -> str:
    linhas = []
    for faixa in creditos_timeline(timeline):
        ident = " — ".join(str(faixa[c]) for c in ("titulo", "autor") if faixa.get(c))
        declaracao = str(faixa.get("credito") or ident)
        detalhes = [str(faixa[c]) for c in ("origem", "licenca", "site") if faixa.get(c)]
        detalhes = [d for d in detalhes if d not in declaracao]
        if detalhes:
            declaracao = " · ".join([declaracao, *detalhes])
        if declaracao:
            linhas.append(declaracao)
    return f"{rot['musica']}:\n" + "\n".join(linhas) if linhas else ""


ORIGENS = {"pixabay": "Pixabay", "pexels": "Pexels", "acervo": "Acervo local", "ia": "Imagem gerada por IA",
           "usuario": "Material próprio", "lote": "Material próprio", "flow": "Gerada por IA no Google Flow",
           "gemini": "Gerada por IA (Gemini API)", "meta": "Gerada por IA (Meta AI / Muse)"}


def arquivo_creditos(titulo: str, midia: dict, timeline: dict) -> str:
    """CREDITOS.txt: cada mídia que aparece no vídeo, com origem, autor, licença, página e os tempos de uso."""
    usos: dict[str, list[str]] = {}
    for item in timeline.get("video") or []:
        fontes = [item.get("fonte")] + [m.get("fonte") for m in (item.get("midias") or {}).values() if isinstance(m, dict)]
        for f in filter(None, fontes):
            usos.setdefault(f, []).append(f"{hms(float(item.get('inicio', 0)))}–{hms(float(item.get('fim', 0)))}")
    itens = midia.get("itens") or {}
    linhas = [f"Créditos de mídia — {titulo}", "=" * 60, ""]
    for fonte, tempos in usos.items():
        it = itens.get(fonte) or {}
        prov = str(it.get("provedor") or ("ia" if fonte.startswith("ia_") else "usuario" if fonte.startswith("us_") else ""))
        linhas.append(f"[{fonte}] {ORIGENS.get(prov, prov or 'Origem não registrada')}")
        for rotulo, campo in (("Autor", "autor"), ("Licença", "licenca"), ("Página", "pagina"), ("Arquivo", "arquivo")):
            if it.get(campo):
                linhas.append(f"  {rotulo}: {it[campo]}")
        if it.get("gerada_por_ia") or prov == "ia":
            linhas.append("  Observação: imagem sintética (marque 'conteúdo alterado ou sintético' no YouTube Studio se parecer real)")
        linhas.append(f"  No vídeo: {', '.join(tempos[:12])}" + (f" (+{len(tempos) - 12})" if len(tempos) > 12 else ""))
        linhas.append("")
    for faixa in creditos_timeline(timeline):
        ident = " — ".join(str(faixa[c]) for c in ("titulo", "autor") if faixa.get(c)) or "Trilha"
        detalhes = [str(faixa[c]) for c in ("origem", "licenca", "site", "credito") if faixa.get(c)]
        linhas += [f"[música] {ident}", *(f"  {d}" for d in detalhes), ""]
    if len(linhas) == 3:
        linhas.append("Nenhuma mídia registrada na timeline.")
    return "\n".join(linhas).rstrip() + "\n"


def hms(s: float) -> str:
    s = int(s)
    h, r = divmod(s, 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def capitulos(marcas: list[tuple[float, str]], dur: float, intro: str) -> list[dict]:
    """Marcas (início, título) -> capítulos válidos para o YouTube, ou [] se não der para cumprir as regras."""
    lista = sorted((max(0.0, t), titulo.strip()) for t, titulo in marcas if titulo and titulo.strip())
    if not lista or lista[0][0] > 0.5:
        lista.insert(0, (0.0, intro))
    else:
        lista[0] = (0.0, lista[0][1])
    out = []
    for t, titulo in lista:
        if out and t - out[-1]["inicio"] < 10:
            continue  # capítulo curto demais: o anterior absorve
        out.append({"inicio": round(t, 2), "titulo": titulo[:80]})
    while len(out) > 1 and dur - out[-1]["inicio"] < 10:
        out.pop()
    return out if len(out) >= 3 else []


def custo_tags(tags: list[str]) -> int:
    """Como o YouTube conta: vírgulas entre as tags e aspas nas que têm espaço."""
    return sum(len(t) + (2 if " " in t else 0) for t in tags) + max(0, len(tags) - 1)


def limitar_tags(tags: list[str], limite: int = 500) -> list[str]:
    out = []
    for t in tags:
        if custo_tags(out + [t]) <= limite:
            out.append(t)
    return out


def separar_hashtags(texto: str) -> tuple[str, list[str]]:
    """Hashtags do fim da descrição (em linha própria ou coladas no fim da última frase) vão para o final,
    depois dos capítulos e créditos. O YouTube mostra as 3 primeiras acima do título."""
    corpo = texto.rstrip()
    tags = []
    while True:
        m = re.search(r"(?:^|\s)(#\w[\w-]*)\s*$", corpo)
        if not m:
            break
        tags.insert(0, m.group(1))
        corpo = corpo[:m.start()].rstrip()
    return corpo, tags[:3]


def _inicios_por_paragrafo(tl: dict) -> dict[int, float]:
    out = {}
    for i in tl["video"]:
        p = i.get("paragrafo")
        if p:
            out[p] = min(out.get(p, i["inicio"]), i["inicio"])
    return out


def _marcas(ep: Episodio, tl: dict, dados: dict) -> list[tuple[float, str]]:
    from .montagem import ler_roteiro
    inicios = _inicios_por_paragrafo(tl)
    pars_txt = ler_roteiro(ep.roteiro)
    pars_json = dados.get("paragrafos") or []
    if len(pars_json) == len(pars_txt):  # roteiro.json ainda corresponde ao roteiro.txt
        return [(inicios[i + 1], p["capitulo"]) for i, p in enumerate(pars_json)
                if p.get("capitulo") and i + 1 in inicios]
    marcas = []  # roteiro editado: usa as diretivas @titulo do roteiro.txt
    for i, p in enumerate(pars_txt, 1):
        for d in p["diretivas"]:
            if d["nome"] == "titulo" and d["args"] and i in inicios:
                marcas.append((inicios[i], d["args"][0]))
    return marcas


def gerar(ep: Episodio, *, preferencia: dict | None = None) -> dict:
    tl = ler_json(ep.timeline)
    perfil = ep.perfil(tl["perfil"])
    idioma = perfil["idioma"] if perfil["idioma"] in ROTULOS else "en"
    rot = ROTULOS[idioma]
    cfg = perfil["estudio"]["publicacao"]
    rj = ep.pasta / "roteiro.json"
    dados = ler_json(rj) if rj.exists() else {}
    video = ep.saida / f"{ep.nome}_{perfil['nome']}_{perfil['formato']}.mp4"
    if not video.exists():
        raise ErroFluxo(f"vídeo não encontrado: {video} (rode 'render' antes)")
    dur = duracao(video)
    avisos = []
    anterior = ler_json(ep.saida / "publicacao.json", {}) if (ep.saida / "publicacao.json").exists() else {}
    if preferencia:
        anterior = {**anterior, **preferencia}
    seus = (ep.config.get("estudio") or {}).get("metadados") or {}  # do "Colar do chat": vêm antes dos gerados
    if seus:
        dados = {**dados,
                 "titulos": list(dict.fromkeys([*(seus.get("titulos") or []), *(dados.get("titulos") or [])])),
                 "descricao": seus.get("descricao") or dados.get("descricao"),
                 "tags": list(dict.fromkeys([*(seus.get("tags") or []), *(dados.get("tags") or [])]))}
    titulos = dados.get("titulos") or [ep.config.get("titulo") or ep.nome]
    from .titulos import conferir
    from .roteirista import texto_thumbnail
    texto_thumb = texto_thumbnail((dados.get("thumbnail") or {}).get("texto") or "", titulos,
                                  dados.get("paragrafos") or [])  # o mesmo texto que vai na imagem
    analise = {t: conferir(t, texto_thumb) for t in titulos}
    if anterior.get("titulo") not in titulos and (seus.get("titulos") or [None])[0] in titulos:
        anterior = {**anterior, "titulo": seus["titulos"][0]}  # o seu título principal vale como escolha
    if anterior.get("titulo") in titulos:  # escolha feita no painel continua valendo
        titulos = [anterior["titulo"], *[t for t in titulos if t != anterior["titulo"]]]
    else:  # sem escolha: o par título + thumbnail mais bem avaliado vem primeiro
        titulos = sorted(titulos, key=lambda t: -analise[t]["nota"])
    titulo = titulos[0][:100]
    for problema in analise[titulos[0]]["problemas"]:
        avisos.append(f"título: {problema}")
    from .roteirista import INTRODUCAO
    caps = capitulos(_marcas(ep, tl, dados), dur, INTRODUCAO.get(perfil["idioma"], "Intro"))
    if not caps:
        avisos.append("sem capítulos: o YouTube exige pelo menos 3, o primeiro em 0:00 e cada um com 10 s ou mais")
    corpo, hashtags = separar_hashtags(dados.get("descricao") or titulo)
    partes = [corpo]
    if caps:
        partes.append(f"{rot['cap']}:\n" + "\n".join(f"{hms(c['inicio'])} {c['titulo']}" for c in caps))
    midia = ler_json(ep.trabalho / "midia.json", {})
    ia = itens_de_ia(midia, tl)
    if ia:
        partes.append(rot["ia"])
        avisos.append(f"{len(ia)} imagem(ns) gerada(s) por IA no vídeo: se parecerem cenas reais, marque "
                      "'conteúdo alterado ou sintético' no YouTube Studio")
    creditos = midia.get("creditos") or []
    if "audio_trilha" in tl or any("credito" in faixa for faixa in tl.get("trilha", [])):
        creditos = [item for item in creditos if item.get("tipo") != "musica"]
    if cfg.get("creditos_midia", True) and creditos:
        partes.append(bloco_creditos(creditos, rot))
    if cfg.get("rodape"):
        partes.append(cfg["rodape"].strip())
    if hashtags:
        partes.append(" ".join(hashtags))
    descricao = "\n\n".join(p for p in partes if p)
    credito_trilha = bloco_creditos_trilha(tl, rot)
    # Reserva espaço para o texto de atribuição informado pelo operador.
    limite_corpo = 5000 - len(credito_trilha.encode("utf-8")) - 2 if credito_trilha else 5000
    if limite_corpo < 0:
        raise ErroFluxo("Os créditos obrigatórios das trilhas excedem o limite da descrição.")
    if len(descricao.encode("utf-8")) > limite_corpo:
        avisos.append("descrição reduzida para caber no limite do YouTube"
                      + (", preservando os créditos da trilha" if credito_trilha else ""))
        descricao = descricao.encode("utf-8")[:limite_corpo].decode("utf-8", "ignore").rstrip()
    if credito_trilha:
        descricao = "\n\n".join(p for p in (descricao, credito_trilha) if p)
    tags = limitar_tags(dados.get("tags") or [])
    if len(tags) < len(dados.get("tags") or []):
        avisos.append(f"tags reduzidas a {len(tags)} para caber em 500 caracteres")
    thumbs = sorted(ep.saida.glob("thumbnail_*.jpg"))
    if not thumbs:
        avisos.append("sem thumbnail: rode 'fv thumbnail'")
    escolhida = Path(anterior["thumbnail"]).name if anterior.get("thumbnail") else None
    if escolhida and escolhida in {t.name for t in thumbs}:
        thumbs = sorted(thumbs, key=lambda t: t.name != escolhida)  # a escolhida vai para a frente
    origem_thumbs = {x["arquivo"]: x.get("origem") for x in ler_json(ep.saida / "thumbnails.json", [])}
    com_ia = [t.name for t in thumbs if origem_thumbs.get(t.name) == "ia"]
    if com_ia:
        avisos.append(f"fundo gerado por IA em {', '.join(com_ia)}: se escolher essa, a thumbnail precisa "
                      "representar o vídeo de verdade (o YouTube pune thumbnail enganosa)")
    revisar = tl.get("para_revisar") or []
    if revisar:
        avisos.append(f"{len(revisar)} take(s) com confiança baixa do CLIP (timeline.json -> para_revisar)")
    avisos.append("revise os fatos do roteiro antes de publicar (texto escrito por IA)")
    pacote = {
        "titulo": titulo, "titulos_alternativos": titulos[1:], "descricao": descricao, "tags": tags,
        "capitulos": caps, "video": str(video), "thumbnail": str(thumbs[0]) if thumbs else None,
        "thumbnails": [str(t) for t in thumbs], "idioma": perfil["idioma"],
        "categoria_youtube": cfg.get("categoria_youtube", "27"), "duracao_s": round(dur, 2), "avisos": avisos,
        "texto_thumbnail": texto_thumb, "analise_titulos": [analise[t] for t in titulos],
        "gancho": dados.get("gancho"),
    }
    if anterior.get("shorts"):  # gerados pela etapa de Shorts, que roda depois
        pacote["shorts"] = anterior["shorts"]
    for campo in ("video_id", "youtube"):
        if campo in anterior:
            pacote[campo] = anterior[campo]
    gravar_json(ep.saida / "publicacao.json", pacote)
    (ep.saida / "PUBLICAR.md").write_text(publicar_md(pacote), encoding="utf-8")
    (ep.saida / "CREDITOS.txt").write_text(arquivo_creditos(titulo, midia, tl), encoding="utf-8")
    log(f"[publicacao] {ep.saida / 'PUBLICAR.md'} — '{titulo}', {len(caps)} capítulos, {len(tags)} tags")
    return pacote


def _bloco_shorts(p: dict) -> str:
    if not p.get("shorts"):
        return ""
    linhas = ["## Shorts", ""]
    for s in p["shorts"]:
        linhas += [f"- `{Path(s['arquivo']).name}` ({hms(s['inicio'])}–{hms(s['fim'])} do vídeo, {round(s['duracao_s'])} s) · "
                   f"gancho {s['nota_gancho']}/100", f"  - título: `{s['titulo']}`"]
    return "\n".join(linhas) + "\n\n"


def publicar_md(p: dict) -> str:
    notas = {a["titulo"]: a for a in p.get("analise_titulos") or []}

    def com_nota(t):
        a = notas.get(t)
        return f"{t}  ({a['nota']}/100{': ' + '; '.join(a['problemas']) if a['problemas'] else ''})" if a else t
    alt = "\n".join(f"- {com_nota(t)}" for t in p["titulos_alternativos"]) or "- (nenhuma)"
    g = p.get("gancho") or {}
    gancho = (f"\n**Gancho:** nota {g['nota']}/100 ({g['faixa']}, fórmula {g['formula']}); ponto mais fraco: "
              f"{g['mais_fraca']} — {g['como_melhorar']}.\n" if g.get("nota") is not None else "")
    thumbs = "\n".join(f"- `{Path(t).name}`" for t in p["thumbnails"]) or "- (nenhuma)"
    avisos = "\n".join(f"- {a}" for a in p["avisos"])
    return f"""# Pronto para publicar

**Vídeo:** `{Path(p['video']).name}` ({hms(p['duracao_s'])}) · **Thumbnail:** `{Path(p['thumbnail']).name if p['thumbnail'] else '—'}`
{gancho}
## Título

```
{p['titulo']}
```

Alternativas:
{alt}

## Descrição

```
{p['descricao']}
```

## Tags

```
{', '.join(p['tags'])}
```

## Thumbnails geradas

{thumbs}

(compare as três em `thumbnails.jpg`)

{_bloco_shorts(p)}## Antes de clicar em publicar

{avisos}
- No YouTube Studio: envie o vídeo, cole título, descrição e tags, escolha a thumbnail e a categoria ({p['categoria_youtube']}).
- Se o vídeo tiver cenas realistas geradas por IA, marque a declaração de conteúdo alterado ou sintético.
"""
