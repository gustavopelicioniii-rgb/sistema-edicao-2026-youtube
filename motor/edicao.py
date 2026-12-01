"""Editor de timeline. O navegador envia apenas alterações sobre a versão lida.

get(nome), salvar_rascunho(nome, dados) e aplicar(nome, dados, enfileirar=...)
são os pontos de entrada do painel. enfileirar recebe argv de fv.py e deve
levantar uma exceção se a tarefa não foi aceita.
"""
from __future__ import annotations

import bisect
import hashlib
import json
import math
import os
import re
import secrets
import subprocess
import threading
import wave
from copy import deepcopy
from functools import cache
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from urllib.parse import quote

from motor.efeitos import MOVIMENTOS
from motor.episodio import Episodio
from motor.fontes import EXT_VIDEO
from motor.mistura import eh_imagem
from motor.util import EPISODIOS, ErroFluxo, exigir, ler_json, log

NOME = re.compile(r"[A-Za-z0-9_-]{1,80}")
ID_FONTE = re.compile(r"[A-Za-z0-9_-]{1,128}")
RASCUNHO = "timeline_rascunho.json"
ANTERIOR = "timeline_anterior.json"
TOLERANCIA = 0.0011
CAMPOS = {"inicio", "fim", "fonte", "entrada", "movimento", "revisar", "diagrama", "substituir_motion"}
ESCRITA = threading.RLock()


def _local(ep, rel):
    caminho = (ep.pasta / rel).resolve()
    if not caminho.is_relative_to(ep.pasta):
        raise ErroFluxo("Arquivo fora da pasta do episódio.")
    return caminho


def _episodio(nome):
    if isinstance(nome, Episodio):
        return Episodio(nome.pasta.resolve())
    if not isinstance(nome, str) or not NOME.fullmatch(nome):
        raise ErroFluxo("Episódio inválido.")
    pasta = EPISODIOS.resolve() / nome
    if pasta.is_symlink() or pasta.resolve() != pasta or not (pasta / "episodio.json").is_file():
        raise ErroFluxo("Episódio não encontrado.")
    return Episodio(pasta)


def _ler(ep, rel, padrao):
    try:
        return ler_json(_local(ep, rel), padrao)
    except (ValueError, OSError) as erro:
        raise ErroFluxo(f"Não foi possível ler {rel}.") from erro


def _ler_timeline(ep):
    arquivo = _local(ep, "timeline.json")
    try:
        bruto = arquivo.read_bytes()
        timeline = json.loads(bruto)
    except FileNotFoundError:
        raise ErroFluxo("Este episódio ainda não tem timeline. Execute a etapa de montagem.") from None
    except (ValueError, OSError) as erro:
        raise ErroFluxo("Não foi possível ler a timeline do episódio.") from erro
    if not isinstance(timeline, dict) or not isinstance(timeline.get("video"), list) or not timeline["video"]:
        raise ErroFluxo("A timeline não contém uma faixa de vídeo válida.")
    return timeline, bruto, _hash(bruto)


def _hash(bruto):
    return hashlib.sha256(bruto).hexdigest()


def _json(dados):
    return json.dumps(dados, ensure_ascii=False, allow_nan=False, indent=2).encode("utf-8") + b"\n"


def _gravar(caminho, bruto):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=caminho.parent, prefix=f".{caminho.name}.", delete=False) as arquivo:
        temporario = Path(arquivo.name)
        try:
            arquivo.write(bruto)
            arquivo.flush()
            os.fsync(arquivo.fileno())
            arquivo.close()
            os.replace(temporario, caminho)
        finally:
            temporario.unlink(missing_ok=True)


def _segundos(valor, contexto):
    if type(valor) not in (int, float) or not 0 <= valor <= 86400:
        raise ErroFluxo(f"{contexto}: tempo inválido.")
    return valor


def _fonte(ep, fontes, fid):
    if not isinstance(fid, str) or not ID_FONTE.fullmatch(fid) or fid not in fontes:
        raise ErroFluxo(f"Fonte não registrada: {fid}.")
    meta = fontes[fid]
    referencia = meta.get("caminho")
    if not isinstance(referencia, str) or not referencia:
        raise ErroFluxo(f"Fonte {fid}: caminho ausente.")
    caminho = Path(referencia)
    if not caminho.is_absolute():
        caminho = _local(ep, caminho)
    caminho = caminho.resolve()
    if caminho.suffix.lower() not in EXT_VIDEO or not caminho.is_file():
        raise ErroFluxo(f"Fonte {fid}: arquivo de vídeo indisponível.")
    return caminho


