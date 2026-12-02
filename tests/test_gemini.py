"""Fase 3: adaptador Gemini API (imagens pagas com teto), caminho D da Ponte Flow e fundo de thumbnail."""
import base64
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from motor import imagens_gemini as g
from motor import ponte_flow, thumbnail
from motor.util import ErroFluxo, ler_json
from tests.test_ponte_flow import BaseFlow


def _png(cor="red") -> str:
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (32, 18), cor).save(buf, "PNG")
    return base64.b64encode(buf.getvalue()).decode()


def resposta(cor="red"):
    return {"status": "completed", "steps": [{"type": "model_output", "content": [
        {"type": "text", "text": "ok"}, {"type": "image", "mime_type": "image/png", "data": _png(cor)}]}]}


class BaseGemini(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        raiz = Path(self.tmp.name)
        self.env = {"GEMINI_API_KEY": "chave-teste"}
        self.patches = [mock.patch.object(g, "ARQ_USO", raiz / "uso.json"),
                        mock.patch.object(g, "PASTA_CACHE", raiz / "cache"),
                        mock.patch.object(g, "chave", lambda n: self.env.get(n))]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()


class TestGemini(BaseGemini):
    def test_requisicao_resposta_cache_e_gasto(self):
        destino = Path(self.tmp.name) / "a.jpg"
        with mock.patch("motor.rede.post_json", return_value=resposta()) as post, redirect_stdout(io.StringIO()):
            g.gerar_imagem("a steel ship", destino, "16:9", episodio="ep1")
            g.gerar_imagem("a steel ship", destino, "16:9", episodio="ep1")  # cache: não chama de novo
        self.assertEqual(post.call_count, 1)
        url, corpo = post.call_args[0]
        self.assertTrue(url.endswith("/v1beta/interactions"))
        self.assertEqual(corpo["model"], "gemini-nano-banana-2.1")
        self.assertEqual(corpo["response_format"], {"type": "image", "mime_type": "image/jpeg", "aspect_ratio": "16:9",
                                                    "image_size": "1K"})
        self.assertEqual(post.call_args.kwargs["headers"], {"x-goog-api-key": "chave-teste"})
        self.assertEqual(post.call_args.kwargs["tentativas"], 1)
        self.assertTrue(destino.read_bytes().startswith(b"\x89PNG"))
        self.assertAlmostEqual(g.gasto("ep1")["episodio"], 0.0336)

    def test_tetos_param_antes_de_chamar(self):
        self.env["GEMINI_TETO_USD_VIDEO"] = "0.05"
        with mock.patch("motor.rede.post_json", side_effect=[resposta("red"), resposta("blue")]) as post, \
                redirect_stdout(io.StringIO()):
            g.gerar_imagem("one", Path(self.tmp.name) / "1.jpg", episodio="ep")
            with self.assertRaises(g.SemOrcamento):
                g.gerar_imagem("two", Path(self.tmp.name) / "2.jpg", episodio="ep")
        self.assertEqual(post.call_count, 1)
        o = g.orcamento(3, "outro")
        self.assertEqual((round(o["custo"], 4), o["cabe"]), (0.1008, False))

    def test_erros_e_configuracao(self):
        with self.assertRaises(ErroFluxo):
            g._imagem_da_resposta({"status": "completed", "steps": [{"content": [{"type": "text", "text": "blocked"}]}]})
        self.assertTrue(g._imagem_da_resposta({"output_image": {"data": _png()}}))
        self.env["GEMINI_MODELO_IMAGEM"] = "imagen-3"
        with self.assertRaises(ErroFluxo):
            g.config()
        self.env.pop("GEMINI_MODELO_IMAGEM")
        self.env["GEMINI_TAMANHO"] = "8K"
        with self.assertRaises(ErroFluxo):
            g.config()
        self.env.clear()
        self.assertFalse(g.disponivel())
        self.assertEqual(g.resumo()["disponivel"], False)
        with self.assertRaises(ErroFluxo):
            g.gerar_imagem("x", Path(self.tmp.name) / "x.jpg")
        erro = g._traduzir_erro("HTTP 403 forbidden")
        self.assertIn("GEMINI_API_KEY", str(erro))

    def test_referencias_viram_blocos_de_imagem(self):
        ref = Path(self.tmp.name) / "rosto.png"
        ref.write_bytes(base64.b64decode(_png()))
        with mock.patch("motor.rede.post_json", return_value=resposta()) as post, redirect_stdout(io.StringIO()):
            g.gerar_imagem("host", Path(self.tmp.name) / "r.jpg", referencias=[str(ref), "nao-existe.png"])
        entrada = post.call_args[0][1]["input"]
        self.assertEqual([b["type"] for b in entrada], ["text", "image"])
        self.assertEqual(entrada[1]["mime_type"], "image/png")


class TestCaminhoD(BaseFlow):
    def test_gera_o_que_falta_e_importa_pelo_codigo(self):
        self.preparar(por_paragrafo=1)
        lote = ponte_flow.estado(self.ep)["lotes"][0]["codigo"]
        cores = iter(["red", "green", "blue"])

        def falso(prompt, destino, proporcao, refs, episodio, uso):
            from PIL import Image
            Image.new("RGB", (64, 36), next(cores)).save(destino, "JPEG")
            return destino
        with mock.patch.object(g, "disponivel", return_value=True), \
                mock.patch.object(g, "orcamento", return_value={"custo": 0.1, "nome": "NB", "tamanho": "1K"}), \
                mock.patch.object(g, "gerar_imagem", side_effect=falso), redirect_stdout(io.StringIO()):
            rel = ponte_flow.gerar_pela_api(self.ep, lote)
        self.assertEqual((rel["geradas"], len(rel["importados"])), (3, 3))
        self.assertTrue(all(i["metodo"] == "codigo" for i in rel["importados"]))
        midia = ler_json(self.ep_dir / "trabalho" / "midia.json")
        self.assertTrue(all(it["provedor"] == "gemini" for it in midia["itens"].values()))
        self.assertEqual(ponte_flow.contas()["uso"], [])  # não conta como uso da conta do Flow

    def test_para_no_teto(self):
        self.preparar(por_paragrafo=1)
        lote = ponte_flow.estado(self.ep)["lotes"][0]["codigo"]
        with mock.patch.object(g, "orcamento", return_value={"custo": 0.1, "nome": "NB", "tamanho": "1K"}), \
                mock.patch.object(g, "gerar_imagem", side_effect=g.SemOrcamento("teto")), redirect_stdout(io.StringIO()):
            rel = ponte_flow.gerar_pela_api(self.ep, lote)
        self.assertEqual((rel["geradas"], rel["erros"]), (0, ["teto"]))


class TestThumbIA(unittest.TestCase):
    def test_prefere_gemini_com_referencias_e_cai_para_cloudflare(self):
        perfil = {"formato": "horizontal", "estudio": {"midia": {"ia": {"referencias": ["ref/rosto.jpg"]}}}}
        pasta = Path(tempfile.gettempdir())
        with mock.patch.object(g, "disponivel", return_value=True), \
                mock.patch.object(g, "gerar_imagem", return_value=pasta / "x.jpg") as gem:
            thumbnail._fundo_ia({}, "sinking ship", pasta, 1, perfil, "ep")
        prompt, _, proporcao, refs, ep, uso = gem.call_args[0]
        self.assertIn("extreme close-up", prompt)
        self.assertIn("same person or character", prompt)
        self.assertEqual((proporcao, refs, ep, uso), ("16:9", ["ref/rosto.jpg"], "ep", "thumbnail"))
        from motor import imagens_ia
        with mock.patch.object(g, "disponivel", return_value=False), \
                mock.patch.object(imagens_ia, "disponivel", return_value=True), \
                mock.patch.object(imagens_ia, "gerar_imagem", return_value=pasta / "y.jpg") as cf:
            self.assertEqual(thumbnail._fundo_ia({}, "ship", pasta, 0, perfil, "ep"), pasta / "y.jpg")
        self.assertEqual(cf.call_count, 1)
        self.assertIsNone(thumbnail._fundo_ia({"ia": False}, "ship", pasta))


if __name__ == "__main__":
    unittest.main()
