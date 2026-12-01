"""Monta a timeline.json a partir de análise + roteiro + perfil.

Regras:
- A duração vem da narração (quando existe). Nada é esticado para bater meta.
- Diretivas no roteiro (linhas que começam com @) marcam motion e buscas.
- Takes sem confiança suficiente ficam com "revisar": true. O motor nunca
  afirma o que aparece na imagem: só registra o score da busca e o motivo.
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from .episodio import Episodio
from .trilhas import compor as compor_trilha
from .util import ErroFluxo, duracao, gravar_json, ler_json, log

DIRETIVAS_MOTION = {"comparar": "comparacao", "data": "data", "titulo": "titulo"}


# ------------------------------------------------------------------ roteiro
def _parse_diretiva(linha: str) -> dict:
    m = re.match(r"@(\w+)\s*:?\s*(.*)$", linha.strip())
    if not m:
        raise ErroFluxo(f"diretiva inválida: {linha}")
    nome, resto = m.group(1).lower(), m.group(2)
    partes = [p.strip() for p in resto.split(";")]
    principal = partes[0] if partes and "=" not in partes[0] else ""
    kv = {}
    for p in partes:
        if "=" in p:
            k, v = p.split("=", 1)
            kv[k.strip().lower()] = v.strip()
    return {"nome": nome, "args": [a.strip() for a in principal.split("|")] if principal else [], "kv": kv}


def ler_roteiro(p: Path) -> list[dict]:
    """Retorna parágrafos: {texto, diretivas[]}. Diretivas valem para o parágrafo seguinte."""
    if not p.exists():
        return []
    paragrafos, pendentes, buffer = [], [], []

    def fecha():
        if buffer:
            paragrafos.append({"texto": " ".join(buffer).strip(), "diretivas": list(pendentes)})
            buffer.clear()
            pendentes.clear()

    for linha in p.read_text(encoding="utf-8").splitlines():
        s = linha.strip()
        if s.startswith("@"):
            fecha()
            pendentes.append(_parse_diretiva(s))
        elif s.startswith("//"):
            continue
        elif not s:
            fecha()
        else:
            buffer.append(s)
    fecha()
    if pendentes and paragrafos:
        paragrafos[-1]["diretivas"].extend(pendentes)
    return paragrafos


def _norm(w: str) -> str:
    w = unicodedata.normalize("NFKD", w.lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", w)


def ancorar_paragrafos(paragrafos: list[dict], palavras: list[dict], dur: float) -> list[float]:
    """Tempo de início de cada parágrafo. Usa as palavras do whisper quando há."""
    contagens = [len(p["texto"].split()) for p in paragrafos]
    total = max(1, sum(contagens))
    inicios, acum = [], 0
    if not palavras:
        for c in contagens:
            inicios.append(round(dur * acum / total, 3))
            acum += c
        return inicios
    n = len(palavras)
    normas = [_norm(w["p"]) for w in palavras]
    for idx, (p, c) in enumerate(zip(paragrafos, contagens)):
        if idx == 0:
            inicios.append(0.0)
            acum += c
            continue
        est = min(n - 1, round(acum / total * n))
        alvo = [_norm(w) for w in p["texto"].split()[:3]]
        melhor, melhor_pont = est, -1
        for j in range(max(0, est - 25), min(n - 2, est + 25)):
            pont = sum(1 for k, a in enumerate(alvo) if j + k < n and normas[j + k] == a)
            if pont > melhor_pont or (pont == melhor_pont and abs(j - est) < abs(melhor - est)):
                melhor, melhor_pont = j, pont
        inicios.append(round(palavras[melhor]["inicio"], 3))
        acum += c
    # garante monotonia
    for i in range(1, len(inicios)):
        inicios[i] = max(inicios[i], inicios[i - 1])
    return inicios


# ------------------------------------------------------------------ seleção
class Seletor:
    def __init__(self, ep: Episodio, perfil: dict, usar_clip: bool):
        self.ep = ep
        self.perfil = perfil
        sel = perfil["selecao"]
        excluir = {k: v for k, v in ep.config.get("excluir", {}).items() if not k.startswith("_")}
        self.planos = []
        for p in ler_json(ep.trabalho / "planos.json"):
            fonte_dur = self._dur_fonte(p["fonte"])
            ini_ok = sel["ignorar_inicio_s"]
            fim_ok = fonte_dur - sel["ignorar_fim_s"]
            if p["lum"] < sel["luminancia_minima"] or p["inicio"] < ini_ok or p["fim"] > fim_ok:
                continue
            if any(a <= (p["inicio"] + p["fim"]) / 2 <= b for a, b in excluir.get(p["fonte"], [])):
                continue
            self.planos.append(p)
        if not self.planos:
            raise ErroFluxo("nenhum plano utilizável (verifique luminancia_minima / excluir)")
        self.usados: set = set()
        self.vezes: dict = {}
        self.cursor = 0
        self.usar_clip = usar_clip
        self.limiar = sel["clip_limiar"]
        # ordem sem busca: intercala fontes para variar o material
        por_fonte: dict[str, list] = {}
        for p in self.planos:
            por_fonte.setdefault(p["fonte"], []).append(p)
        self.ordem = []
        listas = list(por_fonte.values())
        for i in range(max(len(l) for l in listas)):
            for l in listas:
                if i < len(l):
                    self.ordem.append(l[i])

    def _dur_fonte(self, fid):
        if not hasattr(self, "_fontes"):
            self._fontes = ler_json(self.ep.trabalho / "fontes.json")
        return self._fontes[fid]["duracao"]

    def _janela(self, p: dict, L: float) -> float:
        """Entrada no plano. 1º uso: centrada; reusos alternam início/fim do plano (imagem diferente)."""
        ultimo_inicio = max(0, self._dur_fonte(p["fonte"]) - L)
        if p["dur"] < L:
            return round(min(p["inicio"], ultimo_inicio), 3)
        k = self.vezes.get((p["fonte"], p["plano"]), 0)
        if k == 0:
            inicio = p["inicio"] + (p["dur"] - L) / 2
        else:
            inicio = p["inicio"] if k % 2 else p["inicio"] + p["dur"] - L
        return round(min(inicio, ultimo_inicio), 3)

    def _marcar(self, p: dict) -> None:
        c = (p["fonte"], p["plano"])
        self.usados.add(c)
        self.vezes[c] = self.vezes.get(c, 0) + 1

    def escolher(self, L: float, busca: str | None, fontes: list[str] | None, fundo: bool = False,
                 priorizar_relevancia: bool = False) -> dict:
        """fundo=True: fundo de cartão (fica atrás do texto), então evita gastar ali as imagens do usuário."""
        pool = [p for p in self.planos if not fontes or p["fonte"] in fontes]
        if not pool:
            raise ErroFluxo(f"nenhum plano nas fontes {fontes}")
        pool = [p for p in pool if self._dur_fonte(p["fonte"]) >= L - .001] or pool
        chave = lambda p: (p["fonte"], p["plano"])
        ids_pool = {chave(p) for p in pool}
        if busca and self.usar_clip:
            from .analise import buscar
            rank = buscar(self.ep, busca, top=0, fontes_permitidas=fontes)
            rank = [r for r in rank if chave(r) in ids_pool]
            if priorizar_relevancia:
                relevantes = [r for r in rank if r["score"] >= self.limiar or r["fonte"].startswith("us_")]
                rank = relevantes or rank
            livres = [r for r in rank if chave(r) not in self.usados and r["dur"] >= min(L, self.perfil["ritmo"]["take_min_s"])]
            livres = livres or [r for r in rank if chave(r) not in self.usados]
            if not livres:  # material deste bloco esgotado: reusa o menos usado (e com outra janela)
                menor = min(self.vezes.get(chave(r), 0) for r in rank)
                livres = [r for r in rank if self.vezes.get(chave(r), 0) == menor]
            # imagens enviadas pelo usuário (us_*) para este parágrafo: entram num take antes do banco de vídeos,
            # mesmo com nota CLIP menor; no fundo de cartão, só se não houver outra opção
            seu = lambda r: r["fonte"].startswith("us_") and chave(r) not in self.usados
            if fundo:
                livres = [r for r in livres if not r["fonte"].startswith("us_")] or livres
            elif fontes:
                livres = sorted(livres, key=lambda r: not seu(r))
            r = livres[0]
            entrada = self._janela(r, L)
            reuso = self.vezes.get(chave(r), 0) > 0
            self._marcar(r)
            confiavel = r["score"] >= self.limiar
            return {
                "fonte": r["fonte"], "entrada": entrada, "selecao": "clip", "busca": busca,
                "confianca": r["score"], "revisar": not confiavel,
                "motivo": ("score CLIP acima do limiar — confira antes de publicar" if confiavel
                           else f"score CLIP {r['score']} abaixo do limiar {self.limiar}: candidato para revisão")
                          + (" | REUSO: material deste bloco acabou" if reuso else ""),
                "candidatos": [{"fonte": c["fonte"], "entrada": self._janela(c, L), "score": c["score"]}
                               for c in livres[1:4]],
            }
        # sem busca: percorre a ordem intercalada, preferindo planos que caibam no take
        ordem = [p for p in self.ordem if chave(p) in ids_pool]
        escolhido, reserva = None, None
        for k in range(len(ordem)):
            pos = (self.cursor + k) % len(ordem)
            p = ordem[pos]
            if chave(p) in self.usados:
                continue
            if p["dur"] >= L * 0.9:
                escolhido, self.cursor = p, (pos + 1) % len(ordem)
                break
            if reserva is None:
                reserva = (p, (pos + 1) % len(ordem))
        if escolhido is None and reserva:
            escolhido, self.cursor = reserva
        reuso = False
        if escolhido is None:  # material esgotado: o menos usado, com outra janela
            menor = min(self.vezes.get(chave(p), 0) for p in ordem)
            escolhido = next(p for p in ordem if self.vezes.get(chave(p), 0) == menor)
            reuso = True
        entrada = self._janela(escolhido, L)
        self._marcar(escolhido)
        return {
            "fonte": escolhido["fonte"], "entrada": entrada, "selecao": "sequencial",
            "confianca": None, "revisar": False,
            "motivo": "sem @busca no roteiro: plano escolhido por ordem/variedade, conteúdo não verificado"
                      + (" | REUSO: material deste bloco acabou" if reuso else ""),
        }


def expandir_fontes(pedidas: list[str], existentes: set[str]) -> list[str]:
    """'abc*' casa com todas as fontes que começam com 'abc' (sem diferenciar maiúsculas)."""
    out = []
    for f in pedidas:
        if f.endswith("*"):
            pref = f[:-1].lower().replace("-", "_")
            out += sorted(x for x in existentes if x.lower().startswith(pref))
        elif f in existentes:
            out.append(f)
    return list(dict.fromkeys(out))


# ------------------------------------------------------------------ timeline
def _fatias(a: float, b: float, ritmo: dict, cortes_palavra: list[float]) -> list[tuple[float, float]]:
    medio, tmin, tmax = ritmo["take_medio_s"], ritmo["take_min_s"], ritmo["take_max_s"]
    var = ritmo.get("variacao") or [1.0]
    out, t, i = [], a, 0
    while b - t > 1e-3:
        alvo = min(tmax, max(tmin, medio * var[i % len(var)]))
        fim = t + alvo
        if ritmo.get("alinhar_cortes_a_palavras") and cortes_palavra:
            perto = [c for c in cortes_palavra if abs(c - fim) <= 0.4 and c - t >= tmin and b - c >= tmin]
            if perto:
                fim = min(perto, key=lambda c: abs(c - fim))
        if b - fim < tmin:  # sobra curta demais: absorve
            fim = b
        out.append((round(t, 3), round(fim, 3)))
        t, i = fim, i + 1
    # junta um primeiro pedaço curto demais (intervalo inteiro < tmin)
    return out


def montar_sincronizado(ep: Episodio, perfil: dict, sinc: dict) -> dict:
    """Vídeo no mesmo tempo do áudio (narracao.wav = áudio do próprio corte); um item por plano."""
    if not ep.narracao.exists():
        raise ErroFluxo("episódio sincronizado sem narracao.wav: rode 'fv recortar' de novo")
    fid = sinc["fonte"]
    cenas_p = ep.trabalho / "analise" / f"{fid}.cenas.json"
    if not cenas_p.exists():
        raise ErroFluxo("rode 'fv analisar' antes (faltam os planos do corte)")
    cenas = ler_json(cenas_p)["cenas"]
    dur_voz = duracao(ep.narracao)
    dur = round(dur_voz + perfil["ritmo"]["respiro_final_s"], 3)
    trans_p = ep.trabalho / "transcricao.json"
    palavras = ler_json(trans_p)["palavras"] if trans_p.exists() else []
    itens = []
    for c in cenas:
        a, b = c["inicio"], min(c["fim"], dur)
        if b - a < 0.05:
            continue
        itens.append({"id": f"v{len(itens) + 1:03d}", "tipo": "clipe", "inicio": round(a, 3), "fim": round(b, 3),
                      "fonte": fid, "entrada": round(a, 3), "saida": round(b, 3), "selecao": "sincronizado",
                      "confianca": None, "revisar": False, "motivo": "mesmo tempo do áudio (corte sincronizado)"})
    if itens:
        itens[-1]["fim"] = dur
    aud = perfil["audio"]
    return {
        "versao": 1,
        "episodio": ep.nome,
        "perfil": perfil["nome"],
        "idioma": perfil["idioma"],
        "fps": perfil["fps"],
        "duracao": dur,
        "base_da_duracao": "narracao",
        "sincronizado": sinc,
        "narracao": {"arquivo": "narracao.wav", "inicio": 0.0, "volume_db": aud["narracao_db"]},
        **compor_trilha(ep, perfil, dur),
        "legendas": {"ativas": perfil["legendas"]["ativas"] and bool(palavras), "origem": "trabalho/transcricao.json",
                     "texto_do_roteiro": False},
        "efeitos": {"transicao": "corte", "transicao_s": 0.0},
        "video": itens,
        "para_revisar": [],
        "_ajuda": ("Corte sincronizado: não mude 'entrada' dos clipes (vídeo e fala sairiam de sincronia). "
                   "Para corrigir o enquadramento vertical, rode 'fv enquadrar' e edite item.enquadramento.trechos "
                   "(cx = centro horizontal 0–1; marque \"origem\": \"manual\")."),
    }


def montar(ep: Episodio, perfil: dict, usar_clip: bool = True) -> dict:
    sinc = ep.config.get("sincronizado")
    if sinc:
        return montar_sincronizado(ep, perfil, sinc)
    ritmo, motion_cfg = perfil["ritmo"], perfil["motion"]
    paragrafos = ler_roteiro(ep.roteiro)
    from .estilos_video import ESTILOS_COM_DIRECAO_VISUAL

    com_direcao = perfil.get("estilo_video", {}).get("id") in ESTILOS_COM_DIRECAO_VISUAL
    manuais = {}
    if com_direcao and ep.roteiro.exists():
        from .banco import fontes_manuais

        manuais = fontes_manuais(ep.roteiro.read_text(encoding="utf-8"))
    trans = None
    if (ep.trabalho / "transcricao.json").exists() and ep.narracao.exists():
        trans = ler_json(ep.trabalho / "transcricao.json")
    palavras = trans["palavras"] if trans else []

    if ep.narracao.exists():
        dur_voz = duracao(ep.narracao)
        base = "narracao"
    else:
        n_pal = sum(len(p["texto"].split()) for p in paragrafos) or 1
        dur_voz = n_pal / ritmo["palavras_por_segundo_sem_narracao"]
        base = "estimativa_roteiro"
        log(f"[timeline] sem narração: duração estimada {dur_voz:.1f}s pelo roteiro")
    dur = round(dur_voz + ritmo["respiro_final_s"], 3)

    if not paragrafos:
        paragrafos = [{"texto": " ".join(w["p"] for w in palavras) or "(sem roteiro)", "diretivas": []}]
    inicios = ancorar_paragrafos(paragrafos, palavras, dur_voz)
    from .narrador import tempos_validos
    exatos = tempos_validos(ep, [p["texto"] for p in paragrafos])
    if exatos:  # narração gerada pelo fv narrar: o tempo de cada parágrafo é exato
        inicios = [0.0] + exatos[1:]
    fins = inicios[1:] + [dur]
    cortes_palavra = [w["inicio"] for w in palavras]

    sel = Seletor(ep, perfil, usar_clip)
    from . import mistura
    mist = mistura.config(perfil)
    t_img = t_clip = 0.0
    todas_fontes = sorted({p["fonte"] for p in sel.planos})
    itens, nm, nv = [], 0, 0
    for idx, (par, a, b) in enumerate(zip(paragrafos, inicios, fins)):
        busca, fontes = None, None
        t = a
        for d in par["diretivas"]:
            if d["nome"] == "busca":
                busca = " | ".join(d["args"]) or d["kv"].get("texto")
            elif d["nome"] == "fontes":
                pedidas = [f.strip() for f in ",".join(d["args"]).split(",") if f.strip()]
                fontes = expandir_fontes(pedidas, {p["fonte"] for p in sel.planos})
                if not fontes:
                    raise ErroFluxo(f"@fontes do parágrafo {idx + 1} não corresponde a nenhuma fonte: {pedidas}")
        for d in par["diretivas"]:
            if d["nome"] not in DIRETIVAS_MOTION:
                continue
            tipo = DIRETIVAS_MOTION[d["nome"]]
            cfg = motion_cfg[tipo]
            dmot = float(d["kv"].get("duracao", cfg["duracao_padrao_s"]))
            fim_m = round(min(t + dmot, dur), 3)
            if fim_m - t < 0.5:
                log(f"[timeline] AVISO: sem espaço para @{d['nome']} no parágrafo {idx + 1}")
                continue
            nm += 1
            item = {"id": f"m{nm:03d}", "tipo": "motion", "template": cfg["template"], "inicio": round(t, 3),
                    "fim": fim_m, "paragrafo": idx + 1, "props": {}, "midias": {}, "revisar": False}
            L = fim_m - t
            if tipo == "comparacao":
                rot = d["args"][:2] if len(d["args"]) >= 2 else list(cfg["rotulos_padrao"])
                item["props"]["rotulos"] = rot
                if d["kv"].get("titulo"):
                    item["props"]["titulo"] = d["kv"]["titulo"]
                for lado in ("esquerda", "direita"):
                    ref = d["kv"].get(lado)
                    if ref and "@" in ref:
                        f, e = ref.split("@", 1)
                        item["midias"][lado] = {"fonte": f.strip(), "entrada": float(e)}
                    else:
                        escolha = sel.escolher(L, busca, fontes)
                        item["midias"][lado] = {"fonte": escolha["fonte"], "entrada": escolha["entrada"]}
                        item["revisar"] = True
                        item["motivo"] = "lado da comparação escolhido automaticamente: confirme que o rótulo corresponde à imagem"
            else:
                item["props"]["principal"] = d["args"][0] if d["args"] else ""
                if len(d["args"]) > 1:
                    item["props"]["apoio"] = d["args"][1]
                if d["kv"].get("sobrescrito"):
                    item["props"]["sobrescrito"] = d["kv"]["sobrescrito"]
                ref = d["kv"].get("fundo")
                if ref == "nenhum":
                    pass
                elif ref and "@" in ref:
                    f, e = ref.split("@", 1)
                    item["midias"]["fundo"] = {"fonte": f.strip(), "entrada": float(e)}
                else:
                    escolha = sel.escolher(L, busca, fontes, fundo=True)
                    item["midias"]["fundo"] = {"fonte": escolha["fonte"], "entrada": escolha["entrada"]}
            itens.append(item)
            t = fim_m
        if b - t < 0.05:
            continue
        vel = float(perfil.get("efeitos", {}).get("velocidade", 1.0) or 1.0)
        for (s, e) in _fatias(t, b, ritmo, cortes_palavra):
            nv += 1
            restritas = fontes
            if mist is not None:  # mistura vídeo × imagem: cada take puxa o tempo de tela para a % pedida
                pool = fontes or todas_fontes
                imgs = [f for f in pool if mistura.eh_imagem(f)]
                vids = [f for f in pool if not mistura.eh_imagem(f)]
                if imgs and vids:
                    restritas = imgs if mistura.quer_imagem(t_img, t_clip, e - s, mist["pct"]) else vids
            escolha = sel.escolher((e - s) * vel, busca, restritas,
                                    priorizar_relevancia=com_direcao and not manuais.get(idx + 1))
            t_clip += e - s
            if mistura.eh_imagem(escolha["fonte"]):
                t_img += e - s
            itens.append({"id": f"v{nv:03d}", "tipo": "clipe", "inicio": s, "fim": e, "paragrafo": idx + 1,
                          **escolha, "saida": round(escolha["entrada"] + (e - s) * vel, 3)})

    aud = perfil["audio"]

    timeline = {
        "versao": 1,
        "episodio": ep.nome,
        "perfil": perfil["nome"],
        "idioma": perfil["idioma"],
        "fps": perfil["fps"],
        "duracao": dur,
        "base_da_duracao": base,
        "narracao": {"arquivo": "narracao.wav", "inicio": 0.0, "volume_db": aud["narracao_db"]} if ep.narracao.exists() else None,
        **compor_trilha(ep, perfil, dur, inicios),
        "audio_fontes": ({"volume_db": aud["audio_das_fontes_db"], "ducking": True}
                         if aud.get("audio_das_fontes_db") is not None else None),
        "legendas": {"ativas": perfil["legendas"]["ativas"] and bool(palavras), "origem": "trabalho/transcricao.json"},
        "efeitos": {"transicao": ritmo["transicao"], "transicao_s": ritmo["transicao_s"]},
        "video": itens,
        "_ajuda": ("Edite à vontade: troque 'fonte'/'entrada' de um clipe (ou use 'fv trocar'), "
                   "rótulos em props, volumes em narracao/trilha. 'saida' é informativa; o render usa entrada + (fim - inicio)."),
    }
    from .efeitos import atribuir
    atribuir(itens, perfil.get("efeitos", {}))
    if com_direcao:
        from .direcao_visual import aplicar

        timeline = aplicar(
            timeline, perfil, paragrafos=paragrafos, inicios=inicios, fins=fins, palavras=palavras,
            duracao_voz=dur_voz, tempos_exatos=exatos, fontes=ler_json(ep.trabalho / "fontes.json"),
            metadados=ler_json(ep.trabalho / "midia.json", {}).get("itens", {}),
            manuais=manuais,
        )
    itens = timeline["video"]
    timeline["mistura"] = mistura.resumo(itens, mist)
    timeline["para_revisar"] = [i["id"] for i in itens if i.get("revisar")]
    return timeline


def gravar_timeline(ep: Episodio, timeline: dict, forcar: bool) -> Path:
    if ep.timeline.exists() and not forcar:
        raise ErroFluxo(f"{ep.timeline} já existe (pode ter edições suas). Use --forcar para recriar; "
                        "a versão anterior vai para trabalho/timeline.anterior.json")
    if ep.timeline.exists():
        from .edicao import aprovacoes_em_rascunho

        if aprovacoes_em_rascunho(ep):
            raise ErroFluxo("Salve ou descarte as aprovações no editor antes de refazer a montagem.")
        texto = ep.timeline.read_text(encoding="utf-8")
        anterior = ler_json(ep.timeline)
        novas = {cena["id"]: cena for cena in timeline["video"]}
        for cena in anterior["video"]:
            if cena.get("aprovada") is not True:
                continue
            ident = cena["id"]
            sem_aprovacao = {k: v for k, v in cena.items() if k != "aprovada"}
            if ident not in novas or {k: v for k, v in novas[ident].items() if k != "aprovada"} != sem_aprovacao:
                raise ErroFluxo(f"A nova montagem altera a cena {ident} travada. Destrave-a antes de refazer a montagem.")
            novas[ident]["aprovada"] = True
        timeline["para_revisar"] = [i["id"] for i in timeline["video"] if i.get("revisar") and not i.get("aprovada")]
        (ep.trabalho / "timeline.anterior.json").write_text(texto, encoding="utf-8")
    gravar_json(ep.timeline, timeline)
    n_rev = len(timeline["para_revisar"])
    log(f"[timeline] {ep.timeline} — {len(timeline['video'])} itens, {timeline['duracao']:.2f}s, {n_rev} para revisar")
    return ep.timeline
