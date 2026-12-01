"""Imagens geradas por IA na Cloudflare (Workers AI), dentro da cota gratuita diária.

Chaves no .env do projeto:
    CLOUDFLARE_ACCOUNT_ID=...   (painel da Cloudflare > Workers AI > "Use REST API" > Account ID)
    CLOUDFLARE_API_TOKEN=...    (token com Workers AI - Read e Workers AI - Edit; o modelo pronto
                                 "Create a Workers AI API Token" já tem as duas)

Modelo padrão: @cf/black-forest-labs/flux-1-schnell (licença Apache 2.0, uso comercial permitido). Preço
publicado: 4,80 neurons por tile de 512×512 + 9,60 por passo -> ~58 neurons por imagem 1024×1024 com 4 passos.
A cota grátis é de 10.000 neurons por dia (zera às 00:00 UTC, 21h em Brasília): ~170 imagens/dia.
O consumo estimado é anotado em imagens_ia_cache/uso.json e o fv para antes de estourar a cota.

Usos no estúdio: provedor de mídia "ia" (imagem por parágrafo, transformada em clipe com movimento) e
fundo de thumbnail. Imagem realista de IA pede a declaração de "conteúdo alterado ou sintético" no YouTube.
"""
from __future__ import annotations

import base64
import binascii
import math
import threading
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .config import chave
from .util import RAIZ, ErroFluxo, exigir, gravar_json, hash_curto, ler_json, log, rodar

PASTA_CACHE = RAIZ / "imagens_ia_cache"
MODELO_PADRAO = "@cf/black-forest-labs/flux-1-schnell"
MODELO_REFERENCIA = "@cf/black-forest-labs/flux-2-klein-4b"
COTA_GRATIS = 10_000
# neurons publicados em https://developers.cloudflare.com/workers-ai/platform/pricing/ (por tile 512² e por passo)
PRECOS = {"@cf/black-forest-labs/flux-1-schnell": (4.80, 9.60)}
LADO_PADRAO = 1024
ESTILO_PADRAO = ("cinematic documentary photograph, natural light, realistic, highly detailed, wide horizontal "
                 "composition, no text, no letters, no watermark, no logo")


class SemCota(ErroFluxo):
    """A cota gratuita do dia acabou (ou acabaria com este pedido)."""


def _token_do_comando_de_teste() -> str | None:
    """Quem cola o comando de teste inteiro da Cloudflare deixa o token na linha 'Authorization: Bearer <token>'."""
    import re
    from . import config
    if not config.ENV.exists():
        return None
    m = re.search(r"Authorization:\s*Bearer\s+([A-Za-z0-9_\-.]{20,})", config.ENV.read_text(encoding="utf-8-sig",
                                                                                          errors="replace"))
    return m.group(1) if m else None


def _token() -> str:
    t = chave("CLOUDFLARE_API_TOKEN") or ""
    if t.lower().startswith("bearer "):  # aceita "Bearer <token>" colado inteiro
        t = t[7:].strip()
    if "curl" in t.lower() or "://" in t:  # aceita o comando de teste colado inteiro (2 linhas)
        t = _token_do_comando_de_teste() or t
    return t


def problema_chaves() -> str | None:
    """Explica o erro mais comum ao preencher o .env; None se está tudo certo ou se nada foi configurado."""
    import re
    conta, tok = chave("CLOUDFLARE_ACCOUNT_ID"), _token()
    if not conta and not tok:
        return None
    if not conta or not tok:
        return f"falta {'CLOUDFLARE_ACCOUNT_ID' if not conta else 'CLOUDFLARE_API_TOKEN'} no .env"
    if not re.fullmatch(r"[0-9a-fA-F]{32}", conta):
        return ("CLOUDFLARE_ACCOUNT_ID deve ter 32 caracteres (0-9 e a-f): copie o 'Account ID' em "
                "Workers AI > Use REST API")
    if "curl" in tok.lower() or "://" in tok or any(c in tok for c in ' "\'\\'):
        return ("CLOUDFLARE_API_TOKEN está com o comando de teste (curl …) e não com o token: cole só o código "
                "longo que a Cloudflare mostra ao criar o token (o mesmo que vem depois de 'Bearer ' no teste)")
    return None


def disponivel() -> bool:
    return bool(chave("CLOUDFLARE_ACCOUNT_ID") and _token()) and problema_chaves() is None


def neurons_estimados(modelo: str, passos: int, largura: int = LADO_PADRAO, altura: int = LADO_PADRAO,
                      referencias: int = 0) -> float:
    if modelo == MODELO_REFERENCIA:
        return math.ceil(largura / 512) * math.ceil(altura / 512) * 26.05 + referencias * 5.37
    tile, passo = PRECOS.get(modelo, PRECOS[MODELO_PADRAO])
    tiles = math.ceil(largura / 512) * math.ceil(altura / 512)
    return round(tile * tiles + passo * passos, 2)


