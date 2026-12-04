"""fv — fluxo de vídeo local, reutilizável entre canais.

Uso (de dentro de fluxo-video/):  .\\fv.ps1 <comando> [opções]
  ambiente                         versões das ferramentas
  novo <episodio> --perfil P       cria a pasta do episódio
  pesquisar "termo" [--top 20]     busca no YouTube ordenada por visualizações (não baixa nada)
  ler <episodio> [--url URL]       transcrição, capítulos e trechos mais repetidos (não baixa vídeo)
  baixar <episodio> [--limite N]   yt-dlp: links.txt -> fontes/baixados/ (URL | 1:20-1:35 baixa só o trecho)
  analisar <episodio> [--sem-clip] cortes, CLIP e transcrição (com cache)
  timeline <episodio> [--forcar]   gera timeline.json editável
  render <episodio> [--formato vertical] [--ate 90]
  verificar <episodio>             ffprobe + decodificação + folha de quadros
  buscar <episodio> "descrição"    triagem CLIP de planos (não é identificação)
  trocar <episodio> <id> ...       troca o take de um item da timeline
  recortar <episodio> --fonte F --de S --ate S   trecho de uma fonte vira o episódio (áudio da própria fonte)
  enquadrar <episodio>             calcula o enquadramento no rosto de quem fala e grava na timeline
  tudo <episodio>                  analisar + timeline (se não existir) + render + verificar

Estúdio de 1 clique:
  canal <nome> --referencia URL    aprende o estilo de 1 a 5 vídeos e grava perfis/<nome>.json
  produzir --canal P --tema "..."  roteiro, voz, mídia, edição, thumbnail e pacote de publicação
  produzir <episodio> [--de etapa] retoma/refaz um episódio (etapas: roteiro narracao midia analisar
                                   timeline render thumbnail publicacao verificar)
  roteiro | narrar | midia | thumbnail | publicacao <episodio>   cada etapa isolada
  publicar <episodio> [--confirmar]   revisão local ou envio autorizado ao YouTube
  acervo importar <pasta> [--origem mixkit] [--restrito]        vídeos/músicas baixados à mão -> acervo/ e trilhas/
  acervo indexar | acervo listar
  painel [--porta 8765]            interface no navegador (ou dê dois cliques em Estudio.cmd)

Ponte Flow (Google Flow, geração em lote pelo Agent oficial):
  flow preparar <episodio> [--tipo imagem|video] [--por-paragrafo auto|N] [--tamanho 40] [--conta ID]
  flow importar <episodio> [arquivos/ZIPs...] [--lote COD-L01] [--mover]   sem arquivos: a pasta vigiada
  flow status <episodio>           cenas, pacotes e o que já entrou
  flow api <episodio> --lote COD-L01   gera o que falta do pacote pela Gemini API (pago; GEMINI_TETO_USD_*)
"""
from __future__ import annotations

import argparse
import sys

from motor.util import ErroFluxo, configurar_saida_utf8, gravar_json, ler_json, log


