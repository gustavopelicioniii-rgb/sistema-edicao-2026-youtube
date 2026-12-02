"""Fase 3: Ponte Flow (prompts, pacotes, importação com encaixe, cotas por conta e vigia da pasta)."""
import io
import json
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from motor import painel, ponte_flow
from motor.episodio import Episodio
from motor.util import ErroFluxo, ler_json

ROTEIRO = """// teste
@busca: ancient ship sailing at dawn
Imagine um navio antigo saindo do porto ao amanhecer, com velas enormes e dezenas de marinheiros no convés.

@busca: steel cargo ship floating on calm sea
Hoje os navios de aço pesam centenas de milhares de toneladas e mesmo assim continuam flutuando no mar.

@busca: archimedes bathtub water displacement
O segredo está na água que eles empurram para o lado, uma ideia que Arquimedes descreveu há dois mil anos.
"""


def _imagem(cor) -> bytes:
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (64, 36), cor).save(buf, "PNG")
    return buf.getvalue()


class BaseFlow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        raiz = Path(self.tmp.name)
        self.ep_dir = raiz / "episodios" / "navios-teste"
        self.ep_dir.mkdir(parents=True)
        (self.ep_dir / "episodio.json").write_text(json.dumps({"perfil": "estudio-teste", "titulo": "Navios"}), encoding="utf-8")
        (self.ep_dir / "roteiro.txt").write_text(ROTEIRO, encoding="utf-8")
        self.ep = Episodio(self.ep_dir)
        self.vigiada = raiz / "vigiada"
        self.patches = [mock.patch.object(ponte_flow, "ARQ_CONTAS", raiz / "flow.json"),
                        mock.patch.object(ponte_flow, "EPISODIOS", raiz / "episodios"),
                        mock.patch.object(ponte_flow, "pasta_vigiada", lambda: self.vigiada)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def preparar(self, **kw):
        with redirect_stdout(io.StringIO()):
            return ponte_flow.preparar(self.ep, **{"por_paragrafo": 2, "tamanho": 5, **kw})


class TestPrepararPacotes(BaseFlow):
    def test_cenas_codigos_e_pacotes(self):
        r = self.preparar()
        cod = ponte_flow.codigo_episodio("navios-teste")
        self.assertEqual(r["total"], 6)
        self.assertEqual([c["codigo"] for c in r["cenas"]][:2], [f"{cod}-C001", f"{cod}-C002"])
        self.assertEqual([(l["codigo"], l["total"]) for l in r["lotes"]], [(f"{cod}-L01", 5), (f"{cod}-L02", 1)])
        primeiro = r["cenas"][0]["prompt"]
        self.assertTrue(primeiro.startswith("ancient ship sailing at dawn, wide establishing shot"))
        self.assertIn("16:9", primeiro)
        self.assertIn("no watermark", primeiro)
        texto = (self.ep_dir / "trabalho" / "flow" / f"{cod}-L01" / "instrucao.txt").read_text(encoding="utf-8")
        self.assertIn(f'collection named "{cod}-L01"', texto)
        self.assertIn(f"1. [{cod}-C001] ancient ship", texto)
        self.assertIn("Do not ask me for confirmation", texto)
        linhas = (self.ep_dir / "trabalho" / "flow" / f"{cod}-L01" / "prompts.txt").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(linhas), 5)
        self.assertTrue(self.vigiada.is_dir())

    def test_preparar_de_novo_nao_duplica_e_editar_prompt(self):
        self.preparar()
        r = self.preparar()
        self.assertEqual(r["total"], 6)
        self.assertEqual(len(r["lotes"]), 2)
        cod = r["cenas"][3]["codigo"]
        ponte_flow.editar_prompt(self.ep, cod, "a steel ship, macro shot")
        texto = (self.ep_dir / "trabalho" / "flow" / r["lotes"][0]["codigo"] / "instrucao.txt").read_text(encoding="utf-8")
        self.assertIn(f"[{cod}] a steel ship, macro shot", texto)
        with self.assertRaises(ErroFluxo):
            ponte_flow.editar_prompt(self.ep, cod, "")

    def test_validacoes(self):
        for kw in ({"tipo": "audio"}, {"tamanho": 99}, {"por_paragrafo": 20}, {"conta": "nao-existe"},
                   {"tipo": "video", "modelo": "nano-banana-pro"}):
            with self.assertRaises(ErroFluxo):
                self.preparar(**kw)
        (self.ep_dir / "roteiro.txt").unlink()
        with self.assertRaises(ErroFluxo):
            self.preparar()

    def test_video_usa_veo_e_formato_vertical(self):
        with mock.patch.object(Episodio, "perfil", lambda s, n=None: {"formato": "vertical", "ritmo": {"take_max_s": 4}}):
            r = self.preparar(tipo="video", por_paragrafo=1)
        self.assertEqual(r["lotes"][0]["modelo"], "veo-3.1-lite")
        self.assertIn("slow cinematic camera movement", r["cenas"][0]["prompt"])
        self.assertIn("9:16", r["cenas"][0]["prompt"])
        self.assertEqual(r["lotes"][0]["estimativa"]["gasta"], 15)  # 3 vídeos x 5 créditos