def arquivo_fonte(nome, fonte):
    """Media allowlisted pelo registro local, inclusive acervo externo do episódio."""
    ep = _episodio(nome)
    return _fonte(ep, _ler(ep, "trabalho/fontes.json", {}), fonte)


def _duracao_fonte(ep, fontes, fid, cache):
    if fid not in cache:
        _fonte(ep, fontes, fid)
        duracao = _segundos(fontes[fid].get("duracao"), f"Fonte {fid}")
        if duracao <= 0:
            raise ErroFluxo(f"Fonte {fid}: duração indisponível.")
        cache[fid] = duracao
    return cache[fid]


def _cadencia(timeline):
    fps = _segundos(timeline.get("fps", 30), "Quadros por segundo")
    if fps < 1:
        raise ErroFluxo("A timeline tem uma cadência inválida.")
    return fps


def _alterar(timeline, alteracoes):
    if not isinstance(alteracoes, dict):
        raise ErroFluxo("Envie alteracoes como um objeto indexado pelo ID de cada take.")
    original = {item["id"]: item for item in timeline["video"]}
    resultado = deepcopy(timeline)
    for fid, mudancas in alteracoes.items():
        if fid not in original or not isinstance(mudancas, dict) or mudancas.keys() - CAMPOS:
            raise ErroFluxo(f"Alteração inválida no take {fid}.")
    fps = _cadencia(timeline)
    for item in resultado["video"]:
        alterado = alteracoes.get(item["id"], {})
        anterior = original[item["id"]]
        if "substituir_motion" in alterado:
            if (alterado["substituir_motion"] is not True or not anterior.get("direcao_visual")
                    or anterior["tipo"] != "motion" or "diagrama" in alterado
                    or not {"fonte", "entrada"} <= alterado.keys()):
                raise ErroFluxo("Escolha um clipe para substituir o visual automático desta cena.")
            for campo in ("template", "midias", "props", "habilidade", "direcao_visual", "origem"):
                item.pop(campo, None)
            item["tipo"] = "clipe"
        if any(c in alterado for c in ("fonte", "entrada", "movimento")) and item["tipo"] != "clipe":
            raise ErroFluxo(f"Take {item['id']}: uma peça de motion só permite ajustar o corte.")
        if "fonte" in alterado and (not isinstance(alterado["fonte"], str) or not ID_FONTE.fullmatch(alterado["fonte"])):
            raise ErroFluxo(f"Take {item['id']}: fonte inválida.")
        if "movimento" in alterado and alterado["movimento"] not in MOVIMENTOS:
            raise ErroFluxo(f"Take {item['id']}: movimento inválido.")
        if "revisar" in alterado and type(alterado["revisar"]) is not bool:
            raise ErroFluxo(f"Take {item['id']}: estado de revisão inválido.")
        for campo in ("inicio", "fim", "entrada"):
            if campo in alterado:
                _segundos(alterado[campo], f"Take {item['id']} · {campo}")
        item.update({k: v for k, v in alterado.items() if k not in ("diagrama", "substituir_motion")})
        if "diagrama" in alterado:
            from motor.habilidades import validar_habilidade

            if not (anterior.get("template") in ("CartaoTitulo", "CartaoData", "DiagramaEmpuxo")
                    or anterior.get("habilidade") == "empuxo"):
                raise ErroFluxo("O diagrama pode substituir um cartão de título ou data.")
            props = validar_habilidade("empuxo", alterado["diagrama"], item["fim"] - item["inicio"])
            item.update(habilidade="empuxo", template="DiagramaEmpuxo", props=props, midias={},
                        revisar=False, motivo="Diagrama de empuxo escolhido na timeline")
            item.pop("revisao_ia", None)
        if item["tipo"] != "clipe":
            continue
        janela = ("fonte", "entrada", "inicio", "fim")
        if any(item.get(campo) != anterior.get(campo) for campo in janela):
            if timeline.get("sincronizado"):
                if item["fonte"] != anterior["fonte"] or abs(item["entrada"] - item["inicio"]) > TOLERANCIA:
                    raise ErroFluxo(f"Take {item['id']}: a fonte e a entrada devem acompanhar a fala neste corte sincronizado.")
            velocidade = item.get("velocidade") or 1
            item["saida"] = round(item["entrada"] + (item["fim"] - item["inicio"]) * velocidade, 3)
            if (item.get("enquadramento") or {}).get("origem") == "auto":
                item.pop("enquadramento")
            item["selecao"] = "manual"
            item["motivo"] = "editado na timeline"
            if item["fonte"] != anterior.get("fonte") or item["entrada"] != anterior.get("entrada"):
                item.pop("revisao_ia", None)
                candidato = next((c for c in anterior.get("candidatos", [])
                                  if c.get("fonte") == item["fonte"] and
                                  abs((c.get("entrada") or 0) - item["entrada"]) <= TOLERANCIA), {})
                item["confianca"] = candidato.get("score")
        if abs(item["fim"] - item["inicio"]) < 1 / fps - TOLERANCIA:
            raise ErroFluxo(f"Take {item['id']}: o corte precisa ter ao menos um quadro.")
    resultado["para_revisar"] = [item["id"] for item in resultado["video"] if item.get("revisar")]
    mistura = resultado.get("mistura")
    if isinstance(mistura, dict):
        clipes = [item for item in resultado["video"] if item["tipo"] == "clipe"]
        imagens = sum(item["fim"] - item["inicio"] for item in clipes if eh_imagem(item.get("fonte", "")))
        total = sum(item["fim"] - item["inicio"] for item in clipes)
        mistura.update(imagens_s=round(imagens, 2), clipes_s=round(total, 2),
                       imagens_pct=round(imagens / total * 100, 1) if total > 0 else 0.0)
    return resultado


