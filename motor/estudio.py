"""Produção de 1 clique: roteiro -> narração -> mídia -> análise -> timeline -> render -> thumbnail ->
publicação -> verificação.

Cada etapa tem cache próprio, então rodar de novo só refaz o que mudou (ex.: editar um parágrafo do
roteiro.txt refaz a narração e a montagem, mas não baixa a mídia dos outros parágrafos de novo).
O andamento fica em trabalho/producao.json (etapa, status, tempo, erro).
"""
from __future__ import annotations

import time
from datetime import datetime

from .episodio import Episodio, criar_episodio
from .util import EPISODIOS, ErroFluxo, gravar_json, hash_curto, ler_json, log, slug

ETAPAS = ("roteiro", "narracao", "midia", "analisar", "timeline", "render", "thumbnail", "publicacao", "verificar",
          "shorts")


def _nome_livre(base: str) -> str:
    base = slug(base)[:40].strip("_") or "video"
    nome, n = base, 2
    while (EPISODIOS / nome).exists():
        nome, n = f"{base}_{n}", n + 1
    return nome


def abrir_ou_criar(episodio: str | None, canal: str | None, tema: str | None, referencia: str | None,
                   duracao: float | None, texto: str | None = None, mistura: dict | None = None,
                   trilha_clima: str | None = None, opcoes_video: dict | None = None,
                   metadados: dict | None = None) -> Episodio:
    if episodio and (EPISODIOS / episodio / "episodio.json").exists():
        ep = Episodio.abrir(episodio)
    else:
        if not canal:
            raise ErroFluxo("para um vídeo novo, informe --canal (o perfil, ex.: documentario-en)")
        if texto and not tema:  # roteiro colado: o tema vira o começo do texto
            tema = " ".join(texto.split()[:12])
        if not tema and not referencia:
            raise ErroFluxo("informe --tema \"...\", --referencia URL ou --roteiro-arquivo")
        ep = criar_episodio(episodio or _nome_livre(tema or referencia), canal, tema or "")
        log(f"[produzir] episódio criado: {ep.pasta}")
    if texto:  # o roteiro do usuário manda; um roteiro.json antigo de IA deixa de valer
        from .roteirista import ARQ_TEXTO_USUARIO
        (ep.pasta / ARQ_TEXTO_USUARIO).write_text(texto.strip() + "\n", encoding="utf-8")
        (ep.pasta / "roteiro.json").unlink(missing_ok=True)
        log(f"[produzir] roteiro seu gravado em {ARQ_TEXTO_USUARIO}")
    cfg = ep.config
    if opcoes_video:
        from .estilos_video import opcoes
        cfg.setdefault('sobrescrever_perfil', {}).setdefault('estilo_video', {}).update(opcoes(opcoes_video))
        gravar_json(ep.pasta / 'episodio.json', cfg)
    if mistura:  # % de imagens só deste vídeo (o canal continua com a dele)
        from .util import mesclar
        aj = mesclar(cfg.get("sobrescrever_perfil") or {}, {"estudio": {"midia": {"mistura": mistura}}})
        if aj != cfg.get("sobrescrever_perfil"):
            cfg["sobrescrever_perfil"] = aj
            gravar_json(ep.pasta / "episodio.json", cfg)
            log(f"[produzir] mistura deste vídeo: {mistura}")
        cfg = ep.config
    est = dict(cfg.get("estudio") or {})
    if metadados:  # título, descrição e tags seus: a publicação usa antes dos gerados
        from .colar_chat import metadados_validos
        est["metadados"] = metadados_validos(metadados)
    for k, v in (("tema", tema), ("referencia", referencia), ("duracao_min", duracao)):
        if v:
            est[k] = v
    if est != cfg.get("estudio") or trilha_clima is not None:
        cfg["estudio"] = est
        if trilha_clima is not None:
            from .trilhas import clima
            cfg["trilha_clima"] = clima(trilha_clima, estrito=True)
        gravar_json(ep.pasta / "episodio.json", cfg)
    return ep


def _base_timeline(ep: Episodio) -> str:
    """Muda quando algo que a timeline usa mudou (roteiro, narração, mídia)."""
    return hash_curto({
        "roteiro": ep.roteiro.read_text(encoding="utf-8") if ep.roteiro.exists() else "",
        "narracao": (ler_json(ep.trabalho / "narracao.json", {}) or {}).get("chave"),
        "midia": (ler_json(ep.trabalho / "midia.json", {}) or {}).get("paragrafos"),
        "fontes": sorted((ler_json(ep.trabalho / "fontes.json", {}) or {}).keys()),
        "musicas": sorted(p.name for p in ep.musicas_dir.glob("*")) if ep.musicas_dir.exists() else [],
        "perfil": ep.config.get("perfil"),
        "ajustes": ep.config.get("sobrescrever_perfil"),
        "trilha_clima": ep.config.get("trilha_clima"),
    })


