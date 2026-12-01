"""Contrato público de motion para o diretor, a timeline e o render."""
from __future__ import annotations

import json
import math
import re
from copy import deepcopy
from functools import lru_cache

from .util import ErroFluxo, RAIZ


@lru_cache(maxsize=1)
def _fichas():
    fichas = {}
    for grupo in ("editorial", "acabamento", "legado"):
        arquivo = RAIZ / "painel" / f"studio-habilidades-{grupo}.json"
        if not arquivo.is_file():
            continue
        for ficha in json.loads(arquivo.read_text(encoding="utf-8-sig")):
            fichas[ficha["id"]] = ficha
    return fichas


def catalogo() -> list[dict]:
    """Cópia editável das fichas, incluindo JSON Schema, exemplo e duração em segundos."""
    return deepcopy(list(_fichas().values()))


def _validar(valor, schema, campo):
    tipo = schema["type"]
    tipos = {"object": dict, "array": list, "string": str, "number": (int, float), "integer": int}
    if not isinstance(valor, tipos[tipo]) or isinstance(valor, bool):
        raise ErroFluxo(f"{campo}: esperado {tipo}")
    if "enum" in schema and valor not in schema["enum"]:
        raise ErroFluxo(f"{campo}: escolha inválida")
    if tipo == "object":
        campos = schema["properties"]
        for nome in schema.get("required", []):
            if nome not in valor:
                raise ErroFluxo(f"{campo}.{nome}: campo obrigatório")
        for nome, item in valor.items():
            if nome not in campos:
                raise ErroFluxo(f"{campo}.{nome}: campo desconhecido")
            _validar(item, campos[nome], f"{campo}.{nome}")
    elif tipo == "array":
        if not schema.get("minItems", 0) <= len(valor) <= schema.get("maxItems", math.inf):
            raise ErroFluxo(f"{campo}: quantidade de itens inválida")
        for i, item in enumerate(valor):
            _validar(item, schema["items"], f"{campo}[{i}]")
    elif tipo == "string":
        if not valor.strip() or not schema.get("minLength", 0) <= len(valor) <= schema.get("maxLength", math.inf):
            raise ErroFluxo(f"{campo}: tamanho de texto inválido")
        if "pattern" in schema and not re.search(schema["pattern"], valor):
            raise ErroFluxo(f"{campo}: formato inválido")
    elif not math.isfinite(valor) or not schema.get("minimum", -math.inf) <= valor <= schema.get("maximum", math.inf):
        raise ErroFluxo(f"{campo}: número fora dos limites")


def validar_habilidade(id: str, props: dict, duracao: float | None = None) -> dict:
    ficha = _fichas().get(id) if isinstance(id, str) else None
    if not ficha:
        raise ErroFluxo(f"Habilidade desconhecida: {id}")
    if duracao is not None and (type(duracao) not in (float, int) or
                                not ficha["duracao_min"] <= duracao <= ficha["duracao_max"]):
        raise ErroFluxo(f"{id}: duração fora dos limites")
    _validar(props, ficha["schema"], id)
    return deepcopy(props)


def preparar_item(item, fontes):
    habilidade = item["habilidade"]
    props = validar_habilidade(habilidade, item.get("props", {}), item["fim"] - item["inicio"])
    midias = dict(item.get('midias', {}))
    for slot in _fichas()[habilidade]["midias"]:
        if slot in props:
            fonte = props.pop(slot)
            if fonte not in fontes:
                raise ErroFluxo(f"{habilidade}.{slot}: fonte '{fonte}' não registrada")
            midias[slot] = {"fonte": fonte, "entrada": 0}
    templates = {"cartao_data": "CartaoData", "cartao_titulo": "CartaoTitulo", "comparacao": "Comparacao",
                 "empuxo": "DiagramaEmpuxo"}
    if habilidade.startswith("cartao_"):
        props["principal"] = props.pop("texto")
    if habilidade not in templates:
        props["habilidade"] = habilidade
    return {**item, "template": templates.get(habilidade, "Habilidade"), "props": props, "midias": midias}