def validar_timeline(timeline, fontes, ep, base=None):
    """Valida continuidade, duração e janelas das fontes do episódio."""
    total = _segundos(timeline.get("duracao"), "Duração da timeline")
    fps = _cadencia(timeline)
    cursor = 0
    anteriores = {item["id"]: item for item in (base or {}).get("video", [])}
    duracoes = {}
    alterados = []
    vistos = set()
    for item in timeline["video"]:
        ident = item.get("id")
        inicio = _segundos(item.get("inicio"), f"Take {ident} · início")
        fim = _segundos(item.get("fim"), f"Take {ident} · fim")
        if not isinstance(ident, str) or ident in vistos or fim - inicio < 1 / fps - TOLERANCIA or round(fim * fps) <= round(inicio * fps):
            raise ErroFluxo(f"Take {ident}: identificação ou duração inválida.")
        vistos.add(ident)
        if abs(inicio - cursor) > TOLERANCIA:
            problema = "um buraco" if inicio > cursor else "uma sobreposição"
            raise ErroFluxo(f"Take {ident}: há {problema} no corte em {cursor:.3f} s.")
        if fim > total + TOLERANCIA:
            raise ErroFluxo(f"Take {ident}: o corte ultrapassa a duração da timeline.")
        if item["tipo"] == "clipe":
            janela = [item]
        elif item["tipo"] == "motion":
            janela = item.get("midias", {}).values()
        else:
            raise ErroFluxo(f"Take {ident}: tipo desconhecido.")
        anterior = anteriores.get(ident)
        for fonte in janela:
            fid = fonte.get("fonte")
            if not isinstance(fid, str):
                raise ErroFluxo(f"Take {ident}: fonte inválida.")
            limite = _duracao_fonte(ep, fontes, fid, duracoes)
            entrada = _segundos(fonte.get("entrada"), f"Take {ident} · entrada")
            velocidade = _segundos(fonte.get("velocidade") or 1, f"Take {ident} · velocidade")
            saida = entrada + (fim - inicio) * velocidade
            if entrada >= limite or saida > limite + TOLERANCIA:
                legado = anterior and all(item.get(k) == anterior.get(k) for k in
                                           ("inicio", "fim", "fonte", "entrada", "midias", "velocidade"))
                if not (legado and entrada < limite):
                    raise ErroFluxo(f"Take {ident}: a janela termina em {saida:.3f} s, além da fonte {fid} ({limite:.3f} s).")
        if item != anterior:
            alterados.append(ident)
        cursor = fim
    if abs(cursor - total) > TOLERANCIA:
        raise ErroFluxo(f"O vídeo deve terminar em {total:.3f} s para preservar a narração.")
    return alterados


def _rascunho(ep, base):
    dados = _ler(ep, f"trabalho/{RASCUNHO}", {})
    if not dados:
        return None
    return {**dados, "conflito": dados.get("base") != base}


def _esta_travada(item, revisoes):
    return revisoes.get(item["id"], item.get("aprovada") is True)


