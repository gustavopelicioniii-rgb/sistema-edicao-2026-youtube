"""Direção opcional da montagem. A timeline algorítmica fornece os trechos de reserva."""
import hashlib
import json
import sqlite3
from itertools import groupby
from pathlib import Path

from . import mistura
from .diretor_plano import validar
from .montagem import ler_roteiro
from .util import ErroFluxo, gravar_json, ler_json, log


def chave(dados):
    return hashlib.sha256(json.dumps(dados, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def configuracao(ep, perfil):
    cfg = dict(perfil.get("estilo_video") or {})
    for k in ("autorizar_ia", "teto_chamadas", "revisor"):
        if k in ep.config.get("estudio", {}):
            cfg[k] = ep.config["estudio"][k]
    return cfg


def sessao(cfg):
    from .provedores_diretor import SessaoDiretor
    motor = cfg["motor"]
    consentimento = cfg.get("autorizar_ia")
    if consentimento is True:
        consentimento = {"provedor": motor, "texto": True, "imagens": not cfg.get("economico", False)}
    return SessaoDiretor(motor, max_chamadas=cfg.get("teto_chamadas", 20),
                         max_imagens=cfg.get("teto_imagens", 40), consentimento=consentimento or None,
                         economico=cfg.get("economico", False), modelo=cfg.get("modelo"),
                         codex_validado=cfg.get("codex_validado") is True)


def chamar(ep, cfg, provedor, passe, dados, instrucao, esquema, imagens=()):
    pasta = ep.trabalho / "diretor"
    pasta.mkdir(parents=True, exist_ok=True)
    hashes = [hashlib.sha256(img).hexdigest() for img in imagens]
    assinatura = chave([cfg["motor"], cfg.get("modelo"), passe, dados, instrucao, esquema, hashes])
    cache = pasta / f"{passe}-{assinatura}.json"
    if cache.is_file():
        try:
            resposta = ler_json(cache)
            log(f"[diretor] cache do passe {passe} ({assinatura[:8]})")
            return resposta
        except (ValueError, OSError):
            pass
    # A reserva precede o transporte. Retomadas e revisões compartilham o teto deste episódio.
    banco = sqlite3.connect(pasta / "consumo.sqlite3")
    try:
        with banco:
            banco.execute("CREATE TABLE IF NOT EXISTS consumo (imagens INTEGER NOT NULL)")
            banco.execute("BEGIN IMMEDIATE")
            n, imgs = banco.execute("SELECT COUNT(*), COALESCE(SUM(imagens), 0) FROM consumo").fetchone()
            if n >= cfg.get("teto_chamadas", 20) or imgs + len(imagens) > cfg.get("teto_imagens", 40):
                raise ErroFluxo("teto de chamadas ou imagens do episódio atingido")
            banco.execute("INSERT INTO consumo VALUES (?)", (len(imagens),))
    finally:
        banco.close()
    resposta = provedor.dirigir({"pedido": dados, "sistema": instrucao, "esquema": esquema,
                                "miniaturas": list(imagens)})
    if not isinstance(resposta, dict):
        raise ValueError("resposta do diretor precisa ser um objeto")
    gravar_json(cache, resposta)
    return resposta


def autorizado(cfg):
    a = cfg.get("autorizar_ia")
    return cfg.get("motor") == "ollama" or a is True or (
        isinstance(a, dict) and a.get("provedor") == cfg.get("motor") and a.get("texto") is True)


def candidatos(ep, itens, fontes, metadados, economico):
    fichas, imagens = {}, []
    for item in itens:
        for take in [item, *item.get("candidatos", [])[:5]]:
            fid = take.get("fonte")
            if fid not in fontes or fid in fichas:
                continue
            info = metadados.get(fid, {})
            ficha = {"id": fid, "tipo": "imagem" if mistura.eh_imagem(fid) else "take",
                     "duracao": fontes[fid]["duracao"], "entrada": take.get("entrada", 0),
                     "descricao": info.get("descricao") or info.get("busca") or fontes[fid].get("titulo_original")}
            pasta = ep.trabalho / "analise" / "quadros" / fid
            if not economico and pasta.is_dir():
                quadro = pasta / f"{take.get('plano', 0):04d}.jpg"
                if quadro.is_file():
                    ficha["miniatura"] = len(imagens)
                    imagens.append(quadro.read_bytes())
            fichas[fid] = ficha
    return list(fichas.values()), imagens


OBJETO = {"type": "object"}
PLANO = {"type": "object", "required": ["segmentos"], "properties": {
    "segmentos": {"type": "array", "items": {"type": "object"}},
    "pedidos_imagem_ia": {"type": "array", "items": {"type": "object"}}}}
INSTRUCAO = ("Finalize o bloco. Devolva segmentos contíguos cobrindo exatamente inicio até fim. "
             "Cada segmento tem inicio, fim, tipo (take, imagem ou motion), fonte (id), entrada, "
             "movimento, transicao e motivo curto. Motion exige habilidade e props. Use os tempos "
             "das palavras, o ritmo e a mistura. Não repita a fonte em 30 segundos. "
             "Pode incluir pedidos_imagem_ia [{para,prompt,motivo}], sempre com uma fonte de reserva.")


def dirigir(ep, perfil, timeline):
    cfg = configuracao(ep, perfil)
    motor = cfg.get("motor", "algoritmo")
    if motor == "algoritmo" or ep.config.get("sincronizado"):
        return timeline
    avisos, novos, planos = [], [], []
    if not autorizado(cfg):
        return {**timeline, "diretor": {"avisos": ["Diretor externo sem autorização. Montagem pelo algoritmo."]}}
    try:
        provedor = sessao(cfg)
        from .habilidades import catalogo
        habilidades = catalogo()
    except (ImportError, ValueError, ErroFluxo) as exc:
        log(f"[diretor] algoritmo: {exc}")
        return {**timeline, "diretor": {"avisos": [str(exc)]}}
    fontes = {fid: f for fid, f in ler_json(ep.trabalho / "fontes.json", {}).items()
              if Path(f["caminho"]).is_file()}
    meta = ler_json(ep.trabalho / "midia.json", {}).get("itens", {})
    roteiro = ler_roteiro(ep.roteiro)
    palavras = ler_json(ep.trabalho / "transcricao.json", {}).get("palavras", [])
    blocos = [list(itens) for _, itens in groupby(timeline["video"], lambda i: (i["paragrafo"] - 1) // 5)]
    log(f"[diretor] {motor}: previsão de {3 * len(blocos)} chamadas antes das correções; "
        f"teto de {cfg.get('teto_chamadas', 20)} chamadas no episódio")
    for base in blocos:
        ini, fim = base[0]["inicio"], base[-1]["fim"]
        p1, p2 = base[0]["paragrafo"], base[-1]["paragrafo"]
        fala = [w for w in palavras if ini <= w["inicio"] < fim]
        dados = {"inicio": ini, "fim": fim, "roteiro": roteiro[p1-1:p2], "palavras": fala,
                 "ritmo": perfil.get("ritmo"), "mistura": mistura.config(perfil),
                 "estilo": {k: v for k, v in cfg.items() if k in ("id", "habilidades", "tipografia", "textura")},
                 "identidade": perfil.get("identidade"), "guia": perfil.get("estudio", {}).get("guia")}
        try:
            estrutura = chamar(ep, cfg, provedor, "estrutura", dados,
                              "Planeje ritmo, visuais, destaques e clima por parágrafo. Preserve a fala.", OBJETO)
            consent = cfg.get("autorizar_ia")
            economico = cfg.get("economico") or isinstance(consent, dict) and not consent.get("imagens")
            fichas, imgs = candidatos(ep, base, fontes, meta, economico)
            material = chamar(ep, cfg, provedor, "material", {**dados, "estrutura": estrutura, "candidatos": fichas},
                              "Escolha fonte e entrada por trecho entre os candidatos. Justifique.", OBJETO, imgs)
            pacote = {**dados, "estrutura": estrutura, "material": material, "candidatos": fichas,
                      "habilidades": habilidades}
            for tentativa in range(2):
                plano = chamar(ep, cfg, provedor, "acabamento", pacote, INSTRUCAO, PLANO)
                try:
                    itens = validar(plano, base, fontes, fala, perfil, novos)
                    break
                except (TypeError, ValueError, KeyError, ErroFluxo) as exc:
                    if tentativa:
                        raise
                    pacote = {**pacote, "corrija": str(exc), "plano_anterior": plano}
            for i, item in enumerate(itens):
                item["id"] = f"d{p1:04d}_{i+1:03d}"
            if plano.get("pedidos_imagem_ia"):
                avisos.append("Pedidos de imagem do diretor aguardam confirmação. A montagem usa o material disponível.")
            novos.extend(itens)
            planos.append(plano)
        except (ErroFluxo, OSError, ValueError, TypeError, KeyError, ImportError, sqlite3.Error) as exc:
            aviso = f"Parágrafos {p1}–{p2} pelo algoritmo: {exc}"
            avisos.append(aviso)
            log(f"[diretor] {aviso}")
            novos.extend({"motivo": "Seleção do algoritmo de reserva", **item} for item in base)
    relatorio = {"versao": 1, "provedor": motor, "blocos": planos, "avisos": avisos}
    gravar_json(ep.trabalho / "diretor" / "plano.json", relatorio)
    return {**timeline, "video": novos, "diretor": relatorio, "mistura": mistura.resumo(novos, mistura.config(perfil)),
            "para_revisar": [i["id"] for i in novos if i.get("revisar")]}