def cmd_flow(a):
    import json
    from pathlib import Path
    from motor import ponte_flow
    from motor.episodio import Episodio
    ep = Episodio.abrir(a.episodio)
    if a.acao == "preparar":
        r = ponte_flow.preparar(ep, a.tipo, a.por_paragrafo, a.tamanho, a.modelo, a.conta, a.refazer)
        for l in r["lotes"]:
            log(f"  {l['codigo']}: {l['total']} {l['tipo']}(s), {l['status']} -> {Path(r['pasta_pacotes']) / l['codigo'] / 'instrucao.txt'}")
        return
    if a.acao == "api":  # caminho D: gera o que falta do pacote pela Gemini API (pago, com teto)
        if not a.lote:
            raise ErroFluxo("informe o pacote: fv flow api <episodio> --lote COD-L01")
        rel = ponte_flow.gerar_pela_api(ep, a.lote)
        for e in rel["erros"]:
            log(f"  erro: {e}")
        if rel["erros"] and not rel["importados"]:
            raise ErroFluxo(rel["erros"][-1])
        return
    if a.acao == "status":
        r = ponte_flow.resumo(ep)
        print(json.dumps({k: r[k] for k in ("codigo", "total", "importadas", "conferir", "pasta_vigiada")} |
                         {"lotes": [{k: l[k] for k in ("codigo", "tipo", "status", "total", "importados")} for l in r["lotes"]]},
                         ensure_ascii=False, indent=2))
        return
    arquivos = [Path(x) for x in a.arquivos]
    if not arquivos:  # sem lista: o que a pasta vigiada tem com o código deste episódio
        codigo = ponte_flow.estado(ep)["codigo"]
        arquivos = [p for p in ponte_flow.candidatos_pasta() if ponte_flow.dono(p.name, {codigo: ep.nome})]
    if not arquivos:
        raise ErroFluxo(f"nenhum arquivo para importar (pasta vigiada: {ponte_flow.pasta_vigiada()})")
    rel = ponte_flow.importar(ep, arquivos, a.lote, not a.sem_clip)
    if a.mover:
        ponte_flow.arquivar([p for p in arquivos if p.parent.resolve() in
                             {ponte_flow.pasta_vigiada().resolve(), (Path.home() / "Downloads").resolve()}], ep.nome)
    for s in rel["sobras"]:
        log(f"  sem cena livre: {s}")
    for e in rel["erros"]:
        log(f"  erro: {e}")


def cmd_ambiente(a):
    import shutil
    import subprocess
    linhas = []

    def v(nome, cmd):
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=60).stdout.strip().splitlines()
            linhas.append(f"{nome:16} {out[0] if out else '?'}")
        except Exception as e:
            linhas.append(f"{nome:16} INDISPONÍVEL ({e.__class__.__name__})")

    v("ffmpeg", ["ffmpeg", "-version"])
    v("ffprobe", ["ffprobe", "-version"])
    v("yt-dlp", ["yt-dlp", "--version"])
    v("node", ["node", "--version"])
    for mod in ("faster_whisper", "scenedetect", "clip", "torch", "ctranslate2", "cv2"):
        try:
            m = __import__(mod)
            linhas.append(f"{mod:16} {getattr(m, '__version__', 'ok')}")
        except Exception as e:
            linhas.append(f"{mod:16} ERRO {e}")
    try:
        import torch
        linhas.append(f"{'cuda':16} {torch.cuda.is_available()}")
    except Exception:
        pass
    from motor.util import MOTION
    pj = MOTION / "node_modules" / "remotion" / "package.json"
    linhas.append(f"{'remotion':16} {ler_json(pj)['version'] if pj.exists() else 'NÃO INSTALADO'}")
    lc = shutil.which("LosslessCut") or _losslesscut()
    linhas.append(f"{'LosslessCut':16} {lc or 'não encontrado'}")
    print("\n".join(linhas))


def _losslesscut():
    import glob
    import os
    padroes = [os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\ch.LosslessCut*\**\LosslessCut.exe"),
               os.path.expandvars(r"%LOCALAPPDATA%\Programs\LosslessCut\LosslessCut.exe"),
               r"C:\Program Files\LosslessCut\LosslessCut.exe"]
    for p in padroes:
        achados = glob.glob(p, recursive=True)
        if achados:
            return achados[0]
    return None