def aprovacoes_em_rascunho(ep):
    if not ep.timeline.is_file():
        return set()
    base = _hash(ep.timeline.read_bytes())
    rascunho = _rascunho(ep, base)
    if not rascunho or rascunho["conflito"]:
        return set()
    return {ident for ident, aprovada in rascunho.get("revisoes", {}).items() if aprovada}


def _registrar_revisoes(timeline, revisoes):
    for item in timeline["video"]:
        if item["id"] in revisoes:
            if revisoes[item["id"]]:
                item["aprovada"] = True
            else:
                item.pop("aprovada", None)
    timeline["para_revisar"] = [item["id"] for item in timeline["video"] if item.get("revisar") and not item.get("aprovada")]


def _vizinhas(timeline):
    cenas = sorted(timeline["video"], key=lambda item: item["inicio"])
    return zip([None, *cenas], cenas, [*cenas[1:], None])


def _proteger_cenas(timeline, anterior, alteracoes, revisoes):
    salvas = (anterior or {}).get("alteracoes", {})
    for antes, item, depois in _vizinhas(timeline):
        if not _esta_travada(item, revisoes):
            continue
        ident = item["id"]
        if alteracoes.get(ident, {}) != salvas.get(ident, {}):
            raise ErroFluxo(f"Cena {ident} travada. Destrave a cena antes de editá-la.")
        for vizinha, campo in ((antes, "fim"), (depois, "inicio")):
            if vizinha is None:
                continue
            vid = vizinha["id"]
            original = salvas.get(vid, {}).get(campo, vizinha[campo])
            proposto = alteracoes.get(vid, {}).get(campo, vizinha[campo])
            if original != proposto:
                raise ErroFluxo(f"O corte faz divisa com a cena {ident} travada. Destrave-a para mover o corte.")


def _mudancas(ep, dados, timeline, base):
    if not isinstance(dados, dict) or dados.get("base") != base:
        raise ErroFluxo("A timeline mudou. Reabra o editor para carregar a versão atual.")
    anterior = _rascunho(ep, base)
    versao = anterior.get("versao") if anterior else None
    revisoes = (anterior or {}).get("revisoes", {})
    protegido = revisoes or any(item.get("aprovada") is True for item in timeline["video"])
    if ("versao_rascunho" in dados or protegido) and ("versao_rascunho" not in dados or dados["versao_rascunho"] != versao):
        raise ErroFluxo("O rascunho mudou em outra aba. Reabra o editor antes de salvar.")
    if anterior and anterior["conflito"]:
        if dados.get("alteracoes") != {} or "revisao_cena" in dados:
            raise ErroFluxo("O rascunho tem outra versão da timeline. Confira o conflito antes de continuar.")
        anterior, revisoes = None, {}
    alteracoes = dados.get("alteracoes") if "alteracoes" in dados else (anterior or {}).get("alteracoes", {})
    novo = _alterar(timeline, alteracoes)
    if protegido:
        _proteger_cenas(timeline, anterior, alteracoes, revisoes)
    return alteracoes, novo, revisoes


def _dados_rascunho(base, alteracoes, revisoes):
    if not alteracoes and not revisoes:
        return None
    dados = {"base": base, "alteracoes": alteracoes}
    if revisoes:
        dados["revisoes"] = revisoes
    return {**dados, "versao": _hash(_json(dados))}


def _salvar(ep, base, alteracoes, revisoes):
    caminho = _local(ep, f"trabalho/{RASCUNHO}")
    rascunho = _dados_rascunho(base, alteracoes, revisoes)
    if rascunho:
        _gravar(caminho, _json(rascunho))
    else:
        caminho.unlink(missing_ok=True)
    return rascunho


def _revisar_cena(dados, timeline, novo, revisoes):
    revisao = dados["revisao_cena"]
    if ("alteracoes" in dados or "versao_rascunho" not in dados or not isinstance(revisao, dict)
            or revisao.keys() != {"id", "acao"} or revisao["acao"] not in ("aprovar", "destravar")):
        raise ErroFluxo("Envie a aprovação ou o destravamento da cena em uma operação separada da edição.")
    ident = revisao["id"]
    item = next((cena for cena in timeline["video"] if cena["id"] == ident), None)
    if item is None:
        raise ErroFluxo("Cena de revisão não encontrada.")
    aprovar = revisao["acao"] == "aprovar"
    if aprovar:
        antes, _, depois = next(grupo for grupo in _vizinhas(timeline) if grupo[1]["id"] == ident)
        cenas = {cena["id"]: cena for cena in novo["video"]}
        cena = cenas[ident]
        inicio = cenas[antes["id"]]["fim"] if antes else 0
        fim = cenas[depois["id"]]["inicio"] if depois else novo["duracao"]
        fps = _cadencia(novo)
        if (round(cena["fim"] * fps) <= round(cena["inicio"] * fps)
                or abs(cena["inicio"] - inicio) > TOLERANCIA or abs(cena["fim"] - fim) > TOLERANCIA):
            raise ErroFluxo("Ajuste os cortes nas bordas da cena antes de aprová-la.")
    if aprovar == (item.get("aprovada") is True):
        revisoes.pop(ident, None)
    else:
        revisoes[ident] = aprovar


