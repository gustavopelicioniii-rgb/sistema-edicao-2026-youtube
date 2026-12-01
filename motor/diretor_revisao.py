"""Revisão opcional do MP4, limitada pelo orçamento do diretor."""
import tempfile
from pathlib import Path
from .diretor import autorizado, chamar, configuracao, sessao
from .util import ErroFluxo, exigir, gravar_json, ler_json, log, rodar

ESQUEMA = {
    "type": "object",
    "properties":{"observacoes":{"type":"array","items":{
        "type":"object","properties":{"id":{"type":"string"},"problema":{"type":"string"}},
        "required":["id","problema"],"additionalProperties":False}}},
    "required":["observacoes"],"additionalProperties":False,
}

def revisar(ep, perfil, video):
    cfg = configuracao(ep, perfil)
    if not cfg.get("revisor") or cfg.get("motor", "algoritmo") == "algoritmo" or not autorizado(cfg):
        return 0
    consentimento = cfg.get("autorizar_ia")
    if cfg.get("economico") or isinstance(consentimento, dict) and not consentimento.get("imagens"):
        return 0
    tl = ler_json(ep.timeline)
    fala = ler_json(ep.trabalho / "transcricao.json", {}).get("palavras", [])
    itens = []
    for i in tl["video"]:
        if i.get("aprovada"):
            continue
        meio = (i["inicio"] + i["fim"]) / 2
        if not itens or meio - itens[-1]["tempo"] >= 3:
            itens.append({"id":i["id"],"tempo":meio,
                          "fala":" ".join(w.get("p","") for w in fala if i["inicio"]<=w["inicio"]<i["fim"])})
    itens = itens[:min(12, cfg.get("teto_imagens", 40))]
    if not itens:
        return 0
    try:
        with tempfile.TemporaryDirectory() as tmp:
            quadros = []
            for idx, item in enumerate(itens):
                arq = Path(tmp) / f"{idx}.jpg"
                rodar([exigir("ffmpeg"),"-v","error","-ss",str(item["tempo"]),"-i",video,
                       "-frames:v","1","-vf","scale=480:-2",arq])
                quadros.append(arq.read_bytes())
            resposta = chamar(ep,cfg,sessao(cfg),"revisao",{"quadros":itens},
                              "Compare cada quadro com a fala na mesma ordem. Só sinalize problemas concretos, com o ID e uma sugestão breve.",ESQUEMA,quadros)
        ids = {i["id"] for i in itens}
        problemas = {v["id"]:v["problema"].strip()[:480] for v in resposta.get("observacoes", [])
                     if isinstance(v,dict) and isinstance(v.get("id"),str) and v["id"] in ids and isinstance(v.get("problema"),str)}
    except (ErroFluxo, OSError, ValueError, KeyError, TypeError) as e:
        log(f"[diretor] Revisão pós-render indisponível: {e}")
        return 0
    for item in tl["video"]:
        if problemas.get(item["id"]):
            item["revisar"] = True
            item["revisao_ia"] = problemas[item["id"]]
    if problemas:
        tl["para_revisar"] = [i["id"] for i in tl["video"] if i.get("revisar") and not i.get("aprovada")]
        gravar_json(ep.timeline, tl)
    return len(problemas)