def _dia_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def uso_hoje() -> float:
    return float(ler_json(PASTA_CACHE / "uso.json", {}).get(_dia_utc(), 0.0))


_TRAVA_USO = threading.Lock()


def _anotar_uso(neurons: float) -> None:
    # várias imagens são geradas em paralelo: sem a trava, duas threads gravam uso.json ao mesmo tempo
    # (no Windows o 2º open do .tmp falha com PermissionError e a soma perderia um pedido)
    with _TRAVA_USO:
        p = PASTA_CACHE / "uso.json"
        uso = ler_json(p, {})
        dia = _dia_utc()
        uso = {dia: round(float(uso.get(dia, 0.0)) + neurons, 2)}  # só o dia corrente interessa
        gravar_json(p, uso)


def _url(modelo: str) -> str:
    conta = chave("CLOUDFLARE_ACCOUNT_ID")
    return f"https://api.cloudflare.com/client/v4/accounts/{conta}/ai/run/{modelo}"


def _imagem_da_resposta(r: dict) -> bytes:
    """Aceita {"result": {"image": b64}, "success": true} e {"image": b64}."""
    if isinstance(r, dict) and r.get("success") is False:
        raise ErroFluxo(f"Cloudflare recusou: {_mensagem_erro(r)}")
    corpo = r.get("result", r) if isinstance(r, dict) else {}
    b64 = (corpo or {}).get("image")
    if not b64:
        raise ErroFluxo(f"resposta da Cloudflare sem imagem: {str(r)[:200]}")
    if b64.startswith("data:"):
        b64 = b64.split(",", 1)[1]
    try:
        return base64.b64decode(b64, validate=False)
    except (binascii.Error, ValueError) as e:
        raise ErroFluxo("imagem em base64 inválida na resposta da Cloudflare") from e


def _mensagem_erro(r: dict) -> str:
    erros = r.get("errors") or []
    return "; ".join(f"{e.get('code')}: {e.get('message')}" for e in erros if isinstance(e, dict)) or str(r)[:200]


def _traduzir_erro(texto: str) -> ErroFluxo:
    conta = chave("CLOUDFLARE_ACCOUNT_ID")
    if conta:
        texto = texto.replace(conta, "<conta>")  # o ID da conta não precisa aparecer em log
    t = texto.lower()
    if "neuron" in t or "4006" in t or "http 429" in t or "daily" in t:
        return SemCota("a cota gratuita de hoje da Cloudflare acabou (10.000 neurons); ela zera às 00:00 UTC "
                       "(21h em Brasília)")
    if "http 401" in t or "http 403" in t or "authentication" in t:
        return ErroFluxo("token da Cloudflare recusado: confira CLOUDFLARE_API_TOKEN (permissões Workers AI "
                         "Read e Edit) e CLOUDFLARE_ACCOUNT_ID")
    return ErroFluxo(f"Cloudflare Workers AI: {texto[:300]}")


def _referencias_locais(referencias) -> list[bytes]:
    if not isinstance(referencias, (list, tuple)) or len(referencias) > 4:
        raise ErroFluxo("Informe até quatro imagens de referência da biblioteca local.")
    raiz = (RAIZ / "referencias").resolve()
    imagens = []
    for nome in referencias:
        if not isinstance(nome, str):
            raise ErroFluxo("O caminho da imagem de referência precisa ser texto.")
        caminho = (RAIZ / nome).resolve()
        if not caminho.is_relative_to(raiz) or caminho.suffix.lower() not in (".jpg", ".jpeg"):
            raise ErroFluxo("Use uma referência JPEG dentro da pasta referencias.")
        if not caminho.is_file() or caminho.stat().st_size > 1024 * 1024:
            raise ErroFluxo(f"Referência JPEG ausente ou grande demais: {caminho.name}")
        from io import BytesIO
        from PIL import Image
        try:
            bruto = caminho.read_bytes()
            with Image.open(BytesIO(bruto)) as img:
                if img.format != "JPEG" or max(img.size) >= 512:
                    raise ErroFluxo(f"Referência precisa ser JPEG com menos de 512 px por lado: {caminho.name}")
                img.verify()
        except OSError as erro:
            raise ErroFluxo(f"Não foi possível ler a referência JPEG: {caminho.name}") from erro
        imagens.append(bruto)
    return imagens


def _post_flux2(prompt, seed, imagens):
    import json
    from urllib.request import Request
    from .rede import _abrir

    campo = uuid4().hex
    partes = []
    for nome, valor in {"prompt": prompt, "seed": seed, "width": 1024, "height": 576}.items():
        partes.append(f'--{campo}\r\nContent-Disposition: form-data; name="{nome}"\r\n\r\n{valor}\r\n'.encode())
    for i, imagem in enumerate(imagens):
        partes.extend([f'--{campo}\r\nContent-Disposition: form-data; name="input_image_{i}"; '
                       f'filename="referencia-{i}.jpg"\r\nContent-Type: image/jpeg\r\n\r\n'.encode(),
                       imagem, b"\r\n"])
    partes.append(f"--{campo}--\r\n".encode())
    pedido = Request(_url(MODELO_REFERENCIA), data=b"".join(partes), method="POST",
                     headers={"Authorization": f"Bearer {_token()}",
                              "Content-Type": f"multipart/form-data; boundary={campo}"})
    with _abrir(pedido, 180, 1) as resposta:
        return json.load(resposta)