def salvar_rascunho(nome, dados):
    ep = _episodio(nome)
    with ESCRITA:
        timeline, _, base = _ler_timeline(ep)
        alteracoes, novo, revisoes = _mudancas(ep, dados, timeline, base)
        if "revisao_cena" in dados:
            _revisar_cena(dados, timeline, novo, revisoes)
        return {"base": base, "rascunho": _salvar(ep, base, alteracoes, revisoes)}


def aplicar(nome, dados, enfileirar):
    """Aplica o rascunho e pede à fila para retomar diretamente do render."""
    ep = _episodio(nome)
    with ESCRITA:
        timeline, bruto, base = _ler_timeline(ep)
        timeline["video"].sort(key=lambda item: item["inicio"])
        alteracoes, novo, revisoes = _mudancas(ep, dados, timeline, base)
        fontes = _ler(ep, "trabalho/fontes.json", {})
        alterados = validar_timeline(novo, fontes, ep, timeline)
        alterados = list(dict.fromkeys([*alterados, *revisoes]))
        if not alterados:
            raise ErroFluxo("O rascunho não tem alterações para aplicar.")
        if not callable(enfileirar):
            raise ErroFluxo("A fila de render está indisponível.")
        _registrar_revisoes(novo, revisoes)
        atual = _local(ep, "timeline.json")
        backup = _local(ep, f"trabalho/{ANTERIOR}")
        bruto_novo = _json(novo)
        _salvar(ep, base, alteracoes, revisoes)
        if atual.read_bytes() != bruto:
            raise ErroFluxo("A timeline mudou durante a aplicação. Reabra o editor.")
        backup_previo = backup.read_bytes() if backup.exists() else None
        _gravar(backup, bruto)
        try:
            _gravar(atual, bruto_novo)
            trabalho = enfileirar(["produzir", ep.nome, "--de", "render"]) if alteracoes else None
        except Exception:
            if atual.read_bytes() == bruto_novo:
                _gravar(atual, bruto)
            if backup_previo is None:
                backup.unlink(missing_ok=True)
            else:
                _gravar(backup, backup_previo)
            raise
        try:
            _local(ep, f"trabalho/{RASCUNHO}").unlink(missing_ok=True)
        except OSError:
            # O rascunho remanescente tem base anterior e será exibido como conflito.
            pass
        return {"base": _hash(bruto_novo), "alterados": alterados, "video": novo["video"], "trabalho": trabalho}



def _segundos_previa(segundos):
    if type(segundos) is not int or segundos not in (30, 60):
        raise ErroFluxo("Escolha uma prévia de 30 ou 60 segundos.")
    return segundos


def _intervalo_previa(timeline, dados):
    inicio = dados.get("inicio")
    fim = dados.get("fim")
    if inicio is None and fim is None:
        ate = _segundos_previa(dados.get("segundos", 30))
        return 0, ate, min(ate, timeline["duracao"])
    if inicio is None or fim is None:
        raise ErroFluxo("Informe o início e o fim da prévia.")
    inicio = _segundos(inicio, "Início da prévia")
    fim = _segundos(fim, "Fim da prévia")
    fps = _cadencia(timeline)
    if inicio < 0 or fim > timeline["duracao"] + TOLERANCIA or fim - inicio > 120:
        raise ErroFluxo("Escolha um intervalo de até 120 segundos dentro do episódio.")
    primeiro, ultimo = round(inicio * fps), round(min(fim, timeline["duracao"]) * fps)
    if ultimo <= primeiro:
        raise ErroFluxo("O fim da prévia deve estar pelo menos um quadro depois do início.")
    return primeiro / fps, ultimo / fps, (ultimo - primeiro) / fps


def _arquivos_previa(ep, identificador):
    if not re.fullmatch(r"[a-f0-9]{24}", identificador):
        raise ErroFluxo("Identificador de prévia inválido.")
    return (_local(ep, f"trabalho/previas/{identificador}.json"),
            _local(ep, f"trabalho/previas/{identificador}.mp4"))