def produzir(episodio: str | None = None, canal: str | None = None, tema: str | None = None,
             referencia: str | None = None, duracao: float | None = None, de: str | None = None,
             ate: str | None = None, refazer: tuple[str, ...] = (), provedor_llm: str | None = None,
             provedor_voz: str | None = None, texto: str | None = None, mistura: dict | None = None,
             trilha_clima: str | None = None, reexportar: bool = False, opcoes_video: dict | None = None,
             revisar_abertura: bool = False, metadados: dict | None = None, revisar_cenas: bool = False) -> dict:
    from . import abertura_editorial, revisao_cenas

    for e in (de, ate, *refazer):
        if e and e not in ETAPAS:
            raise ErroFluxo(f"etapa desconhecida: {e} (etapas: {', '.join(ETAPAS)})")
    ep = abrir_ou_criar(episodio, canal, tema, referencia, duracao, texto, mistura, trilha_clima, opcoes_video, metadados)
    ep.garantir_pastas()
    if revisar_abertura:
        abertura_editorial.ativar(ep)
    if revisar_cenas:
        revisao_cenas.ativar(ep)
    revisao = abertura_editorial.ativa(ep)
    i0 = ETAPAS.index(de) if de else 0
    i1 = ETAPAS.index(ate) + 1 if ate else len(ETAPAS)
    estado_p = ep.trabalho / "producao.json"
    estado = ler_json(estado_p, {"etapas": {}})
    inicio_total = time.time()
    resultado = {"episodio": ep.nome, "pasta": str(ep.pasta)}
    aprovacao = None
    for etapa in ETAPAS[i0:i1]:
        if reexportar and etapa not in ("render", "publicacao", "verificar", "shorts"):
            continue
        n = ETAPAS.index(etapa) + 1
        if revisao and n > ETAPAS.index("timeline") + 1 and aprovacao is None:
            aprovacao = abertura_editorial.exigir_aprovacao(ep)
        log(f"\n=== [{n}/{len(ETAPAS)}] {etapa} ===")
        t0 = time.time()
        try:
            resumo = _executar(ep, etapa, etapa in refazer, estado, provedor_llm, provedor_voz, resultado, aprovacao)
        except ErroFluxo as e:
            estado["etapas"][etapa] = {"status": "erro", "erro": str(e)[:2000], "quando": _agora()}
            gravar_json(estado_p, estado)
            log(f"[produzir] parou em '{etapa}'. Corrija e rode de novo: fv produzir {ep.nome} --de {etapa}")
            raise
        estado["etapas"][etapa] = {"status": "ok", "segundos": round(time.time() - t0, 1), "quando": _agora(),
                                   **(resumo or {})}
        gravar_json(estado_p, estado)
        if revisao and etapa == "timeline":
            abertura = abertura_editorial.preparar(ep)
            if abertura["estado"] == "pronta":
                resultado["abertura"] = abertura
                break
        if etapa == "timeline" and revisao_cenas.ativa(ep) and not revisao_cenas.aprovada(ep) and i1 > n:
            cenas = revisao_cenas.estado(ep)
            resultado["revisao_cenas"] = {"cenas": len(cenas["cenas"]), "fracas": cenas["fracas"]}
            log(f"[cenas] montagem pronta para revisar: {len(cenas['cenas'])} cenas, {cenas['fracas']} fraca(s). "
                "Aprove no painel (aba Cenas) para exportar.")
            break
    resultado["segundos"] = round(time.time() - inicio_total, 1)
    _resumo_final(ep, resultado)
    return resultado