def main(argv=None):
    configurar_saida_utf8()
    p = argparse.ArgumentParser(prog="fv", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("ambiente")
    s = sub.add_parser("novo"); s.add_argument("episodio"); s.add_argument("--perfil", required=True); s.add_argument("--titulo", default="")
    s = sub.add_parser("baixar"); s.add_argument("episodio"); s.add_argument("--limite", type=int); s.add_argument("--altura-max", type=int, default=1080)
    s.add_argument("--margem", type=float, default=0.0, help="segundos extras antes/depois de cada trecho")
    s = sub.add_parser("pesquisar"); s.add_argument("termo"); s.add_argument("--top", type=int, default=20)
    s.add_argument("--ordem", choices=["views", "relevancia"], default="views")
    s = sub.add_parser("ler"); s.add_argument("episodio"); s.add_argument("--url")
    s = sub.add_parser("analisar"); s.add_argument("episodio"); s.add_argument("--sem-clip", action="store_true")
    s = sub.add_parser("timeline"); s.add_argument("episodio"); s.add_argument("--forcar", action="store_true"); s.add_argument("--sem-clip", action="store_true")
    s = sub.add_parser("previa", help="renderiza a abertura para revisão")
    s.add_argument("episodio")
    s.add_argument("--segundos", type=int, choices=[30, 60], default=30)
    s.add_argument("--inicio", type=float, help="início do trecho em segundos")
    s.add_argument("--fim", type=float, help="fim do trecho em segundos")
    s.add_argument("--formato", choices=["horizontal", "vertical"])
    s.add_argument("--snapshot", help=argparse.SUPPRESS)
    s = sub.add_parser("render"); s.add_argument("episodio"); s.add_argument("--formato", choices=["horizontal", "vertical"]); s.add_argument("--ate", type=float); s.add_argument("--saida")
    s.add_argument("--enquadramento", choices=["fundo_desfocado", "corte_central", "rosto_falante"], help="só para --formato vertical")
    s = sub.add_parser("verificar"); s.add_argument("episodio"); s.add_argument("--formato", choices=["horizontal", "vertical"]); s.add_argument("--arquivo")
    s = sub.add_parser("buscar"); s.add_argument("episodio"); s.add_argument("descricao"); s.add_argument("--top", type=int, default=5)
    s = sub.add_parser("trocar"); s.add_argument("episodio"); s.add_argument("id")
    s.add_argument("--candidato", type=int, help="usa o candidato N (1..3) listado no item")
    s.add_argument("--fonte"); s.add_argument("--entrada", type=float)
    s = sub.add_parser("recortar"); s.add_argument("episodio"); s.add_argument("--fonte", required=True)
    s.add_argument("--de", type=float, required=True); s.add_argument("--ate", type=float, required=True); s.add_argument("--forcar", action="store_true")
    s = sub.add_parser("enquadrar"); s.add_argument("episodio"); s.add_argument("--recalcular", action="store_true", help="refaz também os automáticos já gravados (nunca os manuais)")
    s = sub.add_parser("tudo"); s.add_argument("episodio"); s.add_argument("--formato", choices=["horizontal", "vertical"]); s.add_argument("--ate", type=float)
    # ---- estúdio de 1 clique
    from motor.estudio import ETAPAS
    s = sub.add_parser("canal", help="aprende o estilo de vídeos de referência e grava um perfil")
    s.add_argument("nome"); s.add_argument("--referencia", action="append", required=True, help="URL (repita para até 5)")
    s.add_argument("--nicho", default=""); s.add_argument("--publico", default="")
    s.add_argument("--idioma", help="pt, en, es… (padrão: o da referência)")
    s.add_argument("--minutos", type=float, default=8, help="analisa só o começo de cada referência (0 = inteira)")
    s.add_argument("--formato", choices=["horizontal", "vertical"], default="horizontal")
    s.add_argument("--sem-llm", action="store_true", help="não gera o guia de estilo do roteiro")
    s.add_argument("--forcar", action="store_true")
    s = sub.add_parser("produzir", help="vídeo inteiro: roteiro, voz, mídia, edição, thumbnail e publicação")
    s.add_argument("episodio", nargs="?", help="nome do episódio (existente para retomar; novo para criar)")
    s.add_argument("--canal", help="perfil do canal (obrigatório para episódio novo)")
    s.add_argument("--tema"); s.add_argument("--referencia", help="vídeo do YouTube para modelar o assunto")
    s.add_argument("--duracao", type=float, help="duração alvo em minutos (padrão: a do perfil)")
    s.add_argument("--de", choices=ETAPAS); s.add_argument("--ate", choices=ETAPAS)
    s.add_argument("--refazer", action="append", default=[], choices=ETAPAS, help="ignora o cache dessa etapa")
    from motor.roteirista import PROVEDORES_LLM
    s.add_argument("--llm", choices=PROVEDORES_LLM); s.add_argument("--voz", choices=["piper", "windows", "elevenlabs"])
    s.add_argument("--roteiro-arquivo", help="seu roteiro pronto (.txt, parágrafos separados por linha em branco); o LLM só faz buscas e metadados")
    s.add_argument("--metadados-arquivo", help="JSON com titulos, descricao e tags seus (ex.: do 'Colar do chat'); têm preferência na publicação")
    s.add_argument("--imagens-pct", help="parte do tempo de tela em imagens, 0 a 100 (ou 'auto'); só neste vídeo")
    s.add_argument("--origem-imagens", choices=["usuario_e_ia", "usuario", "ia"], help="de onde vêm as imagens da mistura")
    from motor.estilos_video import MOTORES, PRESETS
    s.add_argument("--estilo", choices=["canal", *PRESETS])
    s.add_argument("--motor", choices=MOTORES)
    s.add_argument("--formato", choices=["horizontal","vertical","ambos"])
    s.add_argument("--legenda", choices=["canal","bloco","palavra","discreta","desligada"])
    s.add_argument("--autorizar-ia", action="store_true", default=None)
    s.add_argument("--revisor", action="store_true", default=None)
    s.add_argument("--teto-chamadas", type=int)
    s.add_argument("--trilha-clima", help="clima da música neste vídeo")
    s.add_argument("--reexportar", action="store_true", help="usa a timeline existente e atualiza as entregas sem gerar nova thumbnail")
    s.add_argument("--revisar-abertura", action="store_true", help="prepara título, capa e até 20 s para aprovar antes da exportação")
    s.add_argument("--revisar-cenas", action="store_true", help="para depois da montagem para você revisar as cenas (aprove no painel ou com 'fv cenas --aprovar')")
    s = sub.add_parser("abertura", help="consulta, prepara ou aprova a abertura antes da exportação")
    s.add_argument("episodio")
    modos = s.add_mutually_exclusive_group()
    modos.add_argument("--preparar", action="store_true")
    modos.add_argument("--aprovar", action="store_true")
    s.add_argument("--versao")
    s.add_argument("--titulo")
    s.add_argument("--capa")
    s = sub.add_parser("roteiro"); s.add_argument("episodio"); s.add_argument("--tema"); s.add_argument("--referencia")
    s.add_argument("--duracao", type=float); s.add_argument("--llm", choices=PROVEDORES_LLM); s.add_argument("--forcar", action="store_true")
    s = sub.add_parser("narrar"); s.add_argument("episodio"); s.add_argument("--voz", choices=["piper", "windows", "elevenlabs"]); s.add_argument("--forcar", action="store_true")
    s = sub.add_parser("midia"); s.add_argument("episodio"); s.add_argument("--forcar", action="store_true")
    s = sub.add_parser("thumbnail"); s.add_argument("episodio")
    s = sub.add_parser("publicacao"); s.add_argument("episodio")
    s = sub.add_parser("publicar", help="revisa, envia ou acompanha a publicação no YouTube")
    s.add_argument("episodio")
    s.add_argument("--privacidade", choices=("private", "unlisted"), default="private")
    s.add_argument("--agendar", metavar="DATA_HORA", help='ex.: "2026-11-30 18:00", horário de Brasília')
    s.add_argument("--canal-id", help="canal conectado, para perfis sem vínculo")
    s.add_argument("--confirmar", action="store_true", help="autoriza o envio ou a retomada da revisão")
    modos = s.add_mutually_exclusive_group()
    modos.add_argument("--status", action="store_true", help="consulta o andamento local sem acessar o YouTube")
    modos.add_argument("--verificar", action="store_true", help="verifica o vídeo já recebido pelo YouTube")
    modos.add_argument("--retomar", action="store_true", help="continua a tentativa registrada com --confirmar")
    s = sub.add_parser("shorts", help="Shorts verticais a partir do vídeo (método yt-shorts)"); s.add_argument("episodio")
    s = sub.add_parser("gancho", help="nota de gancho de um texto (fórmulas do youtube-agent-skill)"); s.add_argument("texto")
    s = sub.add_parser("acervo", help="bibliotecas locais (vídeos/músicas baixados à mão, ex.: Mixkit)")
    s.add_argument("acao", choices=["importar", "indexar", "listar"]); s.add_argument("pasta", nargs="?")
    s.add_argument("--origem", default="mixkit", help="mixkit (padrão), proprio ou outro nome"); s.add_argument("--licenca")
    s.add_argument("--restrito", action="store_true", help="itens sem uso comercial (ex.: Mixkit Restricted License)")
    s.add_argument("--mover", action="store_true", help="move em vez de copiar"); s.add_argument("--todos", action="store_true",
                                                                                                  help="importa todos os vídeos/áudios da pasta, sem filtrar pelo prefixo da origem")
    s.add_argument("--perfil", help="indexar com os ajustes de um perfil (padrão: _base)")
    s = sub.add_parser("painel", help="abre o painel do estúdio no navegador (http://127.0.0.1:8765)")
    s.add_argument("--porta", type=int, default=8765); s.add_argument("--sem-abrir", action="store_true")
    s = sub.add_parser("cenas", help="revisão das cenas antes do render: lista, gera por IA ou aprova")
    s.add_argument("episodio"); s.add_argument("--aprovar", action="store_true", help="aprova e exporta (render em diante)")
    s.add_argument("--ia", metavar="ID", help="gera por IA a imagem da cena ID")
    s = sub.add_parser("flow", help="Ponte Flow: prompts e pacotes para o Agent do Google Flow e importação do que baixar")
    s.add_argument("acao", choices=["preparar", "importar", "status", "api"]); s.add_argument("episodio")
    s.add_argument("arquivos", nargs="*", help="ZIPs ou imagens/vídeos baixados (importar)")
    s.add_argument("--tipo", choices=["imagem", "video"], default="imagem"); s.add_argument("--por-paragrafo", default="auto")
    s.add_argument("--tamanho", type=int, default=40); s.add_argument("--modelo"); s.add_argument("--conta")
    s.add_argument("--refazer", action="store_true", help="reescreve os prompts que ainda não têm arquivo")
    s.add_argument("--lote", help="pacote de origem dos arquivos sem código no nome")
    s.add_argument("--mover", action="store_true", help="depois de importar, move os arquivos para _importados/")
    s.add_argument("--sem-clip", action="store_true")
    s = sub.add_parser("studio", help="opera os serviços locais do Studio OS em JSON")
    s.add_argument("acao", choices=["ler", "aplicar"]); s.add_argument("recurso")
    s.add_argument("--dados", default="{}"); s.add_argument("--executar", action="store_true")
    a = p.parse_args(argv)

    try:
        if a.cmd == "ambiente":
            return cmd_ambiente(a)
        if a.cmd == "canal":
            from motor.estilo import criar_canal
            criar_canal(a.nome, a.referencia, a.nicho, a.publico, a.idioma, a.minutos or None, a.formato,
                        not a.sem_llm, a.forcar)
            return
        if a.cmd == "produzir":
            from motor.estudio import produzir
            from pathlib import Path
            texto = Path(a.roteiro_arquivo).read_text(encoding="utf-8-sig") if a.roteiro_arquivo else None
            mistura = None
            if a.imagens_pct is not None or a.origem_imagens:
                mistura = {}
                if a.imagens_pct is not None:
                    mistura["imagens_pct"] = None if a.imagens_pct.lower() == "auto" else float(a.imagens_pct)
                if a.origem_imagens:
                    mistura["origem_imagens"] = a.origem_imagens
            produzir(a.episodio, a.canal, a.tema, a.referencia, a.duracao, a.de, a.ate, tuple(a.refazer), a.llm, a.voz,
                     texto, mistura, trilha_clima=a.trilha_clima, reexportar=a.reexportar,
                     opcoes_video={k:getattr(a,k) for k in ('estilo','motor','formato','legenda','revisor','autorizar_ia','teto_chamadas') if getattr(a,k) is not None},
                     revisar_abertura=a.revisar_abertura, revisar_cenas=a.revisar_cenas,
                     metadados=__import__("json").loads(Path(a.metadados_arquivo).read_text(encoding="utf-8-sig")) if a.metadados_arquivo else None)
            return
        if a.cmd == "abertura":
            import json
            from motor import abertura_editorial
            from motor.episodio import Episodio

            ep = Episodio.abrir(a.episodio)
            if a.preparar:
                dados = abertura_editorial.preparar(ep)
            elif a.aprovar:
                dados = abertura_editorial.aprovar(ep, {"versao": a.versao, "titulo": a.titulo, "capa": a.capa})
            else:
                dados = abertura_editorial.estado(ep)
            print(json.dumps(dados, ensure_ascii=False, indent=2))
            return
        if a.cmd == "gancho":
            from motor.ganchos import nota
            r = nota(a.texto)
            print(f"{r['nota']}/100 ({r['faixa']})  " + "  ".join(f"{k}={v}" for k, v in r["propriedades"].items()))
            print(f"mais fraca: {r['mais_fraca']} — {r['como_melhorar']}")
            return
        if a.cmd == "publicar":
            from motor.studio_servicos import publicar_cli
            if a.retomar and not a.confirmar:
                raise ErroFluxo("Use --retomar --confirmar depois de conferir o estado da tentativa.")
            return publicar_cli(a)
        if a.cmd == "flow":
            return cmd_flow(a)
        if a.cmd == "cenas":
            from motor import revisao_cenas
            from motor.episodio import Episodio
            ep = Episodio.abrir(a.episodio)
            if a.ia:
                revisao_cenas.gerar_ia(ep, a.ia)
            if a.aprovar:
                revisao_cenas.aprovar(ep)
                from motor.estudio import produzir
                produzir(ep.nome, de="render")
                return
            e = revisao_cenas.estado(ep)
            log(f"{ep.nome}: {e['estado']}, {len(e['cenas'])} cenas, {e['fracas']} fraca(s)")
            for c in e["cenas"]:
                marca = "!" if c.get("fraca") else "IA" if c.get("ia_automatica") else " "
                log(f"  {marca:>2} {c['id']} {c['inicio']:6.1f}s {c.get('fonte') or c.get('animacao') or ''}: {c['frase'][:70]}")
            return
        if a.cmd == "studio":
            from motor.studio_servicos import cli
            cli(a.acao, a.recurso, a.dados, a.executar)
            return
        if a.cmd == "painel":
            from motor.painel import servir
            servir(a.porta, not a.sem_abrir)
            return
        if a.cmd == "acervo":
            from motor import biblioteca
            if a.acao == "importar":
                if not a.pasta:
                    raise ErroFluxo("informe a pasta: fv acervo importar C:/Users/voce/Downloads --origem mixkit")
                biblioteca.importar(a.pasta, a.origem, a.restrito, a.mover, a.licenca, a.todos)
            elif a.acao == "indexar":
                log(f"[acervo] {biblioteca.indexar(a.perfil)} vídeo(s) prontos para a busca")
            else:
                linhas = biblioteca.listar()
                for l in linhas:
                    uso = "" if l["uso_comercial"] else "  [SEM uso comercial]"
                    print(f"{l['tipo']:7} {l['arquivos']:4} arq. {l['mb']:8.1f} MB  {l['pasta']}  — {l['origem']}: {l['licenca']}{uso}")
                if not linhas:
                    print("bibliotecas vazias: acervo/, trilhas/ e efeitos/ (use 'fv acervo importar <pasta>')")
            return
        from motor.episodio import Episodio, criar_episodio
        if a.cmd == "pesquisar":
            from motor.youtube import hms, pesquisar
            for k, r in enumerate(pesquisar(a.termo, a.top, a.ordem), 1):
                v = f"{r['views']:>13,}" if r["views"] else "            ?"
                print(f"{k:2d}. {v} views  {hms(r['duracao']):>8}  {r['canal']} — {r['titulo']}")
                print(f"    {r['url']}")
            return
        if a.cmd == "novo":
            ep = criar_episodio(a.episodio, a.perfil, a.titulo)
            log(f"criado: {ep.pasta}")
            return
        ep = Episodio.abrir(a.episodio)
        if a.cmd == "baixar":
            from motor.fontes import baixar
            baixar(ep, a.limite, a.altura_max, a.margem)
        elif a.cmd == "ler":
            from motor.youtube import ler
            ler(ep, a.url)
        elif a.cmd == "analisar":
            from motor.analise import analisar
            analisar(ep, ep.perfil(), usar_clip=not a.sem_clip)
        elif a.cmd == "timeline":
            from motor.montagem import gravar_timeline, montar
            gravar_timeline(ep, montar(ep, ep.perfil(), usar_clip=not a.sem_clip), a.forcar)
        elif a.cmd == "previa":
            from motor.edicao import renderizar_previa
            log(f"Prévia pronta: {renderizar_previa(ep, a.segundos, a.snapshot, inicio=a.inicio, fim=a.fim, formato=a.formato)}")
        elif a.cmd == "render":
            from motor.render import render
            log(f"pronto: {render(ep, a.formato, a.ate, a.saida, a.enquadramento)}")
        elif a.cmd == "verificar":
            verificar_ep(ep, a.formato, a.arquivo)
        elif a.cmd == "buscar":
            from motor.analise import buscar
            for r in buscar(ep, a.descricao, a.top):
                print(f"{r['score']:.4f}  {r['fonte']}  {r['inicio']:8.2f}s – {r['fim']:8.2f}s  "
                      f"(plano {r['plano']})  quadro: trabalho/analise/quadros/{r['fonte']}/{r['plano']:04d}.jpg")
            print("Obs.: score CLIP é triagem visual; confirme a cena antes de usar.")
        elif a.cmd == "trocar":
            trocar(ep, a)
        elif a.cmd == "recortar":
            from motor.corte import recortar
            recortar(ep, a.fonte, a.de, a.ate, a.forcar)
        elif a.cmd == "enquadrar":
            enquadrar(ep, a.recalcular)
        elif a.cmd == "roteiro":
            from motor.roteirista import gerar
            gerar(ep, a.tema, a.referencia, a.duracao, a.llm, a.forcar)
        elif a.cmd == "narrar":
            from motor.narrador import narrar
            narrar(ep, a.voz, a.forcar)
        elif a.cmd == "midia":
            from motor.banco import preparar
            preparar(ep, a.forcar)
        elif a.cmd == "thumbnail":
            from motor.thumbnail import gerar
            for t in gerar(ep):
                print(t)
        elif a.cmd == "publicacao":
            from motor.publicacao import gerar
            gerar(ep)
        elif a.cmd == "shorts":
            from motor.shorts import gerar
            for s_ in gerar(ep):
                print(s_["arquivo"])
        elif a.cmd == "tudo":
            from motor.analise import analisar
            from motor.montagem import gravar_timeline, montar
            from motor.render import render
            perfil = ep.perfil()
            analisar(ep, perfil)
            if not ep.timeline.exists():
                gravar_timeline(ep, montar(ep, perfil), False)
            else:
                log("[tudo] timeline.json existente mantida (use 'timeline --forcar' para recriar)")
            render(ep, a.formato, a.ate)
            verificar_ep(ep, a.formato, None)
    except ErroFluxo as e:
        print(f"ERRO: {e}", file=sys.stderr)
        return 2


def verificar_ep(ep, formato, arquivo):
    from motor.verificar import verificar_episodio
    return verificar_episodio(ep, formato, arquivo)


def trocar(ep, a):
    from motor.edicao import aprovacoes_em_rascunho

    tl = ler_json(ep.timeline)
    item = next((i for i in tl["video"] if i["id"] == a.id), None)
    if not item or item["tipo"] != "clipe":
        raise ErroFluxo(f"clipe '{a.id}' não encontrado na timeline")
    if item.get("aprovada") or item["id"] in aprovacoes_em_rascunho(ep):
        raise ErroFluxo(f"Cena {a.id} travada. Destrave-a no editor antes de trocar o clipe.")
    antes = (item["fonte"], item["entrada"])
    if a.candidato:
        c = (item.get("candidatos") or [])[a.candidato - 1:a.candidato]
        if not c:
            raise ErroFluxo(f"{a.id} não tem candidato {a.candidato}")
        item["fonte"], item["entrada"] = c[0]["fonte"], c[0]["entrada"]
        item["confianca"] = c[0].get("score")
    else:
        if a.fonte:
            item["fonte"] = a.fonte
        if a.entrada is not None:
            item["entrada"] = a.entrada
    item["saida"] = round(item["entrada"] + item["fim"] - item["inicio"], 3)
    if (item.get("enquadramento") or {}).get("origem") == "auto":
        item.pop("enquadramento")  # calculado para o take antigo
    item["selecao"] = "manual"
    item["revisar"] = False
    item["motivo"] = "trocado manualmente"
    tl["para_revisar"] = [i["id"] for i in tl["video"] if i.get("revisar") and not i.get("aprovada")]
    gravar_json(ep.timeline, tl)
    log(f"{a.id}: {antes} -> ({item['fonte']}, {item['entrada']}). Rode 'render' (só esse segmento é refeito).")


def enquadrar(ep, recalcular=False):
    from pathlib import Path
    from motor import enquadramento
    from motor.edicao import aprovacoes_em_rascunho
    from motor.fontes import fontes_registradas
    tl = ler_json(ep.timeline)
    perfil = ep.perfil(tl["perfil"])
    cfg, fps = perfil["vertical"]["rosto"], int(tl["fps"])
    fontes = fontes_registradas(ep)
    revisoes = aprovacoes_em_rascunho(ep)
    alterado = False
    for item in tl["video"]:
        if item["tipo"] != "clipe":
            continue
        if item.get("aprovada") or item["id"] in revisoes:
            print(f"{item['id']} (cena travada)")
            continue
        e = item.get("enquadramento") or {}
        if e.get("origem") == "manual" or (e and not recalcular and enquadramento.vale_para(e, item)):
            situacao = "mantido"
        else:
            n = round(item["fim"] * fps) - round(item["inicio"] * fps)
            e = {**enquadramento.calcular(Path(fontes[item["fonte"]]["caminho"]), float(item["entrada"]), n / fps, cfg,
                                          ep.trabalho / "enquadramento"), **enquadramento.marca(item)}
            item["enquadramento"] = e
            situacao = "calculado"
            alterado = True
        resumo = " | ".join(f"{t['inicio']:.1f}-{t['fim']:.1f}s {t.get('rosto') or '—'} cx={t['cx']}" for t in e["trechos"])
        print(f"{item['id']} ({situacao}, {e.get('rostos', '?')} rosto(s)): {resumo}")
    if alterado:
        gravar_json(ep.timeline, tl)
    log("Edite item.enquadramento.trechos[].cx (0 = esquerda, 1 = direita) e marque \"origem\": \"manual\" para fixar.")


if __name__ == "__main__":
    sys.exit(main() or 0)