def enfileirar_previa(nome, dados, enfileirar):
    """Congela somente a timeline enviada pelo editor. A fila renderiza uma cópia."""
    ep = _episodio(nome)
    with ESCRITA:
        atual, _, base = _ler_timeline(ep)
        alteracoes, timeline, revisoes = _mudancas(ep, dados, atual, base)
        inicio, fim, duracao = _intervalo_previa(timeline, dados)
        comparar = dados.get("comparar") is True
        if comparar and not alteracoes:
            raise ErroFluxo("Faça uma alteração na timeline para comparar com a versão salva.")
        if alteracoes:
            fontes = _ler(ep, "trabalho/fontes.json", {})
            validar_timeline(timeline, fontes, ep, atual)
        _registrar_revisoes(timeline, revisoes)
        rascunho = _dados_rascunho(base, alteracoes, revisoes)
        identificador = secrets.token_hex(12)
        entrada, saida = _arquivos_previa(ep, identificador)
        anterior = saida.with_name(f"{saida.stem}-A.mp4") if comparar else None
        previa = {"url": _url(ep, saida), "url_original": _url(ep, anterior) if anterior else None,
                  "inicio_s": inicio, "fim_s": inicio + duracao, "duracao_s": duracao,
                  "base": base, "versao_rascunho": rascunho["versao"] if rascunho else None}
        intervalo = {"segundos": fim} if dados.get("inicio") is None else {"inicio": inicio, "fim": fim}
        _gravar(entrada, _json({"timeline": timeline, "original": atual if comparar else None,
                               "intervalo": intervalo, "previa": previa}))
        try:
            trabalho = enfileirar(["previa", ep.nome, "--snapshot", identificador])
        except Exception:
            entrada.unlink(missing_ok=True)
            raise
        return {**previa, "trabalho": trabalho}


def renderizar_previa(ep, segundos=30, snapshot=None, *, inicio=None, fim=None, formato=None):
    """Renderiza no diretório de trabalho, reaproveitando o cache de takes do episódio."""
    from motor.render import render

    ep = _episodio(ep)
    if snapshot:
        entrada, saida = _arquivos_previa(ep, snapshot)
        dados = ler_json(entrada)
        timeline = dados["timeline"]
        intervalo = dados.get("intervalo")
        if intervalo is None:
            # Aceita snapshots pendentes das versões anteriores do editor.
            if dados.get("inicio") == 0 and dados.get("fim") in (30, 60):
                intervalo = {"segundos": dados["fim"]}
            else:
                intervalo = dados
    else:
        dados = {}
        timeline, _, _ = _ler_timeline(ep)
        intervalo = {"inicio": inicio, "fim": fim, "segundos": segundos}
    inicio, fim, _ = _intervalo_previa(timeline, intervalo)
    if not snapshot:
        nome = f"trecho-{inicio:.3f}-{fim:.3f}" if intervalo["inicio"] is not None else f"abertura-{segundos}"
        sufixo = f"-{formato}" if formato else ""
        saida = _local(ep, f"trabalho/previas/{nome}{sufixo}.mp4")
    saida.parent.mkdir(parents=True, exist_ok=True)

    def exportar(tl, destino):
        with TemporaryDirectory(prefix="render-", dir=saida.parent) as tmp:
            return render(ep, formato=formato, ate=fim, inicio=inicio, timeline=tl,
                          destino_previa=destino, intermediarios=Path(tmp))

    if dados.get("original"):
        log("Exportando A · timeline salva")
        exportar(dados["original"], saida.with_name(f"{saida.stem}-A.mp4"))
        log("Exportando B · rascunho")
    resultado = exportar(timeline, saida)
    if snapshot:
        if dados.get("previa"):
            _gravar(_local(ep, "trabalho/previas/ultima.json"), _json(dados["previa"]))
        entrada.unlink(missing_ok=True)
    return resultado


def _url(ep, caminho):
    return f"/arquivo/{quote(ep.nome)}/" + quote(caminho.relative_to(ep.pasta).as_posix(), safe="/")