class TestCasar(BaseFlow):
    def arquivos(self, nomes, origem=""):
        return [(Path(f"/x/{n}"), n, origem) for n in nomes]

    def test_codigo_no_nome_ordem_do_lote_e_sobras(self):
        self.preparar()
        e = ponte_flow.estado(self.ep)
        cod = e["codigo"]
        pares, sobras = ponte_flow.casar(e, self.arquivos([f"img [{cod}-C004].png"]), usar_clip=False)
        self.assertEqual((pares[0][1]["codigo"], pares[0][2], pares[0][3]), (f"{cod}-C004", "codigo", 1.0))
        # ZIP com o nome do lote e 5 arquivos sem código: ordem natural da coleção
        nomes = [f"image ({i}).png" for i in (10, 2, 3, 4, 1)]
        pares, sobras = ponte_flow.casar(e, self.arquivos(nomes, f"{cod}-L01"), usar_clip=False)
        por_nome = {self.arquivos(nomes)[i][1]: c["codigo"] for i, c, m, _ in pares}
        self.assertEqual(por_nome["image (1).png"], f"{cod}-C001")
        self.assertEqual(por_nome["image (10).png"], f"{cod}-C005")
        self.assertTrue(all(m == "ordem" for _, _, m, _ in pares))
        # mais arquivos do que cenas livres: o excesso volta como sobra
        pares, sobras = ponte_flow.casar(e, self.arquivos([f"a{i}.png" for i in range(8)]), usar_clip=False)
        self.assertEqual((len(pares), len(sobras)), (6, 2))
        self.assertTrue(all(m == "sequencia" for _, _, m, _ in pares))


class TestImportar(BaseFlow):
    def test_importa_encaixa_nao_duplica_e_anota_uso(self):
        ponte_flow.salvar_conta({"nome": "Ultra 1", "plano": "ultra", "perfil_chrome": "Profile 2"})
        self.preparar(por_paragrafo=1, conta="ultra-1")
        e = ponte_flow.estado(self.ep)
        cod = e["codigo"]
        pasta = Path(self.tmp.name) / "baixados"
        pasta.mkdir()
        z = pasta / f"{cod}-L01.zip"
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr(f"x/{cod}-C003.png", _imagem("blue"))
            zf.writestr("image 1.png", _imagem("red"))
            zf.writestr("image 2.png", _imagem("green"))
        with redirect_stdout(io.StringIO()):
            rel = ponte_flow.importar(self.ep, [z], usar_clip=False)
        self.assertEqual(len(rel["importados"]), 3, rel)
        metodos = {i["cena"]: i["metodo"] for i in rel["importados"]}
        self.assertEqual(metodos[f"{cod}-C003"], "codigo")
        midia = ler_json(self.ep_dir / "trabalho" / "midia.json")
        itens = [it for it in midia["itens"].values() if it.get("codigo_flow")]
        self.assertEqual(len(itens), 3)
        self.assertTrue(all(it["gerada_por_ia"] and it["provedor"] == "flow" and it["id"].startswith("us_") for it in itens))
        par3 = next(it for it in itens if it["codigo_flow"] == f"{cod}-C003")
        self.assertEqual(par3["paragrafo"], 3)
        self.assertIn(par3["id"], midia["paragrafos"]["3"]["fontes"])
        self.assertIn(f"@fontes: {par3['id']}", (self.ep_dir / "roteiro.txt").read_text(encoding="utf-8"))
        r = ponte_flow.resumo(self.ep)
        self.assertEqual((r["importadas"], r["lotes"][0]["status"]), (3, "importado"))
        # reimportar o mesmo ZIP não duplica nem gasta cota de novo
        with redirect_stdout(io.StringIO()):
            rel2 = ponte_flow.importar(self.ep, [z], usar_clip=False)
        self.assertEqual((len(rel2["importados"]), len(rel2["repetidos"])), (0, 3))
        cotas = ponte_flow.resumo_cotas()
        conta = next(c for c in cotas["contas"] if c["id"] == "ultra-1")
        self.assertEqual(conta["imagens_24h"]["nano-banana-pro"], 3)
        # grade de conferência: troca o arquivo de cena
        ponte_flow.mover(self.ep, f"{cod}-C003", f"{cod}-C001")
        midia = ler_json(self.ep_dir / "trabalho" / "midia.json")
        self.assertEqual(midia["itens"][par3["id"]]["paragrafo"], 1)
        estado = {c["codigo"]: c for c in ponte_flow.estado(self.ep)["cenas"]}
        self.assertEqual(estado[f"{cod}-C001"]["fid"], par3["id"])
        self.assertEqual(estado[f"{cod}-C001"]["metodo"], "manual")

    def test_importar_sem_pacotes_falha(self):
        with self.assertRaises(ErroFluxo):
            ponte_flow.importar(self.ep, [])


