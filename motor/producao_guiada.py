"""Preparação local de um episódio antes dos envios de material e narração."""
import io
import secrets
import re
import zipfile
from xml.etree import ElementTree as ET
from .episodio import criar_episodio
from .util import EPISODIOS, PERFIS, RAIZ, ErroFluxo, gravar_json, ler_json, slug
from .estilos_video import opcoes

def validar_canal(canal):
    if not isinstance(canal,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", canal) or canal.startswith("_") or not (PERFIS/f"{canal}.json").is_file():
        raise ErroFluxo("Escolha um canal existente.")

def reservar(d):
    canal=d.get("canal")
    validar_canal(canal)
    tema=str(d.get("tema") or "Nova produção")
    nome=slug(tema)[:35]+"_"+secrets.token_hex(5)
    ep=criar_episodio(nome, canal, tema)
    token=secrets.token_urlsafe(24)
    gravar_json(RAIZ/"studio_dados"/"reservas"/f"{nome}.json", {"reserva":token,"canal":canal})
    return {"episodio":ep.nome,"reserva":token}

def validar_reserva(nome,token,canal):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", nome): raise ErroFluxo("Reserva inválida.")
    r=ler_json(RAIZ/"studio_dados"/"reservas"/f"{nome}.json",{})
    if not token or not secrets.compare_digest(str(token),r.get("reserva","")) or r.get("canal")!=canal:
        raise ErroFluxo("Reserva inválida para este canal.")

def salvar_estilo(canal,d):
    validar_canal(canal)
    path=PERFIS/f"{canal}.json"
    opts=opcoes(d)
    opts.pop("autorizar_ia",None)
    cfg=ler_json(path)
    anterior=cfg.get("estilo_video",{})
    cfg["estilo_video"]={**(anterior if opts.get("id",anterior.get("id"))==anterior.get("id") else {}),**opts}
    gravar_json(path,cfg)
    return cfg["estilo_video"]

def texto_docx(blob):
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            info=z.getinfo("word/document.xml")
            if info.file_size>8*1024*1024: raise ErroFluxo("Documento muito grande.")
            xml=z.read(info)
            if b"<!DOCTYPE" in xml.upper(): raise ErroFluxo("Documento inválido.")
            root=ET.fromstring(xml)
        w="{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        return "\n\n".join(texto for p in root.iter(w+"p") if (texto:="".join(x.text or "" for x in p.iter(w+"t")).strip()))
    except (zipfile.BadZipFile,KeyError,ET.ParseError,RuntimeError) as e:
        raise ErroFluxo("Envie um documento .docx válido.") from e
