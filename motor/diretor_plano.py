"""Validação do plano proposto antes de converter para o formato do render."""
from math import isfinite

from . import mistura


def numero(valor, nome):
    if type(valor) not in (int, float) or not isfinite(valor):
        raise ValueError(f"{nome} precisa ser um número finito")
    return valor


def texto(valor, limite, nome):
    if not isinstance(valor, str) or not valor.strip() or len(valor) > limite:
        raise ValueError(f"{nome} deve conter de 1 a {limite} caracteres")
    return valor.strip()


def validar(plano, base, fontes, palavras, perfil, anteriores=()):
    segmentos = plano["segmentos"]
    if not isinstance(segmentos, list) or not segmentos:
        raise ValueError("segmentos ausentes")
    limites = [w[k] for w in palavras for k in ("inicio", "fim") if k in w]
    cursor, fim_bloco = base[0]["inicio"], base[-1]["fim"]
    vistos = {i["fonte"]: i["fim"] for i in anteriores if i.get("fonte")}
    ritmo = perfil.get("ritmo", {})
    itens = []
    for seg in segmentos:
        ini, fim = (numero(seg[k], k) for k in ("inicio", "fim"))
        dur = fim - ini
        if abs(ini - cursor) > 0.00001 or dur <= 0 or fim > fim_bloco + 0.00001:
            raise ValueError("buraco, sobreposição ou intervalo inválido")
        if fim < fim_bloco and limites and min(abs(t - fim) for t in limites) > .150001:
            raise ValueError("corte distante do limite de palavra")
        ref = next(i for i in base if i["fim"] > ini)
        tipo = seg["tipo"]
        item = {"inicio": ini, "fim": fim, "paragrafo": ref["paragrafo"], "revisar": False,
                "motivo": texto(seg.get("motivo"), 500, "motivo"),
                "transicao": seg.get("transicao", "corte")}
        if item["transicao"] not in ("corte", "fusao", "whip", "flash"):
            raise ValueError("transição desconhecida")
        if seg.get("texto_na_tela") is not None:
            tela = seg["texto_na_tela"]
            texto(tela["texto"], 100, "texto na tela")
            item["texto_na_tela"] = {k: tela[k] for k in ("texto", "posicao", "enfase") if k in tela}
        fid = seg.get("fonte") or seg.get("fundo")
        entrada = numero(seg.get("entrada", 0), "entrada")
        if fid or tipo != "motion":
            if fid not in fontes or entrada < 0 or entrada + dur > fontes[fid]["duracao"] + .001:
                raise ValueError("fonte inexistente ou trecho fora do clipe")
            if ini - vistos.get(fid, -100) < 30:
                raise ValueError("repetição de fonte em menos de 30 s")
            vistos[fid] = fim
        if tipo == "motion":
            from . import habilidades
            hab = seg["habilidade"]
            estilo = perfil.get("estilo_video", {})
            if "habilidades" in estilo and hab not in estilo["habilidades"]:
                raise ValueError("habilidade fora do estilo")
            props = seg.get("props", {})
            habilidades.validar_habilidade(hab, props, dur)
            item.update(tipo="motion", habilidade=hab, props=props,
                        midias={"fundo": {"fonte": fid, "entrada": entrada}} if fid else {})
            item = habilidades.preparar_item(item, fontes)
            if item["template"] == "Habilidade" and hab not in ("texto_cinetico", "legenda_nome", "numero_grande", "citacao_documento"):
                raise ValueError("Habilidade ainda não disponível para renderização")
        elif tipo in ("take", "imagem"):
            if not ritmo.get("take_min_s", 0) - .15 <= dur <= ritmo.get("take_max_s", float("inf")) + .15:
                raise ValueError("duração do take fora do ritmo do perfil")
            if (tipo == "imagem") != mistura.eh_imagem(fid):
                raise ValueError("tipo incompatível com a fonte")
            movimento = seg.get("movimento", "nenhum")
            if movimento not in ("nenhum", "zoom_in", "zoom_out", "punch", "deriva_esq", "deriva_dir"):
                raise ValueError("movimento desconhecido")
            item.update(tipo="clipe", fonte=fid, entrada=entrada, saida=round(entrada + dur, 3),
                        movimento=movimento)
        else:
            raise ValueError("tipo de segmento desconhecido")
        itens.append(item)
        cursor = fim
    if abs(cursor - fim_bloco) > .00001:
        raise ValueError("o plano não cobre o bloco até o fim")
    mist = mistura.config(perfil)
    resumo = mistura.resumo(itens, mist)
    if mist and resumo["clipes_s"] and abs(resumo["imagens_pct"] - 100 * mist["pct"]) > 10:
        raise ValueError("mistura fora da tolerância de dez pontos percentuais")
    for pedido in plano.get("pedidos_imagem_ia", []):
        if not base[0]["inicio"] <= numero(pedido["para"], "para") < fim_bloco:
            raise ValueError("pedido de imagem fora do bloco")
        texto(pedido["prompt"], 1900, "prompt")
        texto(pedido["motivo"], 500, "motivo do pedido")
    return itens