class TestContasECotas(BaseFlow):
    def test_cadastro_sem_dados_sensiveis(self):
        c = ponte_flow.salvar_conta({"nome": "Ultra Canal Bíblia", "plano": "ultra-200", "canais": ["biblia", "x/../y"]})
        self.assertEqual((c["id"], c["canais"]), ("ultra-canal-b-blia", ["biblia"]))
        for ruim in ({"nome": "eu@gmail.com"}, {"nome": ""}, {"nome": "A", "plano": "free"},
                     {"nome": "A", "perfil_chrome": "../../x"}):
            with self.assertRaises(ErroFluxo):
                ponte_flow.salvar_conta(ruim)
        self.assertEqual(ponte_flow.remover_conta(c["id"]), {"removida": c["id"]})

    def test_janela_de_24h_e_mes(self):
        ponte_flow.salvar_conta({"nome": "U1", "plano": "ultra"})
        agora = datetime(2026, 12, 10, 12, tzinfo=timezone.utc)
        ponte_flow.registrar_uso("u1", "ep", "L01", "nano-banana-pro", 450, agora - timedelta(hours=2))
        ponte_flow.registrar_uso("u1", "ep", "L01", "nano-banana-pro", 300, agora - timedelta(hours=30))
        ponte_flow.registrar_uso("u1", "ep", "L02", "veo-3.1-lite", 100, agora - timedelta(days=2))
        ponte_flow.registrar_uso("u1", "ep", "L03", "veo-3.1-lite", 100, agora - timedelta(days=15))  # mês anterior
        e = ponte_flow.estimativa("u1", "nano-banana-pro", 60, agora)
        self.assertEqual((e["usado"], e["limite"], e["cabe"]), (450, 500, False))
        v = ponte_flow.estimativa("u1", "veo-3.1-lite", 10, agora)
        self.assertEqual((v["usado"], v["gasta"], v["limite"], v["cabe"]), (500, 50, 10_000, True))


class TestVigia(BaseFlow):
    def test_vigia_espera_download_terminar_e_enfileira_uma_vez(self):
        self.preparar()
        cod = ponte_flow.estado(self.ep)["codigo"]
        self.vigiada.mkdir(exist_ok=True)
        (self.vigiada / f"{cod}-L01.zip").write_bytes(b"PK")
        (self.vigiada / f"{cod}-L02.zip.crdownload").write_bytes(b"..")
        (self.vigiada / "foto-sem-codigo.png").write_bytes(b"..")
        fila = mock.Mock()
        fila.adicionar.return_value = {"id": "t1"}
        vigia = painel.VigiaFlow.__new__(painel.VigiaFlow)
        vigia.fila, vigia.tamanhos, vigia.enfileirados = fila, {}, set()
        with mock.patch.object(painel.Path, "home", return_value=Path(self.tmp.name) / "casa"), \
                mock.patch.object(painel.time, "time", return_value=datetime.now().timestamp() + 60):
            self.assertEqual(vigia.verificar(), [])  # 1ª volta: anota o tamanho
            self.assertEqual(len(vigia.verificar()), 1)  # tamanho parado: enfileira
            self.assertEqual(vigia.verificar(), [])  # já enfileirado
        args = fila.adicionar.call_args[0][1]
        self.assertEqual(args[:3], ["flow", "importar", "navios-teste"])
        self.assertTrue(args[3].endswith(f"{cod}-L01.zip"))
        self.assertEqual(args[-1], "--mover")


if __name__ == "__main__":
    unittest.main()