def _miniaturas(ep):
    por_fonte = {}
    for plano in _ler(ep, "trabalho/planos.json", []):
        fonte = plano.get("fonte")
        indice = plano.get("plano")
        if isinstance(fonte, str) and ID_FONTE.fullmatch(fonte) and type(indice) is int and indice >= 0:
            centro = (plano["inicio"] + plano["fim"]) / 2
            caminho = ep.trabalho / "analise" / "quadros" / fonte / f"{indice:04d}.jpg"
            por_fonte.setdefault(fonte, []).append((centro, caminho))
    for fonte, quadros in por_fonte.items():
        quadros.sort()
        por_fonte[fonte] = ([tempo for tempo, _ in quadros], [caminho for _, caminho in quadros])
    return por_fonte


def _quadro(miniaturas, fonte, tempo, url_se_existir):
    if fonte not in miniaturas:
        return None
    meios, arquivos = miniaturas[fonte]
    i = bisect.bisect_left(meios, tempo)
    opcoes = sorted(range(max(0, i - 1), min(len(meios), i + 1)), key=lambda n: abs(meios[n] - tempo))
    for indice in opcoes:
        url = url_se_existir(arquivos[indice])
        if url:
            return url
    return None


def _medir_audio(ep, arquivo):
    estat = arquivo.stat()
    chave = {"bytes": estat.st_size, "mtime_ns": estat.st_mtime_ns, "algoritmo": 1}
    cache = "trabalho/timeline_onda.json"
    dados = _ler(ep, cache, {})
    if dados.get("chave") == chave:
        return dados["onda"]
    try:
        with wave.open(str(arquivo), "rb") as wav:
            import numpy as np

            taxa, frames = wav.getframerate(), wav.getnframes()
            passo = max(1, math.ceil(frames / 960))
            tipo = {1: "u1", 2: "<i2", 4: "<i4"}.get(wav.getsampwidth())
            if tipo is None:
                raise wave.Error("PCM fora do modo direto")
            pontos = []
            for _ in range(0, frames, passo):
                amostras = np.frombuffer(wav.readframes(passo), dtype=tipo).astype("float32")
                if tipo == "u1":
                    amostras -= 128
                pontos.append(round(float(np.max(np.abs(amostras))) / (2 ** (wav.getsampwidth() * 8 - 1)), 4))
    except (wave.Error, EOFError, ValueError):
        import numpy as np

        taxa = 4000
        processo = subprocess.run([exigir("ffmpeg"), "-v", "error", "-i", str(arquivo), "-vn", "-ac", "1",
                                   "-ar", str(taxa), "-f", "s16le", "pipe:1"],
                                  capture_output=True, timeout=25, check=True)
        amostras = np.frombuffer(processo.stdout, dtype="<i2")
        frames = len(amostras)
        passo = max(1, math.ceil(frames / 960))
        pontos = [round(float(np.max(np.abs(amostras[i:i + passo].astype("float32")))) / 32768, 4)
                  for i in range(0, frames, passo)]
    onda = {"pontos": pontos, "passo_s": passo / taxa, "duracao": frames / taxa}
    _gravar(_local(ep, cache), _json({"chave": chave, "onda": onda}))
    return onda


def _audio(ep, timeline):
    transcricao = _ler(ep, "trabalho/transcricao.json", {})
    metadados = _ler(ep, "trabalho/narracao.json", {})
    narracao = timeline.get("narracao") or {}
    atraso = narracao.get("inicio") or 0
    palavras = [{**p, "inicio": round(p["inicio"] + atraso, 3), "fim": round(p["fim"] + atraso, 3)}
                for p in transcricao.get("palavras", [])]
    legendas = [{**s, "inicio": round(s["inicio"] + atraso, 3), "fim": round(s["fim"] + atraso, 3)}
                for s in transcricao.get("segmentos", [])]
    pars = [{**p, "inicio": round(p["inicio"] + atraso, 3), "fim": round(p["fim"] + atraso, 3)}
            for p in metadados.get("paragrafos", [])]
    from motor.montagem import ler_roteiro

    roteiro = ler_roteiro(_local(ep, "roteiro.txt"))
    for p in pars:
        i = p.get("i", 0)
        if 0 < i <= len(roteiro):
            p["texto"] = roteiro[i - 1]["texto"]
    if not pars:
        grupos = {}
        for item in timeline["video"]:
            grupos.setdefault(item.get("paragrafo"), []).append(item)
        for i, texto in enumerate(roteiro, 1):
            itens = grupos.get(i)
            if itens:
                pars.append({"i": i, "inicio": itens[0]["inicio"], "fim": itens[-1]["fim"], "texto": texto["texto"]})
    if not legendas and palavras:
        for indice in range(0, len(palavras), 9):
            grupo = palavras[indice:indice + 9]
            legendas.append({"inicio": grupo[0]["inicio"], "fim": grupo[-1]["fim"],
                             "texto": " ".join(p["p"] for p in grupo)})
    onda, audio_url = None, None
    if narracao.get("arquivo"):
        arquivo = _local(ep, narracao["arquivo"])
        if arquivo.is_file():
            audio_url = _url(ep, arquivo)
            try:
                onda = _medir_audio(ep, arquivo)
            except (ErroFluxo, OSError, subprocess.SubprocessError):
                pass
    return {"palavras": palavras, "legendas": legendas, "paragrafos": pars, "audio_url": audio_url,
            "onda": onda, "atraso_audio": atraso}


