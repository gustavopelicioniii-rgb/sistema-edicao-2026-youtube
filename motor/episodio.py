"""Perfis de canal e dados de episódio — mantidos separados.

Perfil  = preferências do canal (perfis/<nome>.json): idioma, formato, identidade,
          ritmo, legendas, áudio, templates de motion.
Episódio = materiais de um vídeo (episodios/<nome>/): links, fontes, roteiro,
          narração, músicas, timeline e saídas.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .util import EPISODIOS, PERFIS, ErroFluxo, gravar_json, ler_json, mesclar

FORMATOS = {
    "horizontal": (1920, 1080),
    "vertical": (1080, 1920),
}

PERFIL_BASE = ler_json(PERFIS / "_base.json")


def carregar_perfil(nome: str, sobrescrever: dict | None = None) -> dict:
    p = PERFIS / f"{nome}.json"
    if not p.exists():
        disponiveis = ", ".join(sorted(x.stem for x in PERFIS.glob("*.json") if not x.stem.startswith("_")))
        raise ErroFluxo(f"perfil '{nome}' não existe. Disponíveis: {disponiveis}")
    canal = ler_json(p)
    perfil = mesclar(PERFIL_BASE, canal)
    perfil = mesclar(perfil, sobrescrever or {})
    from .estilos_video import resolver
    perfil = resolver(perfil, canal, sobrescrever)
    perfil["nome"] = nome
    return perfil


@dataclass
class Episodio:
    pasta: Path

    @classmethod
    def abrir(cls, nome_ou_caminho: str) -> "Episodio":
        p = Path(nome_ou_caminho)
        if not p.is_absolute() and not p.exists():
            p = EPISODIOS / nome_ou_caminho
        if not (p / "episodio.json").exists():
            raise ErroFluxo(f"episódio não encontrado (falta episodio.json): {p}")
        return cls(p.resolve())

    # --- dados do episódio -------------------------------------------------
    @property
    def nome(self) -> str:
        return self.pasta.name

    @property
    def config(self) -> dict:
        return ler_json(self.pasta / "episodio.json")

    def perfil(self, nome: str | None = None) -> dict:
        cfg = self.config
        return carregar_perfil(nome or cfg["perfil"], cfg.get("sobrescrever_perfil"))

    # --- caminhos fixos ------------------------------------------------------
    links = property(lambda s: s.pasta / "links.txt")
    fontes_txt = property(lambda s: s.pasta / "fontes.txt")
    fontes_dir = property(lambda s: s.pasta / "fontes")
    baixados_dir = property(lambda s: s.pasta / "fontes" / "baixados")
    roteiro = property(lambda s: s.pasta / "roteiro.txt")
    narracao = property(lambda s: s.pasta / "narracao.wav")
    musicas_dir = property(lambda s: s.pasta / "musicas")
    timeline = property(lambda s: s.pasta / "timeline.json")
    trabalho = property(lambda s: s.pasta / "trabalho")
    saida = property(lambda s: s.pasta / "saida")

    def garantir_pastas(self) -> None:
        for d in (self.fontes_dir, self.baixados_dir, self.musicas_dir, self.trabalho, self.saida):
            d.mkdir(parents=True, exist_ok=True)


def criar_episodio(nome: str, perfil: str, titulo: str = "") -> Episodio:
    carregar_perfil(perfil)  # valida que existe
    pasta = EPISODIOS / nome
    if (pasta / "episodio.json").exists():
        raise ErroFluxo(f"episódio já existe: {pasta}")
    ep = Episodio(pasta)
    ep.garantir_pastas()
    gravar_json(pasta / "episodio.json", {
        "perfil": perfil,
        "titulo": titulo or nome,
        "sobrescrever_perfil": {},
    })
    if not ep.links.exists():
        ep.links.write_text("# Um link do YouTube por linha. Linhas com # são ignoradas.\n", encoding="utf-8")
    if not ep.fontes_txt.exists():
        ep.fontes_txt.write_text(
            "# Caminhos de vídeos locais que NÃO devem ser copiados (um por linha).\n"
            "# Opcional: id=caminho  (ex.: t1=D:/videos/trailer1.mp4)\n", encoding="utf-8")
    if not ep.roteiro.exists():
        ep.roteiro.write_text("Cole aqui o roteiro. Parágrafos separados por linha em branco.\n", encoding="utf-8")
    return ep
