"""Atualiza os caminhos antigos dos artefatos locais após mover o projeto."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import zipfile


def atualizar(raiz: Path, origem: str, aplicar: bool = False) -> list[tuple[Path, str]]:
    origem = origem.rstrip("/\\")
    destino = str(raiz.resolve())
    variantes = [
        (origem.replace("\\", "\\\\"), destino.replace("\\", "\\\\")),
        (origem.replace("\\", "/"), destino.replace("\\", "/")),
        (origem, destino),
    ]
    alteracoes = []
    for base in ("episodios", "perfis", "acervo_indice", ".claude"):
        for p in (raiz / base).rglob("*"):
            if p.suffix.lower() not in {".json", ".txt", ".md"} or not p.is_file() or p.is_symlink():
                continue
            if not p.resolve().is_relative_to(raiz.resolve()) or p.stat().st_size > 5_000_000:
                continue
            try:
                anterior = p.read_bytes().decode("utf-8")
            except UnicodeDecodeError:
                continue
            texto = anterior
            for velha, nova in variantes:
                texto = re.sub(re.escape(velha) + r"(?=[\\/]|$)", lambda _: nova, texto, flags=re.I)
            if texto != anterior:
                alteracoes.append((p, texto))
    if aplicar and alteracoes:
        pasta = raiz / "studio_dados"
        pasta.mkdir(exist_ok=True)
        sufixo = len(list(pasta.glob("antes-relocalizacao-*.zip"))) + 1
        with zipfile.ZipFile(pasta / f"antes-relocalizacao-{sufixo}.zip", "x", zipfile.ZIP_DEFLATED) as backup:
            for p, _ in alteracoes:
                backup.write(p, p.relative_to(raiz).as_posix())
        for p, texto in alteracoes:
            temporario = p.with_name(p.name + ".relocalizar.tmp")
            temporario.write_bytes(texto.encode("utf-8"))
            temporario.replace(p)
    return alteracoes


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origem", help="caminho absoluto anterior no Windows")
    parser.add_argument("--aplicar", action="store_true", help="corrige os arquivos depois de guardar um backup")
    args = parser.parse_args()
    if not Path(args.origem).is_absolute():
        parser.error("informe o caminho absoluto anterior")
    raiz = Path(__file__).resolve().parent.parent
    itens = atualizar(raiz, args.origem, args.aplicar)
    print(f"{len(itens)} arquivo(s) {'corrigidos' if args.aplicar else 'com caminho anterior'}.")


if __name__ == "__main__":
    main()