def _agora() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _executar(ep: Episodio, etapa: str, forcar: bool, estado: dict, provedor_llm, provedor_voz, resultado,
              aprovacao=None) -> dict:
    perfil = ep.perfil()
    if etapa == "roteiro":
        from .roteirista import contar_palavras, gerar
        d = gerar(ep, provedor=provedor_llm, forcar=forcar)
        return {"paragrafos": len(d["paragrafos"]), "palavras": contar_palavras(d), "titulo": d["titulos"][0]}
    if etapa == "narracao":
        from .narrador import narrar
        m = narrar(ep, provedor_voz, forcar)
        return {"duracao_s": m.get("duracao"), "provedor": m.get("provedor"), "ppm": m.get("ppm")}
    if etapa == "midia":
        from .banco import preparar
        m = preparar(ep, forcar)
        em_uso = {f for p in m["paragrafos"].values() for f in p["fontes"]}
        return {"clipes": len(em_uso)}
    if etapa == "analisar":
        from .analise import analisar
        a = analisar(ep, perfil)
        return {"fontes": len(a["fontes"]), "planos": len(a["planos"])}
    if etapa == "timeline":
        from .montagem import gravar_timeline, montar
        base = _base_timeline(ep)
        if ep.timeline.exists() and not forcar and estado.get("timeline_base") == base:
            log("[timeline] nada mudou desde a última montagem: timeline.json mantida (com suas edições)")
        else:
            from .diretor import dirigir
            from .revisao_cenas import substituir_fracas
            gravar_timeline(ep, substituir_fracas(ep, perfil, dirigir(ep, perfil, montar(ep, perfil))), True)
            estado["timeline_base"] = base
        tl = ler_json(ep.timeline)
        return {"itens": len(tl["video"]), "duracao_s": tl["duracao"], "para_revisar": len(tl["para_revisar"])}
    if etapa == "render":
        from .render import render
        destino = render(ep)
        if perfil.get("estilo_video", {}).get("formato") == "ambos":
            render(ep, formato="vertical")
        resultado["video"] = str(destino)
        return {"video": destino.name}
    if etapa == "thumbnail":
        from .thumbnail import gerar
        from .abertura_editorial import instalar_capas
        saidas = instalar_capas(ep, aprovacao) if aprovacao else gerar(ep)
        resultado["thumbnails"] = [str(s) for s in saidas]
        return {"variantes": len(saidas)}
    if etapa == "publicacao":
        from .publicacao import gerar
        if aprovacao:
            if not resultado.get("thumbnails"):
                from .abertura_editorial import instalar_capas
                instalar_capas(ep, aprovacao)
            escolha = aprovacao["escolha"]
            p = gerar(ep, preferencia={"titulo": escolha["titulo"], "thumbnail": escolha["capa"]})
        else:
            p = gerar(ep)
        resultado["publicacao"] = str(ep.saida / "PUBLICAR.md")
        resultado["titulo"] = p["titulo"]
        resultado["thumbnails"] = p["thumbnails"]
        resultado["avisos"] = p["avisos"]
        return {"capitulos": len(p["capitulos"]), "tags": len(p["tags"])}
    if etapa == "verificar":
        from .verificar import verificar_episodio
        r = verificar_episodio(ep)
        resultado["verificacao_ok"] = r["ok"]
        if not r["ok"]:
            raise ErroFluxo(f"verificação falhou: {r['checks']}")
        from .diretor_revisao import revisar
        video = ep.saida / f"{ep.nome}_{perfil['nome']}_{perfil['formato']}.mp4"
        n_revisao = revisar(ep, perfil, video) if video.is_file() else 0
        return {"ok": True, "duracao_s": r["duracao_s"], "tamanho_mb": r["tamanho_mb"], "revisao_ia": n_revisao}
    if etapa == "shorts":
        from .shorts import gerar
        s = gerar(ep)
        resultado["shorts"] = [x["arquivo"] for x in s]
        return {"shorts": len(s)}
    raise ErroFluxo(f"etapa desconhecida: {etapa}")


def _resumo_final(ep: Episodio, r: dict) -> None:
    status = ("AGUARDANDO APROVAÇÃO" if r.get("abertura") else
              "AGUARDANDO REVISÃO DAS CENAS" if r.get("revisao_cenas") else "PRONTO")
    linhas = ["", "=" * 60, f"{status}: {ep.nome}  ({r['segundos'] / 60:.1f} min)"]
    if r.get("titulo"):
        linhas.append(f"  título:     {r['titulo']}")
    if r.get("video"):
        linhas.append(f"  vídeo:      {r['video']}")
    if r.get("thumbnails"):
        linhas.append(f"  thumbnail:  {r['thumbnails'][0]}  (+{len(r['thumbnails']) - 1} variantes)")
    if r.get("publicacao"):
        linhas.append(f"  publicar:   {r['publicacao']}  (título, descrição, tags para copiar)")
    for x in r.get("shorts") or []:
        linhas.append(f"  short:      {x}")
    for a in r.get("avisos") or []:
        linhas.append(f"  aviso:      {a}")
    linhas.append("=" * 60)
    log("\n".join(linhas))
