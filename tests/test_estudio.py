"""Testes do estúdio de 1 clique (partes puras, sem rede nem mídia real).
Rode: .venv\\Scripts\\python -m unittest discover tests"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from motor import banco, estilo, publicacao, roteirista, thumbnail  # noqa: E402
from motor.episodio import carregar_perfil  # noqa: E402
from motor.montagem import ler_roteiro  # noqa: E402
from motor.narrador import frases, url_piper  # noqa: E402
from motor.util import ErroFluxo  # noqa: E402

PERFIL = carregar_perfil("documentario-en")


def roteiro_exemplo(n=5):
    return {
        "paragrafos": [{"capitulo": "Abertura" if i == 0 else ("Parte nova" if i in (2, 4) else ""),
                        "texto": f"**Parágrafo** {i} com algumas palavras [música] para narrar.",
                        "busca": f"city skyline at night; drone {i}", "busca_alternativa": "city lights"}
                       for i in range(n)],
        "titulos": ['"Um título curioso"', "Outro"],
        "descricao": "Resumo.\n\n#tag1 #tag2",
        "tags": ["#Cidade", "cidade", "noite na cidade", ""],
        "thumbnail": {"texto": "A CIDADE *NUNCA* DORME", "busca": "neon street"},
    }


class TestEstilo(unittest.TestCase):
    def test_ritmo_de_cortes(self):
        ritmo, med = estilo.ritmo_de_cortes([2.0, 2.5, 3.0, 1.5, 2.2, 2.8, 3.5, 2.1, 1.9, 2.4, 2.6, 2.3])
        self.assertAlmostEqual(med["mediana_s"], 2.35, places=2)
        self.assertLessEqual(ritmo["take_min_s"], ritmo["take_medio_s"])
        self.assertGreaterEqual(ritmo["take_max_s"], ritmo["take_medio_s"])
        self.assertEqual(ritmo["transicao"], "corte")
        self.assertTrue(all(0.55 <= v <= 1.8 for v in ritmo["variacao"]))
        self.assertLess(min(ritmo["variacao"]), 1.0)  # mistura takes curtos e longos
        self.assertGreater(max(ritmo["variacao"]), 1.0)

    def test_ritmo_lento_usa_fade_e_pouco_material_falha(self):
        ritmo, _ = estilo.ritmo_de_cortes([6.0, 7.5, 5.5, 8.0, 6.5, 9.0])
        self.assertEqual(ritmo["transicao"], "fade")
        with self.assertRaises(ErroFluxo):
            estilo.ritmo_de_cortes([2.0, 3.0])

    def test_paleta_e_identidade(self):
        import numpy as np
        px = np.array([[16, 16, 16]] * 700 + [[32, 32, 224]] * 200 + [[128, 128, 128]] * 100, dtype=np.uint8)
        pal = estilo.paleta(px, k=3)
        ident = estilo.identidade_da_paleta(pal, sat_media=40, rapido=False)
        self.assertEqual(ident["cor_primaria"], "#e02020")  # vermelho saturado (BGR 32,32,224)
        self.assertEqual(ident["cor_fundo"], "#101010")
        self.assertEqual(ident["estilo"], "sobrio")
        self.assertEqual(estilo.identidade_da_paleta(pal, 40, rapido=True)["estilo"], "neon")

    def test_movimento(self):
        self.assertEqual(estilo.classificar_movimento(0.1, 0.05, 0.1), "estatico")
        self.assertEqual(estilo.classificar_movimento(0.1, 0.8, 1.0), "zoom_in")
        self.assertEqual(estilo.classificar_movimento(0.1, -0.8, 1.0), "zoom_out")
        self.assertEqual(estilo.classificar_movimento(2.0, 0.1, 2.0), "deriva")
        self.assertEqual(estilo.movimentos_do_estilo({"estatico": 9, "zoom_in": 1}), [])
        seq = estilo.movimentos_do_estilo({"estatico": 2, "zoom_in": 4, "deriva": 4})
        self.assertIn("zoom_in", seq)
        self.assertTrue(all(a != b for a, b in zip(seq, seq[1:])))  # intercalado

    def test_ppm_da_legenda(self):
        linhas = [{"inicio": i * 3.0, "texto": "uma duas três quatro cinco seis sete"} for i in range(30)]
        self.assertAlmostEqual(estilo.ppm_da_legenda(linhas), 30 * 7 / (87 / 60), delta=0.2)
        self.assertIsNone(estilo.ppm_da_legenda(linhas[:5]))


class TestRoteirista(unittest.TestCase):
    def test_esquema_aceito_por_saida_estruturada(self):
        def checar(s):
            if s.get("type") == "object":
                self.assertIs(s.get("additionalProperties"), False)
                self.assertEqual(set(s["required"]), set(s["properties"]))
                for v in s["properties"].values():
                    checar(v)
            if s.get("type") == "array":
                checar(s["items"])
        checar(roteirista.ESQUEMA_ROTEIRO)
        checar(estilo.ESQUEMA_GUIA)

    def test_validar_limpa_e_normaliza(self):
        d = roteirista.validar(roteiro_exemplo())
        p0 = d["paragrafos"][0]
        self.assertEqual(p0["capitulo"], "")  # 1º parágrafo nunca abre capítulo
        self.assertNotIn("*", p0["texto"])
        self.assertNotIn("[música]", p0["texto"])
        self.assertNotIn(";", p0["busca"])
        self.assertEqual(d["titulos"][0], "Um título curioso")
        self.assertEqual(d["tags"], ["Cidade", "noite na cidade"])

    def test_narracao_sem_emoji_e_thumbnail_ligada_ao_tema(self):
        self.assertEqual(roteirista.limpar_texto("Já pensou nisso? 🤯 É incrível 🚀!"), "Já pensou nisso? É incrível!")
        pars = [{"texto": "Os monster trucks lotam estádios."}]
        # texto copiado de um exemplo, sem relação com o vídeo: sai do título
        self.assertEqual(roteirista.texto_thumbnail("*O FIM* DO OURO", ["O Segredo dos Monster Trucks"], pars),
                         "O *Segredo* dos Monster Trucks")
        self.assertEqual(roteirista.texto_thumbnail("MONSTROS DE *AÇO*", ["Monster trucks"], [{"texto": "aço e monstros"}]),
                         "MONSTROS DE *AÇO*")

    def test_validar_rejeita_roteiro_curto(self):
        with self.assertRaises(ErroFluxo):
            roteirista.validar(roteiro_exemplo(2))

    def test_roteiro_txt_volta_pelo_leitor_do_motor(self):
        d = roteirista.validar(roteiro_exemplo())
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "roteiro.txt"
            p.write_text(roteirista.roteiro_txt(d, PERFIL), encoding="utf-8")
            pars = ler_roteiro(p)
        self.assertEqual(len(pars), 5)
        self.assertEqual([x["texto"] for x in pars], [x["texto"] for x in d["paragrafos"]])
        self.assertEqual(pars[1]["diretivas"][0]["nome"], "busca")
        titulo = next(x for x in pars[2]["diretivas"] if x["nome"] == "titulo")
        self.assertEqual(titulo["args"], ["Parte nova"])
        self.assertEqual(titulo["kv"]["sobrescrito"], "Part 1")

    def test_documentario_vox_usa_titulo_e_capitulos_nas_colagens(self):
        from motor.estilos_video import resolver

        dados = roteirista.validar(roteiro_exemplo())
        dados["titulos"][0] = "O primeiro título | uma introdução"
        perfil = resolver(PERFIL, {}, {"estilo_video": {"id": "documentario-vox"}})
        txt = roteirista.roteiro_txt(dados, perfil)
        self.assertIn("@destaque: O primeiro título – uma introdução", txt)
        self.assertIn("@destaque: Parte nova", txt)
        self.assertNotIn("@titulo:", txt)

    def test_claude_parametros_e_fallback(self):
        dados = roteiro_exemplo()
        chamadas = {}

        class Bloco:
            def __init__(self, tipo, texto=""):
                self.type, self.text = tipo, texto

        class Msg:
            stop_reason = "end_turn"
            model = "claude-opus-5-5"
            usage = mock.Mock(input_tokens=10, output_tokens=20)
            content = [Bloco("text", '{"parcial": '), Bloco("fallback"), Bloco("text", json.dumps(dados))]

        class Stream:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def get_final_message(self):
                return Msg()

        class Cliente:
            def __init__(self, **kw):
                chamadas["cliente"] = kw
                self.beta = mock.Mock()
                self.beta.messages.stream.side_effect = lambda **k: chamadas.update(pedido=k) or Stream()

        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "teste"}), mock.patch("anthropic.Anthropic", Cliente):
            r = roteirista.chamar_llm("sis", "ped", roteirista.ESQUEMA_ROTEIRO, {"modelo": "claude-opus-5-5"}, "claude")
        self.assertEqual(r["titulos"], dados["titulos"])  # só o texto depois da troca de modelo
        k = chamadas["pedido"]
        self.assertEqual(k["model"], "claude-opus-5-5")
        self.assertEqual(k["fallbacks"], "default")
        self.assertIn("server-side-fallback-2026-07-01", k["betas"])
        self.assertEqual(k["output_config"]["format"]["type"], "json_schema")
        self.assertEqual(chamadas["cliente"]["api_key"], "teste")

    def test_claude_recusa_vira_erro(self):
        class Msg:
            stop_reason = "refusal"
            stop_details = mock.Mock(category="cyber")
            content = []

        class Stream:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def get_final_message(self):
                return Msg()

        cliente = mock.Mock()
        cliente.return_value.beta.messages.stream.return_value = Stream()
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "teste"}), mock.patch("anthropic.Anthropic", cliente):
            with self.assertRaises(ErroFluxo):
                roteirista.chamar_llm("s", "p", {}, {}, "claude")

    def test_metas(self):
        m = roteirista.metas(PERFIL, 4)
        self.assertEqual(m["palavras"], 4 * PERFIL["estudio"]["palavras_por_minuto"])
        self.assertLessEqual(m["paragrafos_min"], m["paragrafos_max"])


class TestNarrador(unittest.TestCase):
    def test_frases(self):
        self.assertEqual(frases("Oi. Tudo bem? Sim! Fim"), ["Oi.", "Tudo bem?", "Sim!", "Fim"])

    def test_url_piper(self):
        self.assertTrue(url_piper("pt_BR-faber-medium").endswith("/pt/pt_BR/faber/medium/pt_BR-faber-medium.onnx"))
        self.assertIn("/en/en_US/libritts_r/medium/", url_piper("en_US-libritts_r-medium"))
        with self.assertRaises(ErroFluxo):
            url_piper("invalida")


PEXELS = {"videos": [
    {"id": 11, "duration": 12, "url": "https://www.pexels.com/video/11/", "user": {"name": "Ana", "url": "u"},
     "video_files": [
         {"file_type": "video/mp4", "width": 3840, "height": 2160, "link": "4k", "fps": 25},
         {"file_type": "video/mp4", "width": 1920, "height": 1080, "link": "fhd", "fps": 25},
         {"file_type": "video/mp4", "width": 1280, "height": 720, "link": "hd", "fps": 25},
         {"file_type": "video/mp4", "width": 1080, "height": 1920, "link": "vert", "fps": 25}]},
    {"id": 12, "duration": 200, "url": "x", "user": {}, "video_files": []},
]}


class TestBanco(unittest.TestCase):
    def test_escolher_arquivo_pexels(self):
        fs = PEXELS["videos"][0]["video_files"]
        self.assertEqual(banco.escolher_arquivo_pexels(fs, 1080)["link"], "fhd")
        self.assertEqual(banco.escolher_arquivo_pexels(fs, 720)["link"], "hd")
        self.assertEqual(banco.escolher_arquivo_pexels(fs, 1080, vertical=True)["link"], "vert")
        self.assertIsNone(banco.escolher_arquivo_pexels([], 1080))

    def test_escolher_arquivo_pixabay(self):
        v = {"large": {"url": "", "width": 0, "height": 0}, "medium": {"url": "m", "width": 1920, "height": 1080},
             "small": {"url": "s", "width": 1280, "height": 720}}
        self.assertEqual(banco.escolher_arquivo_pixabay(v, 1080)["url"], "m")
        self.assertEqual(banco.escolher_arquivo_pixabay(v, 720)["url"], "s")
        self.assertIsNone(banco.escolher_arquivo_pixabay(v, 1080, vertical=True))

    def test_pexels_buscar_mapeia_campos(self):
        cfg = PERFIL["estudio"]["midia"]
        with tempfile.TemporaryDirectory() as t, mock.patch.dict(os.environ, {"PEXELS_API_KEY": "k"}), \
                mock.patch("motor.rede.get_json", return_value=PEXELS) as g:
            c = banco.Pexels(cfg, False, Path(t)).buscar("city", 3)
            banco.Pexels(cfg, False, Path(t)).buscar("city", 3)  # 2ª vez vem do cache
        self.assertEqual(g.call_count, 1)
        self.assertEqual(len(c), 1)  # o de 200 s passa do limite de duração
        self.assertEqual(c[0]["id"], "px_11")
        self.assertEqual(c[0]["url"], "fhd")
        self.assertEqual(c[0]["autor"], "Ana")
        self.assertEqual(g.call_args.kwargs["headers"]["Authorization"], "k")

    def test_clipes_necessarios(self):
        cfg = {"clipes_por_take": 0.5, "min_por_paragrafo": 2, "max_por_paragrafo": 6}
        self.assertEqual(banco.clipes_necessarios(3, 5.0, cfg), 2)
        self.assertEqual(banco.clipes_necessarios(20, 5.0, cfg), 2)
        self.assertEqual(banco.clipes_necessarios(40, 4.0, cfg), 5)
        self.assertEqual(banco.clipes_necessarios(400, 4.0, cfg), 6)

    def test_aplicar_fontes_respeita_manual_e_e_idempotente(self):
        rot = ("// cabeçalho\n\n@busca: a\nPrimeiro parágrafo.\n\n@fontes: minha\n@busca: b\nSegundo.\n\n"
               "@busca: c\nTerceiro\ncontinua.\n")
        self.assertEqual(banco.fontes_manuais(rot), {2: True})
        r1 = banco.aplicar_fontes(rot, {1: ["px_1", "px_2"], 2: ["px_3"], 3: ["pb_4"]})
        r2 = banco.aplicar_fontes(r1, {1: ["px_9"], 2: ["px_3"], 3: ["pb_4"]})
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "r.txt"
            p.write_text(r2, encoding="utf-8")
            pars = ler_roteiro(p)
        fontes = [[d["args"] for d in x["diretivas"] if d["nome"] == "fontes"] for x in pars]
        self.assertEqual(fontes, [[["px_9"]], [["minha"]], [["pb_4"]]])
        self.assertEqual(pars[2]["texto"], "Terceiro continua.")
        self.assertEqual(r2.count(banco.MARCA), 2)


class TestBiblioteca(unittest.TestCase):
    """Importação de itens baixados à mão (ex.: Mixkit) com licença por pasta."""

    def _fake_media(self, pasta: Path, nomes):
        for n in nomes:
            (pasta / n).write_bytes(b"x" * 10)

    def test_importar_mixkit_filtra_prefixo_e_grava_licenca(self):
        from motor import biblioteca
        with tempfile.TemporaryDirectory() as t:
            orig, raiz = Path(t) / "Downloads", Path(t) / "fv"
            orig.mkdir()
            self._fake_media(orig, ["mixkit-aerial-city-at-night-4567-hd-ready.mp4", "mixkit-epic-drums-123.mp3",
                                    "mixkit-whoosh-9.wav", "documento-pessoal.mp4"])
            pastas = {"video": raiz / "acervo", "musica": raiz / "trilhas", "efeito": raiz / "efeitos"}
            dur = {"mixkit-epic-drums-123.mp3": 95.0, "mixkit-whoosh-9.wav": 1.2}
            with mock.patch.object(biblioteca, "PASTAS", pastas), \
                    mock.patch.object(biblioteca, "duracao", side_effect=lambda a: dur[Path(a).name]):
                c = biblioteca.importar(str(orig), "mixkit")
                c2 = biblioteca.importar(str(orig), "mixkit")
                biblioteca.importar(str(orig), "mixkit", restrito=True)
            self.assertEqual((c["video"], c["musica"], c["efeito"]), (1, 1, 1))
            self.assertEqual(c2["ja_existia"], 3)
            self.assertFalse((pastas["video"] / "mixkit" / "documento-pessoal.mp4").exists())  # sem o prefixo: fica
            lic = json.loads((pastas["video"] / "mixkit" / "_licenca.json").read_text(encoding="utf-8"))
            self.assertEqual(lic["origem"], "Mixkit")
            self.assertTrue(lic["uso_comercial"])
            restr = json.loads((pastas["video"] / "mixkit-restrito" / "_licenca.json").read_text(encoding="utf-8"))
            self.assertFalse(restr["uso_comercial"])
            self.assertIn("Restricted", restr["licenca"])

    def test_licenca_de_sobe_ate_a_raiz(self):
        with tempfile.TemporaryDirectory() as t:
            raiz = Path(t)
            sub = raiz / "mixkit" / "cidades"
            sub.mkdir(parents=True)
            (raiz / "mixkit" / "_licenca.json").write_text('{"origem": "Mixkit"}', encoding="utf-8")
            self.assertEqual(banco.licenca_de(sub / "a.mp4", [raiz])["origem"], "Mixkit")
            self.assertEqual(banco.licenca_de(raiz / "b.mp4", [raiz]), {})

    def test_bonus_do_nome_descritivo(self):
        arq = Path("mixkit-aerial-view-of-a-city-at-night-4567-hd-ready.mp4")
        self.assertGreater(banco.bonus_nome("aerial view of city skyline at night", arq), 0.03)
        self.assertEqual(banco.bonus_nome("monster truck jumping", arq), 0.0)
        self.assertEqual(banco.bonus_nome("x", Path("px_12345.mp4")), 0.0)

    def test_creditos_agrupam_origens(self):
        meta = {"itens": {"px_1": {"provedor": "pexels", "autor": "Ana"},
                          "ac_a": {"provedor": "acervo", "origem": "Mixkit", "site": "https://mixkit.co"},
                          "ac_b": {"provedor": "acervo"}},
                "trilhas": [{"arquivo": "01_x.mp3", "origem": "Mixkit", "site": "https://mixkit.co"}]}
        cred = banco.creditos(meta, {"px_1", "ac_a", "ac_b"})
        self.assertEqual([(c["tipo"], c["origem"]) for c in cred],
                         [("video", "Mixkit"), ("video", "Pexels"), ("musica", "Mixkit")])
        texto = publicacao.bloco_creditos(cred, publicacao.ROTULOS["pt"])
        self.assertIn("Mixkit (https://mixkit.co) e Pexels (https://www.pexels.com) — autores: Ana.", texto)
        self.assertIn("Música: Mixkit (https://mixkit.co).", texto)
        # formato antigo (só 'provedor') continua aceito
        self.assertIn("Pixabay", publicacao.bloco_creditos([{"provedor": "pixabay"}], publicacao.ROTULOS["pt"]))


class TestThumbnail(unittest.TestCase):
    def test_tokens(self):
        self.assertEqual(thumbnail.tokens("o fim do *ouro*"), [("O", False), ("FIM", False), ("DO", False), ("OURO", True)])
        self.assertEqual(thumbnail.tokens("sem marca nenhuma")[2], ("NENHUMA", True))  # destaca a mais longa

    def test_compor(self):
        from PIL import Image
        img = Image.new("RGB", (1920, 1080), (40, 90, 160))
        out = thumbnail.compor(img, "A CIDADE *NUNCA* DORME", "esquerda", 0, PERFIL["estudio"]["thumbnail"],
                               PERFIL["identidade"])
        self.assertEqual(out.size, (1280, 720))
        out2 = thumbnail.compor(img, "TEXTO", "inferior", 1, PERFIL["estudio"]["thumbnail"], PERFIL["identidade"])
        self.assertEqual(out2.size, (1280, 720))
        # o texto clareia o lado esquerdo e o gradiente escurece o fundo: os pixels mudaram
        self.assertNotEqual(out.getpixel((100, 360)), out.getpixel((1200, 360)))


class TestPublicacao(unittest.TestCase):
    def test_capitulos(self):
        c = publicacao.capitulos([(30, "A"), (35, "curto"), (80, "B"), (295, "fim")], 300, "Intro")
        self.assertEqual([x["titulo"] for x in c], ["Intro", "A", "B"])
        self.assertEqual(c[0]["inicio"], 0.0)
        self.assertEqual(publicacao.capitulos([(30, "A")], 300, "Intro"), [])

    def test_tags_e_hashtags(self):
        tags = [f"tag numero {i}" for i in range(80)]
        lim = publicacao.limitar_tags(tags)
        self.assertLessEqual(publicacao.custo_tags(lim), 500)
        corpo, h = publicacao.separar_hashtags("Texto.\n\n#um #dois\n#tres #quatro")
        self.assertEqual(corpo, "Texto.")
        self.assertEqual(h, ["#um", "#dois", "#tres"])
        corpo, h = publicacao.separar_hashtags("Vídeo pra você! #MonsterTrucks #VeículosGigantes")
        self.assertEqual((corpo, h), ("Vídeo pra você!", ["#MonsterTrucks", "#VeículosGigantes"]))
        self.assertEqual(publicacao.separar_hashtags("Use #fv no meio do texto.")[1], [])
        self.assertEqual(publicacao.hms(3725), "1:02:05")
        self.assertEqual(publicacao.hms(65), "1:05")


class TestPainel(unittest.TestCase):
    def test_intervalo_de_bytes(self):
        from motor.painel import intervalo
        self.assertIsNone(intervalo(None, 1000))
        self.assertEqual(intervalo("bytes=0-99", 1000), (0, 99))
        self.assertEqual(intervalo("bytes=900-", 1000), (900, 999))
        self.assertEqual(intervalo("bytes=-100", 1000), (900, 999))
        self.assertEqual(intervalo("bytes=990-5000", 1000), (990, 999))
        for ruim in ("bytes=1000-", "bytes=50-10", "linhas=0-1", "bytes=-"):
            with self.assertRaises(ValueError):
                intervalo(ruim, 1000)

    def test_caminho_seguro(self):
        from motor.painel import caminho_seguro
        with tempfile.TemporaryDirectory() as t:
            base = Path(t)
            (base / "saida").mkdir()
            self.assertEqual(caminho_seguro(base, "saida/x.mp4"), (base / "saida" / "x.mp4").resolve())
            for ruim in ("../fora.txt", "saida/../../fora.txt", "..%2F..%2Ffora.txt"):
                with self.assertRaises(ErroFluxo):
                    caminho_seguro(base, ruim)

    def test_servidor_exige_token_e_host_local(self):
        import threading
        import urllib.error
        import urllib.request
        from http.server import ThreadingHTTPServer
        from motor import painel
        painel.Painel.fila = mock.Mock(ocupado=lambda: False, trabalhos=[])
        painel.Painel.token = "segredo"
        srv = ThreadingHTTPServer(("127.0.0.1", 0), painel.Painel)
        painel.Painel.porta = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{painel.Painel.porta}"
        try:
            with urllib.request.urlopen(base + "/api/estado") as r:
                self.assertEqual(json.loads(r.read())["ocupado"], False)
            with urllib.request.urlopen(base + "/") as r:
                self.assertIn('content="segredo"', r.read().decode("utf-8"))
            req = urllib.request.Request(base + "/api/acervo/indexar", data=b"{}", method="POST",
                                         headers={"Content-Type": "application/json"})
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req)
            self.assertEqual(ctx.exception.code, 403)  # sem token
            req = urllib.request.Request(base + "/api/estado", headers={"Host": "evil.example:80"})
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req)
            self.assertEqual(ctx.exception.code, 403)  # DNS rebinding
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(base + "/arquivo/..%2F..%2Fperfis/_base.json")
            self.assertIn(ctx.exception.code, (400, 404))
        finally:
            srv.shutdown()
            srv.server_close()

    def test_recarregar_env_respeita_ambiente(self):
        from motor import config
        with tempfile.TemporaryDirectory() as t:
            env = Path(t) / ".env"
            env.write_text("FV_TESTE_A=1\nFV_TESTE_B=2\n", encoding="utf-8")
            with mock.patch.object(config, "ENV", env), \
                    mock.patch.dict(config._estado, {"carregado": False, "do_arquivo": set(), "definidas": set()}), \
                    mock.patch.dict(os.environ, {"FV_TESTE_B": "do_windows"}):
                config.recarregar_env()
                self.assertEqual(os.environ["FV_TESTE_A"], "1")
                self.assertEqual(os.environ["FV_TESTE_B"], "do_windows")  # ambiente vale mais
                env.write_text("FV_TESTE_B=3\n", encoding="utf-8")
                config.recarregar_env()
                self.assertNotIn("FV_TESTE_A", os.environ)  # saiu do arquivo
                self.assertEqual(os.environ["FV_TESTE_B"], "do_windows")


class TestRoteiroDoUsuario(unittest.TestCase):
    def test_paragrafos_do_texto(self):
        t = "// nota\nPrimeiro **parágrafo**\ncontinua.\n\n\n@busca: x\nSegundo.\r\n\r\nTerceiro 🤯 aqui.\n"
        self.assertEqual(roteirista.paragrafos_do_texto(t),
                         ["Primeiro parágrafo continua.", "Segundo.", "Terceiro aqui."])

    def test_texto_do_usuario_prevalece(self):
        llm = {"paragrafos": [{"capitulo": "Abre", "texto": "REESCRITO", "busca": "ship at sea", "busca_alternativa": "ocean"},
                              {"capitulo": "Parte", "texto": "x", "busca": "", "busca_alternativa": "steel hull"}],
               "thumbnail": {"busca": "giant cargo ship"}}
        r = roteirista.mesclar_texto_usuario(llm, ["Um.", "Dois.", "Três."])
        self.assertEqual([p["texto"] for p in r["paragrafos"]], ["Um.", "Dois.", "Três."])
        self.assertEqual(r["paragrafos"][0]["capitulo"], "")
        self.assertEqual(r["paragrafos"][1]["busca"], "steel hull")       # cai na alternativa
        self.assertEqual(r["paragrafos"][2]["busca"], "giant cargo ship")  # LLM devolveu menos parágrafos
        self.assertEqual(roteirista.limpar_busca("Massive ship *floating* on water"), "Massive ship floating on water")


class TestClaudeCode(unittest.TestCase):
    """Roteiro pelo Claude Code instalado (plano do usuário), com o CLI simulado."""

    def _rodar(self, envelope, retorno=0, env_extra=None):
        import subprocess
        saida = mock.Mock(stdout=json.dumps(envelope), stderr="", returncode=retorno)
        env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}
        env.update({"ANTHROPIC_API_KEY": "nao-deve-passar"}, **(env_extra or {}))
        with mock.patch.object(roteirista, "claude_code_cli", return_value=["node", "cli.js"]), \
                mock.patch.object(subprocess, "run", return_value=saida) as run, \
                mock.patch.dict(os.environ, env, clear=True):
            r = roteirista.chamar_llm("sis", "ped", {"type": "object"}, {"esforco": "medium"}, "claude-code")
        return r, run

    def test_argumentos_e_sem_chave_de_api(self):
        r, run = self._rodar({"is_error": False, "structured_output": {"ok": 1}})
        self.assertEqual(r, {"ok": 1})
        args, kw = run.call_args
        cmd = args[0]
        for esperado in ("-p", "--output-format", "json", "--json-schema", "--system-prompt", "--no-session-persistence"):
            self.assertIn(esperado, cmd)
        self.assertNotIn("--tools", cmd)  # o --json-schema precisa da ferramenta interna de resposta
        self.assertIn("Bash", cmd[cmd.index("--disallowedTools"):])
        self.assertTrue(kw["cwd"])  # roda numa pasta vazia
        self.assertEqual(cmd[cmd.index("--effort") + 1], "medium")
        self.assertEqual(kw["input"], "ped")
        self.assertNotIn("ANTHROPIC_API_KEY", kw["env"])  # usa o login do plano, não a API

    def test_json_no_texto_e_erros(self):
        r, _ = self._rodar({"is_error": False, "result": 'Aqui está:\n{"a": [1, 2]}\n'})
        self.assertEqual(r, {"a": [1, 2]})
        with self.assertRaises(ErroFluxo) as ctx:
            self._rodar({"is_error": True, "result": "Claude usage limit reached"}, 1)
        self.assertIn("limite do plano", str(ctx.exception))
        with self.assertRaises(ErroFluxo):
            self._rodar({"is_error": False, "result": "sem json"})

    def test_nao_roda_aninhado_e_auto_escolhe_o_plano(self):
        with self.assertRaises(ErroFluxo) as ctx:
            self._rodar({"structured_output": {}}, env_extra={"CLAUDECODE": "1"})
        self.assertIn("Estudio.cmd", str(ctx.exception))
        env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "ANTHROPIC_API_KEY")}
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(roteirista, "chave", return_value=None), \
                mock.patch.object(roteirista, "claude_code_cli", return_value=["node", "cli.js"]):
            self.assertEqual(roteirista.provedor_disponivel({"provedor": "auto"}), "claude-code")
            with mock.patch.dict(os.environ, {"CLAUDECODE": "1"}), \
                    mock.patch.object(roteirista, "ollama_modelos", return_value=["gemma3:4b"]):
                self.assertEqual(roteirista.provedor_disponivel({"provedor": "auto"}), "ollama")


class TestPainelPendencias(unittest.TestCase):
    """Importar narração pelo painel e trocar take com render na sequência."""

    def setUp(self):
        import threading
        from http.server import ThreadingHTTPServer
        from motor import painel
        self.tmp = tempfile.TemporaryDirectory()
        self.eps = Path(self.tmp.name)
        (self.eps / "ep1" / "trabalho").mkdir(parents=True)
        (self.eps / "ep1" / "episodio.json").write_text('{"perfil": "documentario-en"}', encoding="utf-8")
        self.fila = mock.Mock()
        self.fila.adicionar.side_effect = lambda tipo, args, *a, **k: {"id": tipo, "tipo": tipo, "args": args}
        self.fila.ativo_do_episodio.return_value = None
        self.fila.lock = threading.RLock()
        self.fila.resumo.side_effect = lambda t: t
        self.patch = mock.patch.object(painel, "EPISODIOS", self.eps)
        self.patch.start()
        painel.Painel.fila, painel.Painel.token = self.fila, "tk"
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), painel.Painel)
        painel.Painel.porta = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{painel.Painel.porta}"

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.patch.stop()
        self.tmp.cleanup()

    def _post(self, caminho, corpo: bytes, tipo: str):
        import urllib.request
        req = urllib.request.Request(self.base + caminho, data=corpo, method="POST",
                                     headers={"Content-Type": tipo, "X-FV-Token": "tk"})
        with urllib.request.urlopen(req) as r:
            return json.loads(r.read())

    def test_importar_narracao(self):
        import io
        import urllib.error
        import wave
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(2); w.setsampwidth(2); w.setframerate(22050); w.writeframes(b"\x00\x00" * 2 * 22050)
        (self.eps / "ep1" / "trabalho" / "narracao.json").write_text("{}", encoding="utf-8")
        r = self._post("/api/episodio/ep1/narracao-arquivo", buf.getvalue(), "audio/wav")
        self.assertAlmostEqual(r["duracao_s"], 1.0, delta=0.05)
        with wave.open(str(self.eps / "ep1" / "narracao.wav")) as w:
            self.assertEqual((w.getnchannels(), w.getframerate()), (1, 48000))
        self.assertFalse((self.eps / "ep1" / "trabalho" / "narracao.json").exists())  # agora é áudio seu
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._post("/api/episodio/ep1/narracao-arquivo", b"texto", "text/plain")
        self.assertEqual(ctx.exception.code, 400)

    def test_trocar_take_enfileira_render(self):
        with mock.patch("motor.painel.studio_post", return_value={"comando": ["trocar", "ep1", "v003", "--candidato", "1"]}):
            r = self._post("/api/studio/midia", json.dumps({"episodio": "ep1", "acao": "trocar"}).encode(), "application/json")
        self.assertEqual(r["trabalho"]["args"][0], "trocar")
        self.assertEqual(r["render"]["args"], ["produzir", "ep1", "--de", "render"])
        self.assertEqual(self.fila.adicionar.call_args.kwargs["depende_de"], r["trabalho"]["id"])

    def test_acompanhamento_mostra_capa_escolhida(self):
        from motor.painel import acompanhar

        saida = self.eps / "ep1" / "saida"
        saida.mkdir()
        for nome in ("thumbnail_1.jpg", "thumbnail_2.jpg"):
            (saida / nome).touch()
        (saida / "publicacao.json").write_text('{"thumbnail": "thumbnail_2.jpg"}', encoding="utf-8")
        self.fila.ultimo_do_episodio.return_value = None
        self.assertEqual(acompanhar("ep1", self.fila)["thumbnail"], "/arquivo/ep1/saida/thumbnail_2.jpg")

    def test_producao_pelo_painel_passando_gpt_estilo_e_revisao(self):
        dados = {"canal": "estudio-teste", "tema": "Como funciona uma lente?", "nome": "lente",
                 "llm": "codex", "estilo": "explicador-visual", "voz": "piper", "revisar_abertura": True}
        resultado = self._post("/api/produzir", json.dumps(dados).encode(), "application/json")
        args = resultado["args"]
        self.assertEqual(resultado["episodio"], "lente")
        self.assertEqual(args[args.index("--llm") + 1], "codex")
        self.assertEqual(args[args.index("--estilo") + 1], "explicador-visual")
        self.assertEqual(args[args.index("--ate") + 1], "timeline")
        self.assertIn("--revisar-abertura", args)


class TestCanalVisual(unittest.TestCase):
    def test_iniciais_e_monograma(self):
        from motor import canal_visual
        self.assertEqual(canal_visual.iniciais("estudio-teste"), "ET")
        self.assertEqual(canal_visual.iniciais("Código Eterno"), "CE")
        self.assertEqual(canal_visual.iniciais("História do Brasil"), "HB")  # ignora "do"
        img = canal_visual.monograma("Código Eterno", (200, 160, 60))
        self.assertEqual(img.size, (512, 512))

    def test_nota_rejeita_degrade_e_prefere_detalhe(self):
        import numpy as np
        from PIL import Image
        from motor import canal_visual
        x = np.linspace(0, 255, 640)
        degrade = Image.fromarray(np.stack([np.tile(x, (360, 1))] * 3, -1).astype("uint8"))
        rng = np.random.default_rng(1)
        detalhe = Image.fromarray((rng.random((360, 640, 3)) * 255).astype("uint8"))
        self.assertLess(canal_visual._nota(degrade), 0.05)
        self.assertGreater(canal_visual._nota(detalhe), canal_visual._nota(degrade) * 10)

    def test_upload_recorta_e_grava(self):
        import io
        from PIL import Image
        from motor import canal_visual
        buf = io.BytesIO()
        Image.new("RGB", (1000, 1000), (10, 120, 200)).save(buf, "PNG")
        with tempfile.TemporaryDirectory() as t, mock.patch.object(canal_visual, "PASTA", Path(t)), \
                mock.patch("motor.studio_os.post") as post:
            url = canal_visual.salvar_upload("estudio-teste", "capa", buf.getvalue())
            self.assertEqual(Image.open(Path(t) / "canal-estudio-teste-capa.jpg").size, (1280, 440))
            with self.assertRaises(ErroFluxo):
                canal_visual.salvar_upload("estudio-teste", "capa", b"nao e imagem")
            with self.assertRaises(ErroFluxo):
                canal_visual.salvar_upload("../fora", "capa", buf.getvalue())
        self.assertEqual(url, "/estatico/canal-estudio-teste-capa.jpg")
        self.assertEqual(post.call_args[0][1]["capa_url"], url)


if __name__ == "__main__":
    unittest.main()