def _finais(ep):
    if not ep.saida.is_dir():
        return []
    return [{"nome": arq.name, "url": _url(ep, arq) + f"?v={arq.stat().st_mtime_ns}"} for arq in
            sorted(_local(ep, "saida").glob("*.mp4"), key=lambda arq: arq.stat().st_mtime_ns, reverse=True)
            if not arq.name.startswith("short_") and arq.is_file() and not arq.is_symlink()]


def get(nome):
    """Carrega uma versão da timeline, mídia, transcrição e rascunho."""
    ep = _episodio(nome)
    with ESCRITA:
        timeline, _, base = _ler_timeline(ep)
        rascunho = _rascunho(ep, base)
    registradas = _ler(ep, "trabalho/fontes.json", {})
    midia = _ler(ep, "trabalho/midia.json", {}).get("itens", {})
    miniaturas = _miniaturas(ep)
    @cache
    def url_se_existir(arquivo):
        if arquivo.is_file():
            try:
                return _url(ep, _local(ep, arquivo))
            except ErroFluxo:
                return None
        return None

    def quadro(fonte, tempo):
        return _quadro(miniaturas, fonte, tempo, url_se_existir)

    fontes = {}
    for fid, meta in registradas.items():
        try:
            arquivo = _fonte(ep, registradas, fid)
        except ErroFluxo:
            continue
        info = midia.get(fid) or {}
        provedor = info.get("provedor")
        origem_declarada = info.get("origem") or meta.get("origem")
        origem = info.get("origem") or provedor or meta.get("origem")
        imagem = "ia" if info.get("gerada_por_ia") or fid.startswith("ia_") else "usuario" if fid.startswith("us_") else None
        licenca = info.get("licenca") or meta.get("licenca")
        if provedor == "acervo" and info.get("origem") and licenca == "acervo próprio":
            # O banco usa este valor de fallback mesmo quando o acervo declara outra origem.
            licenca = meta.get("licenca")
        fontes[fid] = {"id": fid, "nome": meta.get("titulo_original") or arquivo.name,
                       "origem": origem, "origem_declarada": origem_declarada, "licenca": licenca, "imagem": imagem,
                       "uso_comercial": info.get("uso_comercial", meta.get("uso_comercial")),
                       "duracao": meta.get("duracao"), "busca": info.get("busca"),
                       "url": f"/api/edicao/{quote(ep.nome)}/fonte/{quote(fid)}",
                       "miniatura": quadro(fid, 0)}
    quadros = {}
    for item in timeline["video"]:
        ini, fim = item.get("inicio", 0), item.get("fim", 0)
        centro = (fim - ini) / 2 * (item.get("velocidade") or 1)
        take = quadro(item.get("fonte"), (item.get("entrada") or 0) + centro)
        sugestoes = [quadro(c.get("fonte"), (c.get("entrada") or 0) + centro)
                     for c in item.get("candidatos", [])]
        quadros[item["id"]] = {"take": take, "sugestoes": sugestoes}
    config = _ler(ep, "episodio.json", {})
    try:
        perfil = ep.perfil(timeline.get("perfil"))
    except (ErroFluxo, KeyError):
        perfil = {}
    politica_revisao = {"clip_limiar": perfil.get("selecao", {}).get("clip_limiar"),
                        "uso_comercial": perfil.get("estudio", {}).get("monetizado", True) if perfil else None}
    timeline["video"].sort(key=lambda item: item["inicio"])
    return {"episodio": ep.nome, "titulo": config.get("titulo") or ep.nome, "base": base, "timeline": timeline,
            "rascunho": rascunho, "fontes": fontes, "miniaturas": quadros, "politica_revisao": politica_revisao,
            "renders": _finais(ep), "previa": _ler(ep, "trabalho/previas/ultima.json", None)
            if _local(ep, "trabalho/previas/ultima.json").is_file() else None, **_audio(ep, timeline)}
