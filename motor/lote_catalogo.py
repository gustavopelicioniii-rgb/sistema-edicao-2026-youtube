"""Catálogo endereçado por conteúdo. Publica o índice após validar todo o lote."""
import csv
import hashlib
import io
import json
import re
import shutil
import tempfile
import zipfile
from contextlib import ExitStack
from pathlib import Path, PurePosixPath

from . import lote
from .util import exigir, ffprobe, gravar_json, ler_json, rodar


def manifesto(dados, nome):
    texto = dados.decode("utf-8-sig")
    linhas = json.loads(texto) if nome.lower().endswith(".json") else list(csv.DictReader(io.StringIO(texto)))
    if not isinstance(linhas, list):
        raise ValueError("Manifesto JSON deve conter uma lista.")
    saida = {}
    for linha in linhas:
        if not isinstance(linha, dict):
            raise ValueError("Linha de manifesto inválida.")
        arquivo = lote.nome_seguro(linha.get("arquivo")).casefold()
        if arquivo in saida:
            raise ValueError(f"Entrada repetida no manifesto: {arquivo}")
        d = {k: linha[k] for k in ("momento", "uso", "observacao") if linha.get(k)}
        if d.get("uso", "take") not in ("take", "fundo", "documento", "mapa", "retrato", "referencia"):
            raise ValueError("Uso inválido no manifesto.")
        for k in ("paragrafo", "ordem"):
            if linha.get(k) not in ("", None):
                if not str(linha[k]).isdigit() or int(linha[k]) < 1:
                    raise ValueError(f"{k} inválido no manifesto.")
                d[k] = int(linha[k])
        saida[arquivo] = d
    return saida


def expandir(pasta, arquivos, stack):
    entradas = []
    for i, a in enumerate(arquivos):
        src = pasta / f"{i}.part"
        if lote.tipo_de(a["nome"]) != "zip":
            entradas.append((a, lambda arquivo=src: arquivo.open('rb')))
            continue
        z = stack.enter_context(zipfile.ZipFile(src))
        for item in z.infolist():
            if item.is_dir():
                continue
            if len(entradas) >= lote.MAX_FILES or lote.tipo_de(item.filename) == "zip":
                raise ValueError("ZIP aninhado ou com excesso de arquivos.")
            meta = dict(nome=item.filename, tamanho=item.file_size, referencia=a["referencia"])
            entradas.append((meta, lambda arq=item, zip_=z: zip_.open(arq)))
    lote.validar([a for a, _ in entradas])
    return entradas


def vetor_local(thumb):
    from PIL import Image
    from .analise import _clip
    if not (Path.home() / ".cache/clip/ViT-B-32.pt").is_file():
        return None
    c = _clip()
    with Image.open(thumb) as img, c["torch"].no_grad():
        x = c["pre"](img.convert("RGB")).unsqueeze(0).to(c["dev"])
        f = c["m"].encode_image(x).float()
        return (f / f.norm(dim=-1, keepdim=True))[0].cpu().tolist()


def analisar(original, temp, tipo):
    from PIL import Image, ImageOps, ImageDraw

    thumb = temp / "miniatura.jpg"
    normal = original
    w = h = dur = None
    def ff(*args):
        rodar([exigir("ffmpeg"), "-nostdin", "-v", "error", "-protocol_whitelist", "file,pipe",
               "-i", original, *args])

    if tipo == "imagem":
        normal = temp / "imagem.jpg"
        if original.suffix.lower() == ".heic":
            ff("-frames:v", "1", normal)
        with Image.open(normal if normal.exists() else original) as img:
            img = ImageOps.exif_transpose(img).convert("RGB")
            w, h = img.size
            img.thumbnail((1920, 1920))
            img.save(normal, quality=92)
            img.thumbnail((384, 384))
            img.save(thumb)
    elif tipo in ("video", "audio"):
        info = ffprobe(original)
        dur = float(info["format"]["duration"])
        stream = next((s for s in info["streams"] if s["codec_type"] == ("video" if tipo == "video" else "audio")), None)
        if not stream:
            raise ValueError(f"Arquivo sem faixa de {tipo}.")
        if tipo == "video":
            w, h = stream["width"], stream["height"]
            normal = temp / "video.mp4"
            ff("-map", "0:v:0", "-an", "-vf",
               "scale=1920:1080:force_original_aspect_ratio=decrease:force_divisible_by=2",
               "-c:v", "libx264", "-pix_fmt", "yuv420p", normal)
            ff("-frames:v", "1", "-vf", "scale=320:-1", thumb)
        else:
            ff("-filter_complex", "showwavespic=s=320x160", "-frames:v", "1", thumb)
    elif tipo == "documento":
        rodar([exigir("pdftoppm"), "-f", "1", "-l", "1", "-singlefile", "-scale-to", "1080",
               "-jpeg", original, temp / "pagina"])
        normal = temp / "pagina.jpg"
        with Image.open(normal) as img:
            w, h = img.size
            img.thumbnail((384, 384))
            img.save(thumb)
    return normal, thumb, w, h, dur