def gerar_imagem(prompt: str, destino: Path, modelo: str = MODELO_PADRAO, passos: int = 4, seed: int | None = None,
                 limite_diario: float = COTA_GRATIS * 0.95, referencias=()) -> Path:
    """Gera (ou reaproveita do cache) uma imagem JPEG para o prompt."""
    from .rede import post_json
    if not disponivel():
        raise ErroFluxo(problema_chaves() or "faltam CLOUDFLARE_ACCOUNT_ID e CLOUDFLARE_API_TOKEN no .env do projeto")
    prompt = " ".join(prompt.split())[:2000]
    passos = max(1, min(8, int(passos)))
    seed = int(seed if seed is not None else int(hash_curto(prompt), 16) % 2_000_000_000)
    imagens = _referencias_locais(referencias) if referencias else []
    if imagens and modelo != MODELO_REFERENCIA:
        raise ErroFluxo("O perfil precisa usar FLUX.2 Klein 4B para enviar referências visuais.")
    chave_cache = {"m": modelo, "p": prompt, "s": passos, "seed": seed}
    if imagens:
        from hashlib import sha256
        chave_cache["referencias"] = [sha256(img).hexdigest() for img in imagens]
    cache = PASTA_CACHE / f"{hash_curto(chave_cache)}.jpg"
    if not cache.exists():
        custo = neurons_estimados(modelo, passos, referencias=len(imagens))
        if uso_hoje() + custo > limite_diario:
            raise SemCota(f"o consumo estimado de hoje ({uso_hoje():.0f} neurons) chegaria ao limite configurado "
                          f"({limite_diario:.0f}); a cota grátis zera às 00:00 UTC")
        try:
            # o esquema real do flux-1-schnell só aceita prompt e steps ("seed" dos exemplos da doc dá HTTP 400);
            # a variação entre takes vem do enquadramento no prompt, e o seed só separa entradas do cache
            if modelo == MODELO_REFERENCIA:
                r = _post_flux2(prompt, seed, imagens)
            else:
                r = post_json(_url(modelo), {"prompt": prompt, "steps": passos},
                              headers={"Authorization": f"Bearer {_token()}"}, timeout=180)
        except ErroFluxo as e:
            raise _traduzir_erro(str(e)) from e
        dados = _imagem_da_resposta(r)
        PASTA_CACHE.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(dados)
        _anotar_uso(custo)
        log(f"[ia] imagem gerada ({modelo.split('/')[-1]}, ~{custo:.0f} neurons): {prompt[:70]}…")
    destino.parent.mkdir(parents=True, exist_ok=True)
    if destino.resolve() != cache.resolve():
        destino.write_bytes(cache.read_bytes())
    return destino


def prompt_de_cena(busca: str, estilo: str | None, variacao: int = 0) -> str:
    """Busca do parágrafo (em inglês) -> prompt; variações de enquadramento para takes diferentes."""
    enquadramentos = ["wide establishing shot", "medium shot", "close-up detail shot", "aerial view", "low angle shot"]
    return f"{busca}, {enquadramentos[variacao % len(enquadramentos)]}, {estilo or ESTILO_PADRAO}"


def imagem_para_clipe(img: Path, destino: Path, dur: float, largura: int, altura: int, fps: int = 30,
                      movimento: str | None = None) -> Path:
    """Imagem parada -> MP4 do tamanho do vídeo (recorte que cobre o quadro), com movimento opcional."""
    from .efeitos import filtro_movimento
    vf = f"scale={largura}:{altura}:force_original_aspect_ratio=increase,crop={largura}:{altura},setsar=1"
    fm = filtro_movimento(movimento, largura, altura, dur, 1.1) if movimento else ""
    if fm:
        vf += "," + fm
    vf += f",fps={fps},format=yuv420p"
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_name(destino.stem + ".tmp.mp4")
    rodar([exigir("ffmpeg"), "-y", "-v", "error", "-loop", "1", "-framerate", fps, "-i", img, "-t", f"{dur:.2f}",
           "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-an", tmp])
    tmp.replace(destino)
    return destino


def resumo_uso() -> str:
    hoje = uso_hoje()
    restam = max(0.0, COTA_GRATIS - hoje)
    por_imagem = neurons_estimados(MODELO_PADRAO, 4)
    return (f"hoje (UTC): ~{hoje:.0f} de {COTA_GRATIS} neurons usados; cabem ~{int(restam // por_imagem)} imagens "
            f"de {LADO_PADRAO}×{LADO_PADRAO} com 4 passos")
