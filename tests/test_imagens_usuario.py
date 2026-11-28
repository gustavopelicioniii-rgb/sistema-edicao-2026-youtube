"""Imagens do usuário: viram clipe, entram no parágrafo, saem sem deixar rastro."""
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from motor import imagens_usuario  # noqa: E402
from motor.episodio import Episodio  # noqa: E402
from motor.montagem import ler_roteiro  # noqa: E402


def png(cor=(200, 30, 30)) -> bytes:
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (320, 180), cor).save(b, "PNG")
    return b.getvalue()


class TestImagensUsuario(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        p = Path(self.tmp.name) / "ep"
        (p / "trabalho").mkdir(parents=True)
        (p / "episodio.json").write_text('{"perfil": "documentario-en"}', encoding="utf-8")
        (p / "roteiro.txt").write_text("@busca: lighthouse at night\nPrimeiro.\n\n@busca: ocean waves\nSegundo.\n",
                                       encoding="utf-8")
        self.ep = Episodio(p)
        # clipe falso: o teste não precisa do FFmpeg
        self.p_clipe = mock.patch("motor.imagens_ia.imagem_para_clipe",
                                  side_effect=lambda img, destino, *a, **k: destino.write_bytes(b"mp4") or destino)
        self.p_clipe.start()

    def tearDown(self):
        self.p_clipe.stop()
        self.tmp.cleanup()

    def fontes(self):
        return [[d["args"] for d in x["diretivas"] if d["nome"] == "fontes"] for x in ler_roteiro(self.ep.roteiro)]

    def test_paragrafo_escolhido_e_remocao(self):
        item = imagens_usuario.importar(self.ep, png(), "foto.png", 2)
        self.assertTrue(item["id"].startswith("us_"))
        self.assertTrue((self.ep.pasta / item["arquivo"]).exists())
        self.assertEqual(self.fontes(), [[], [[item["id"]]]])
        lst = imagens_usuario.listar(self.ep)
        self.assertEqual([x["id"] for x in lst["itens"]], [item["id"]])
        self.assertEqual(len(lst["paragrafos"]), 2)
        # reenviar a mesma imagem para outro parágrafo move, não duplica
        imagens_usuario.importar(self.ep, png(), "foto.png", 1)
        self.assertEqual(self.fontes(), [[[item["id"]]], []])
        imagens_usuario.remover(self.ep, item["id"])
        self.assertEqual(self.fontes(), [[], []])
        self.assertFalse((self.ep.pasta / item["arquivo"]).exists())
        self.assertEqual(imagens_usuario.listar(self.ep)["itens"], [])

    def test_automatico_usa_clip(self):
        with mock.patch.object(imagens_usuario, "paragrafo_mais_parecido", return_value=2) as m:
            item = imagens_usuario.importar(self.ep, png(), "x.jpg")
        self.assertEqual(item["paragrafo"], 2)
        self.assertTrue(item["automatico"])
        self.assertEqual([p["busca"] for p in m.call_args.args[1]], ["lighthouse at night", "ocean waves"])

    def test_erros(self):
        from motor.util import ErroFluxo
        with self.assertRaises(ErroFluxo):
            imagens_usuario.importar(self.ep, b"nao e imagem", "x.jpg", 1)
        with self.assertRaises(ErroFluxo):
            imagens_usuario.importar(self.ep, png(), "x.jpg", 9)
        with self.assertRaises(ErroFluxo):
            imagens_usuario.remover(self.ep, "../../etc")


class TestSeletorPrefereImagemDoUsuario(unittest.TestCase):
    """A imagem enviada vai para um take do parágrafo, mesmo com nota CLIP menor, e não para fundo de cartão."""

    def setUp(self):
        from motor.util import gravar_json
        self.tmp = tempfile.TemporaryDirectory()
        p = Path(self.tmp.name) / "ep"
        (p / "trabalho").mkdir(parents=True)
        (p / "episodio.json").write_text('{"perfil": "documentario-en"}', encoding="utf-8")
        gravar_json(p / "trabalho" / "planos.json", [
            {"fonte": f, "plano": 0, "inicio": 0.0, "fim": 8.0, "dur": 8.0, "lum": 80, "sat": 100}
            for f in ("pb_1", "pb_2", "us_abc")])
        gravar_json(p / "trabalho" / "fontes.json", {f: {"duracao": 8.0} for f in ("pb_1", "pb_2", "us_abc")})
        self.ep = Episodio(p)
        self.perfil = {"selecao": {"ignorar_inicio_s": 0, "ignorar_fim_s": 0, "luminancia_minima": 10,
                                   "clip_limiar": 0.25}, "ritmo": {"take_min_s": 1.5}}
        rank = [{"fonte": "pb_1", "plano": 0, "inicio": 0.0, "fim": 8.0, "dur": 8.0, "score": 0.33},
                {"fonte": "pb_2", "plano": 0, "inicio": 0.0, "fim": 8.0, "dur": 8.0, "score": 0.31},
                {"fonte": "us_abc", "plano": 0, "inicio": 0.0, "fim": 8.0, "dur": 8.0, "score": 0.22}]
        self.p_buscar = mock.patch("motor.analise.buscar", return_value=rank)
        self.p_buscar.start()

    def tearDown(self):
        self.p_buscar.stop()
        self.tmp.cleanup()

    def test_fundo_de_cartao_evita_e_take_usa(self):
        from motor.montagem import Seletor
        sel = Seletor(self.ep, self.perfil, usar_clip=True)
        fontes = ["us_abc", "pb_1", "pb_2"]
        self.assertEqual(sel.escolher(3, "farol", fontes, fundo=True)["fonte"], "pb_1")
        self.assertEqual(sel.escolher(3, "farol", fontes)["fonte"], "us_abc")
        self.assertEqual(sel.escolher(3, "farol", fontes)["fonte"], "pb_2")

    def test_sem_fontes_no_paragrafo_nao_forca(self):
        from motor.montagem import Seletor
        sel = Seletor(self.ep, self.perfil, usar_clip=True)
        self.assertEqual(sel.escolher(3, "farol", None)["fonte"], "pb_1")


if __name__ == "__main__":
    unittest.main()
