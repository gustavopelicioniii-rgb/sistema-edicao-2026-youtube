"""Imagens por IA (Cloudflare Workers AI) — sem rede: a API é simulada.
Rode: .venv\\Scripts\\python -m unittest discover tests"""
import base64
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from motor import banco, imagens_ia, publicacao  # noqa: E402
from motor.episodio import carregar_perfil  # noqa: E402
from motor.util import ErroFluxo, ffprobe  # noqa: E402

CONTA = "0123456789abcdef0123456789abcdef"
CHAVES = {"CLOUDFLARE_ACCOUNT_ID": CONTA, "CLOUDFLARE_API_TOKEN": "tok456"}


def jpeg_falso(cor=(200, 80, 40), lado=64) -> bytes:
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (lado, lado), cor).save(buf, "JPEG")
    return buf.getvalue()


class TestImagensIA(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cache = Path(self.tmp.name) / "cache"
        self.p_cache = mock.patch.object(imagens_ia, "PASTA_CACHE", self.cache)
        self.p_env = mock.patch.dict(os.environ, CHAVES)
        from motor import config  # o .env de verdade do usuário nunca entra nos testes
        self.p_arquivo = mock.patch.object(config, "ENV", Path(self.tmp.name) / "nao-existe.env")
        self.p_cache.start()
        self.p_env.start()
        self.p_arquivo.start()

    def tearDown(self):
        self.p_arquivo.stop()
        self.p_env.stop()
        self.p_cache.stop()
        self.tmp.cleanup()

    def test_custo_publicado_do_flux_schnell(self):
        self.assertAlmostEqual(imagens_ia.neurons_estimados(imagens_ia.MODELO_PADRAO, 4), 57.6)
        self.assertAlmostEqual(imagens_ia.neurons_estimados(imagens_ia.MODELO_PADRAO, 8), 96.0)
        # ~170 imagens por dia na cota grátis
        self.assertEqual(int(imagens_ia.COTA_GRATIS // imagens_ia.neurons_estimados(imagens_ia.MODELO_PADRAO, 4)), 173)

    def test_gera_grava_cache_e_anota_uso(self):
        resposta = {"result": {"image": base64.b64encode(jpeg_falso()).decode()}, "success": True, "errors": []}
        destino = Path(self.tmp.name) / "out" / "a.jpg"
        with mock.patch("motor.rede.post_json", return_value=resposta) as post:
            imagens_ia.gerar_imagem("city skyline at night", destino, passos=4, seed=7)
            imagens_ia.gerar_imagem("city skyline at night", destino, passos=4, seed=7)  # 2ª vez: cache
        self.assertEqual(post.call_count, 1)
        url, corpo = post.call_args.args
        self.assertIn(f"/accounts/{CONTA}/ai/run/@cf/black-forest-labs/flux-1-schnell", url)
        self.assertEqual(corpo, {"prompt": "city skyline at night", "steps": 4})  # o schnell recusa "seed"
        self.assertEqual(post.call_args.kwargs["headers"]["Authorization"], "Bearer tok456")
        self.assertTrue(destino.read_bytes().startswith(b"\xff\xd8"))  # JPEG
        self.assertAlmostEqual(imagens_ia.uso_hoje(), 57.6)

    def test_para_antes_de_estourar_a_cota(self):
        with mock.patch.object(imagens_ia, "uso_hoje", return_value=9480.0), \
                mock.patch("motor.rede.post_json") as post:
            with self.assertRaises(imagens_ia.SemCota):
                imagens_ia.gerar_imagem("x", Path(self.tmp.name) / "b.jpg", limite_diario=9500)
        post.assert_not_called()

    def test_flux2_envia_referencia_e_invalida_cache_se_imagem_mudar(self):
        raiz = Path(self.tmp.name)
        pasta = raiz / "referencias"
        pasta.mkdir()
        ref = pasta / "personagem.jpg"
        ref.write_bytes(jpeg_falso())
        resposta = {"result": {"image": base64.b64encode(jpeg_falso()).decode()}}
        with mock.patch.object(imagens_ia, "RAIZ", raiz), \
                mock.patch.object(imagens_ia, "_post_flux2", return_value=resposta) as post:
            kwargs = {"modelo": imagens_ia.MODELO_REFERENCIA, "referencias": ["referencias/personagem.jpg"]}
            destino = raiz / "cena.jpg"
            imagens_ia.gerar_imagem("walking", destino, **kwargs)
            imagens_ia.gerar_imagem("walking", destino, **kwargs)
            self.assertEqual(post.call_count, 1)
            self.assertEqual(post.call_args.args[2], [ref.read_bytes()])
            ref.write_bytes(jpeg_falso((20, 40, 200)))
            imagens_ia.gerar_imagem("walking", destino, **kwargs)
            self.assertEqual(post.call_count, 2)
            self.assertAlmostEqual(imagens_ia.uso_hoje(), 2 * (4 * 26.05 + 5.37))
            with self.assertRaisesRegex(ErroFluxo, "dentro da pasta"):
                imagens_ia._referencias_locais(["../personagem.jpg"])

    def test_erro_de_cota_da_api_vira_mensagem_clara(self):
        erro = ErroFluxo('HTTP 429 em https://api.cloudflare.com/...: {"errors":[{"code":4006,"message":"you have used '
                         'up your daily free allocation of 10,000 neurons"}]}')
        with mock.patch("motor.rede.post_json", side_effect=erro):
            with self.assertRaises(imagens_ia.SemCota) as ctx:
                imagens_ia.gerar_imagem("x", Path(self.tmp.name) / "c.jpg")
        self.assertIn("00:00 UTC", str(ctx.exception))

    def test_formatos_de_resposta(self):
        b64 = base64.b64encode(b"abc").decode()
        self.assertEqual(imagens_ia._imagem_da_resposta({"image": b64}), b"abc")
        self.assertEqual(imagens_ia._imagem_da_resposta({"result": {"image": f"data:image/jpeg;base64,{b64}"}}), b"abc")
        with self.assertRaises(ErroFluxo):
            imagens_ia._imagem_da_resposta({"success": False, "errors": [{"code": 10000, "message": "Authentication error"}]})
        with self.assertRaises(ErroFluxo):
            imagens_ia._imagem_da_resposta({"result": {}})

    def test_detecta_chave_colada_errada(self):
        curl = 'curl "https://api.cloudflare.com/client/v4/user/tokens/verify" \\'
        with mock.patch.dict(os.environ, {"CLOUDFLARE_API_TOKEN": curl}):
            self.assertIn("comando de teste", imagens_ia.problema_chaves())
            self.assertFalse(imagens_ia.disponivel())
            with self.assertRaises(ErroFluxo) as ctx:
                imagens_ia.gerar_imagem("x", Path(self.tmp.name) / "d.jpg")
            self.assertIn("comando de teste", str(ctx.exception))
        with mock.patch.dict(os.environ, {"CLOUDFLARE_ACCOUNT_ID": "conta-errada"}):
            self.assertIn("32 caracteres", imagens_ia.problema_chaves())
        conta_ok = "0123456789abcdef0123456789abcdef"
        with mock.patch.dict(os.environ, {"CLOUDFLARE_ACCOUNT_ID": conta_ok, "CLOUDFLARE_API_TOKEN": "Bearer abcDEF_123-xyz"}):
            self.assertIsNone(imagens_ia.problema_chaves())  # "Bearer <token>" colado inteiro é aceito
            self.assertEqual(imagens_ia._token(), "abcDEF_123-xyz")
            self.assertTrue(imagens_ia.disponivel())

    def test_aceita_o_comando_de_teste_colado_inteiro(self):
        from motor import config
        curl = 'curl "https://api.cloudflare.com/client/v4/user/tokens/verify" \\'
        env = Path(self.tmp.name) / ".env"
        env.write_text(f"CLOUDFLARE_ACCOUNT_ID={CONTA}\nCLOUDFLARE_API_TOKEN={curl}\n"
                       '-H "Authorization: Bearer AbC123_tokenDeTeste-xyz987654"\n', encoding="utf-8")
        with mock.patch.object(config, "ENV", env), mock.patch.dict(os.environ, {"CLOUDFLARE_API_TOKEN": curl}):
            self.assertEqual(imagens_ia._token(), "AbC123_tokenDeTeste-xyz987654")
            self.assertIsNone(imagens_ia.problema_chaves())
            self.assertTrue(imagens_ia.disponivel())

    def test_sem_chaves_o_provedor_fica_de_fora(self):
        perfil = carregar_perfil("documentario-en")
        with mock.patch.dict(os.environ, {"CLOUDFLARE_ACCOUNT_ID": "", "CLOUDFLARE_API_TOKEN": ""}):
            with self.assertRaises(banco.Indisponivel):
                banco.ImagensIA(perfil["estudio"]["midia"], perfil)

    def test_provedor_cria_variacoes_por_take(self):
        perfil = carregar_perfil("documentario-en")
        cands = banco.ImagensIA(perfil["estudio"]["midia"], perfil).buscar("old steam train in the mountains", 3)
        self.assertEqual(len({c["id"] for c in cands}), 3)
        self.assertTrue(all(c["id"].startswith("ia_") and c["gerada_por_ia"] for c in cands))
        self.assertIn("wide establishing shot", cands[0]["prompt"])
        self.assertIn("close-up", cands[2]["prompt"])
        self.assertIn("no text", cands[0]["prompt"])

    def test_imagem_vira_clipe_do_tamanho_do_video(self):
        from PIL import Image
        img = Path(self.tmp.name) / "q.jpg"
        Image.new("RGB", (256, 256), (30, 120, 200)).save(img)
        out = imagens_ia.imagem_para_clipe(img, Path(self.tmp.name) / "q.mp4", 1.0, 320, 180, 30, "zoom_in")
        info = ffprobe(out)
        v = next(s for s in info["streams"] if s["codec_type"] == "video")
        self.assertEqual((v["width"], v["height"]), (320, 180))
        self.assertAlmostEqual(float(info["format"]["duration"]), 1.0, delta=0.1)


class TestPublicacaoIA(unittest.TestCase):
    def test_itens_de_ia_em_uso_e_creditos(self):
        midia = {"itens": {"ia_1": {"provedor": "ia", "gerada_por_ia": True}, "ia_2": {"provedor": "ia", "gerada_por_ia": True},
                           "px_1": {"provedor": "pexels", "autor": "Ana"}},
                 "paragrafos": {"1": {"fontes": ["ia_1", "px_1"]}}}
        self.assertEqual(len(publicacao.itens_de_ia(midia)), 1)  # ia_2 não está em uso
        timeline = {"video": [{"fonte": "px_1"}, {"midias": {"fundo": {"fonte": "ia_2"}}},
                              {"fonte": "ia_2"}]}
        self.assertEqual(publicacao.itens_de_ia(midia, timeline), [midia["itens"]["ia_2"]])
        cred = banco.creditos(midia, {"ia_1", "px_1"})
        self.assertEqual([c["origem"] for c in cred], ["Pexels"])  # imagem de IA não entra como "banco"
        self.assertIn("inteligência artificial", publicacao.ROTULOS["pt"]["ia"])


if __name__ == "__main__":
    unittest.main()