def processar(pasta, estado, atualizar):
    base = lote.destino(estado["tipo"], estado["destino"])
    material = base / "material"
    material.mkdir(parents=True, exist_ok=True)
    # Os destinos são criados em tempo de execução, inclusive bibliotecas fora de studio_dados.
    for privado in (material, base / "trabalho"):
        privado.mkdir(exist_ok=True)
        (privado / ".gitignore").touch(exist_ok=True)
        if not (privado / ".gitignore").stat().st_size:
            (privado / ".gitignore").write_text("*\n", encoding="utf-8")
    caminho = base / "trabalho/catalogo.json"
    itens = {it["hash"]: it for it in ler_json(caminho, {"itens": []})["itens"]}
    with ExitStack() as stack:
        entradas = expandir(pasta, estado["arquivos"], stack)
        regras = {}
        arquivos = []
        for a, abrir in entradas:
            if lote.tipo_de(a["nome"]) == "manifesto":
                with abrir() as arq:
                    novas = manifesto(arq.read(), a["nome"])
                if regras.keys() & novas.keys():
                    raise ValueError("Manifestos com entradas conflitantes.")
                regras.update(novas)
            else:
                arquivos.append((a, abrir))
        nomes = {a["nome"].casefold() for a, _ in arquivos}
        # Manifesto relativo à pasta que o navegador incluiu no nome.
        for chave in list(regras):
            if chave not in nomes:
                candidatos = [n for n in nomes if n.endswith("/" + chave)]
                if len(candidatos) != 1:
                    raise ValueError(f"Arquivo ausente ou ambíguo no manifesto: {chave}")
                if candidatos[0] in regras:
                    raise ValueError(f"Entrada repetida no manifesto: {chave}")
                regras[candidatos[0]] = regras.pop(chave)
        atualizar(total=len(arquivos), feitos=0)
        for i, (a, abrir) in enumerate(arquivos, 1):
            nome = a["nome"]
            tipo = lote.tipo_de(nome)
            regra = regras.get(nome.casefold(), {})
            with tempfile.TemporaryDirectory(dir=material) as tmp:
                temp = Path(tmp)
                ext = Path(nome).suffix.lower()
                original = temp / ("original" + ext)
                sha = hashlib.sha256()
                with abrir() as origem, original.open("wb") as f:
                    while bloco := origem.read(lote.MIB):
                        sha.update(bloco)
                        f.write(bloco)
                digest = sha.hexdigest()
                item = itens.get(digest)
                if item is None:
                    normal, thumb, w, h, dur = analisar(original, temp, tipo)
                    vetor = vetor_local(thumb) if tipo != "audio" else None
                    tags = re.findall(r"[^\W_]+", PurePosixPath(nome).stem.lower())
                    rel = Path("material") / digest
                    item = dict(id="mat_" + digest[:20], hash=digest, nome=nome, tipo=tipo,
                                arquivo=(rel / normal.name).as_posix(), original=(rel / original.name).as_posix(),
                                miniatura=(rel / thumb.name).as_posix(), largura=w, altura=h, duracao=dur,
                                descricao=" ".join(tags), origem_descricao="nome", tags=tags, vetor=vetor,
                                tipo_visual={"imagem": "foto", "documento": "documento"}.get(tipo, tipo),
                                usado_em=[], licenca="própria")
                    final = base / rel
                    final.mkdir(exist_ok=True)
                    for f in temp.iterdir():
                        f.replace(final / f.name)
                    itens[digest] = item
                m = re.match(r"^p(\d+)(?:_(\d+))?_", Path(nome).stem, re.I)
                item.update(regra)
                item["referencia"] = a["referencia"] or item.get("uso") == "referencia"
                if m or regra.get("paragrafo") or "paragrafo_sugerido" not in item:
                    item.update(paragrafo_sugerido=int(m[1]) if m else regra.get("paragrafo"),
                                ordem=int(m[2]) if m and m[2] else regra.get("ordem", 0),
                                origem_encaixe="nome" if m else "manifesto" if regra.get("paragrafo") else None)
                if regra.get("uso") in ("mapa", "retrato", "documento"):
                    item["tipo_visual"] = regra["uso"]
            atualizar(feitos=i)
    gravar_json(caminho, {"versao": 1, "itens": list(itens.values())})
