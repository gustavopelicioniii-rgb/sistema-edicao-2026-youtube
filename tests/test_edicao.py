"""Testes da Story 2.5 com timeline e arquivos em diretórios temporários."""
import http.client
import io
import shutil
import subprocess
import json
import struct
import tempfile
import threading
import unittest
import wave
from contextlib import redirect_stdout
from copy import deepcopy
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import Mock, patch

from motor import edicao, painel, render
from motor.episodio import Episodio
from motor.util import ErroFluxo, ffprobe


class TestEdicao(unittest.TestCase):
    def setUp(self):
        self.raiz = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.ep = Episodio(self.raiz / "demo")
        self.ep.garantir_pastas()
        self.enterContext(patch.object(edicao, "EPISODIOS", self.raiz))
        self.json("episodio.json", {"titulo": "Linha do tempo", "perfil": "estudio-teste"})
        self.ep.roteiro.write_text("Primeiro parágrafo.\n\nSegundo parágrafo.\n", encoding="utf-8")
        self.fontes = {}
        for fid in ("a", "b", "ia_x"):
            arquivo = Path("fontes") / f"{fid}.mp4"
            (self.ep.pasta / arquivo).write_bytes(b"mp4-fixture")
            self.fontes[fid] = {"caminho": arquivo.as_posix(), "duracao": 10, "origem": "local"}
        self.json("trabalho/fontes.json", self.fontes)
        self.timeline = {"fps": 30, "duracao": 6, "perfil": "estudio-teste",
                         "narracao": {"arquivo": "narracao.wav", "inicio": 0.2},
                         "trilha": [{"inicio": 0, "fim": 6, "arquivo": "musicas/faixa.wav", "volume_db": -20}],
                         "legendas": {"ativas": True}, "mistura": {"alvo_imagens_pct": 30},
                         "video": [
                             {"id": "v001", "tipo": "clipe", "inicio": 0, "fim": 2, "entrada": 1, "saida": 3, "fonte": "a",
                              "paragrafo": 1, "revisar": True, "enquadramento": {"origem": "auto"},
                              "candidatos": [{"fonte": "b", "entrada": 3, "score": 0.8}]},
                             {"id": "v002", "tipo": "clipe", "inicio": 2, "fim": 4, "entrada": 0, "saida": 2, "fonte": "b",
                              "paragrafo": 1, "enquadramento": {"origem": "manual"}},
                             {"id": "v003", "tipo": "clipe", "inicio": 4, "fim": 6, "entrada": 0, "saida": 2, "fonte": "ia_x",
                              "paragrafo": 2}
                         ], "para_revisar": ["v001"]}
        self.json("timeline.json", self.timeline)
        self.json("trabalho/narracao.json", {"paragrafos": [{"i": 1, "inicio": 0, "fim": 4}]})
        self.json("trabalho/transcricao.json", {"palavras": [{"p": "Primeiro", "inicio": 0.4, "fim": 0.6}]})
        self.json("trabalho/midia.json", {"itens": {"a": {"licenca": "Acervo próprio", "busca": "uma praia"},
                                                    "ia_x": {"gerada_por_ia": True}}})
        self.json("trabalho/planos.json", [{"fonte": "a", "plano": 0, "inicio": 0, "fim": 1},
                                          {"fonte": "a", "plano": 1, "inicio": 1, "fim": 3}])
        quadros = self.ep.trabalho / "analise/quadros/a"
        quadros.mkdir(parents=True)
        for indice in ("0000", "0001"):
            (quadros / f"{indice}.jpg").touch()
        with wave.open(str(self.ep.narracao), "wb") as wav:
            wav.setparams((1, 2, 8000, 0, "NONE", "PCM"))
            wav.writeframes(struct.pack("<h", 1000) * 46000)

    def json(self, relativo, dados):
        (self.ep.pasta / relativo).write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")

    def request_data(self, alteracoes, versao=None):
        return {"base": edicao.get("demo")["base"], "versao_rascunho": versao, "alteracoes": alteracoes}

    def test_get_reutiliza_quadros_expoe_licenca_e_cacheia_onda(self):
        dados = edicao.get("demo")
        self.assertTrue(dados["miniaturas"]["v001"]["take"].endswith("0001.jpg"))
        self.assertEqual(dados["fontes"]["a"]["licenca"], "Acervo próprio")
        self.assertEqual(dados["fontes"]["ia_x"]["imagem"], "ia")
        self.assertNotIn("caminho", dados["fontes"]["a"])
        self.assertEqual(dados["paragrafos"][0]["texto"], "Primeiro parágrafo.")
        self.assertEqual(dados["palavras"][0]["inicio"], 0.6)
        self.assertTrue(dados["onda"]["pontos"])
        self.assertTrue((self.ep.trabalho / "timeline_onda.json").is_file())
        with patch.object(edicao.wave, "open", side_effect=AssertionError("decodificou de novo")):
            self.assertEqual(edicao.get("demo")["onda"], dados["onda"])

    def test_previa_congela_rascunho_e_separa_a_saida_do_render_final(self):
        original = self.ep.timeline.read_bytes()
        alteracoes = {"v001": {"fonte": "b", "entrada": 3}}
        dados = {**self.request_data(alteracoes), "segundos": 30}
        fila = Mock(return_value={"id": "amostra"})
        previa = edicao.enfileirar_previa("demo", dados, fila)
        args = fila.call_args.args[0]
        self.assertEqual(args[:3], ["previa", "demo", "--snapshot"])
        entrada, saida = edicao._arquivos_previa(self.ep, args[3])
        self.assertEqual(previa["duracao_s"], 6)
        self.assertEqual(previa["url"], f"/arquivo/demo/trabalho/previas/{args[3]}.mp4")
        with patch.object(render, "render", return_value=saida) as renderizar:
            self.assertEqual(edicao.renderizar_previa(self.ep, snapshot=args[3]), saida)
        self.assertEqual(renderizar.call_args.kwargs["timeline"]["video"][0]["fonte"], "b")
        self.assertEqual(renderizar.call_args.kwargs["ate"], 30)
        self.assertFalse(entrada.exists())
        self.assertEqual(self.ep.timeline.read_bytes(), original)
        self.assertIsNone(edicao.get("demo")["rascunho"])
        self.assertFalse(list(self.ep.saida.glob("*.mp4")))

    def test_comparacao_renderiza_mesmo_intervalo_com_as_duas_edicoes(self):
        original = self.ep.timeline.read_bytes()
        dados = {**self.request_data({"v001":{"fonte":"b","entrada":3}}),
                 "inicio":1.2, "fim":4.8, "comparar":True}
        fila = Mock(return_value={"id":"comparacao"})
        previa = edicao.enfileirar_previa("demo", dados, fila)
        ident = fila.call_args.args[0][3]
        self.assertTrue(previa["url_original"].endswith(f"{ident}-A.mp4"))
        self.assertEqual(previa["duracao_s"], 3.6)

        def renderizar(ep, **kwargs):
            arquivo = kwargs["destino_previa"]
            arquivo.touch()
            return arquivo

        with patch.object(render, "render", side_effect=renderizar) as render_mock:
            edicao.renderizar_previa(self.ep, snapshot=ident)
        a, b = [chamada.kwargs for chamada in render_mock.call_args_list]
        self.assertEqual((a["inicio"],a["ate"]), (1.2,4.8))
        self.assertEqual((b["inicio"],b["ate"]), (1.2,4.8))
        self.assertEqual([a["timeline"]["video"][0]["fonte"],b["timeline"]["video"][0]["fonte"]], ["a","b"])
        self.assertEqual(edicao.get("demo")["previa"]["url_original"], previa["url_original"])
        self.assertEqual(self.ep.timeline.read_bytes(), original)

    def test_intervalos_invalidos_e_abertura_curta(self):
        for valores in ({"inicio":1}, {"inicio":2,"fim":1}, {"inicio":0,"fim":9},
                        {"inicio":1,"fim":1.001}, {"inicio":True,"fim":4}):
            with self.subTest(valores=valores), self.assertRaises(ErroFluxo):
                edicao._intervalo_previa(self.timeline,valores)
        self.assertEqual(edicao._intervalo_previa(self.timeline,{"segundos":30}), (0,30,6))

    def test_diagrama_substitui_cartao_apenas_no_rascunho(self):
        timeline = deepcopy(self.timeline)
        timeline["video"][0].update(tipo="motion", template="CartaoTitulo", midias={},
                                    props={"principal":"Flutuação"})
        props = {"titulo":"Por que flutua?", "empuxo":"Empuxo", "peso":"Peso"}
        alterada = edicao._alterar(timeline, {"v001":{"diagrama":props}})
        self.assertEqual(alterada["video"][0]["habilidade"], "empuxo")
        self.assertEqual(alterada["video"][0]["props"], props)
        self.assertEqual(alterada["video"][1:], timeline["video"][1:])
        self.assertEqual(timeline["video"][0]["template"], "CartaoTitulo")
        with self.assertRaises(ErroFluxo):
            edicao._alterar(self.timeline, {"v002":{"diagrama":props}})
        with self.assertRaises(ErroFluxo):
            edicao._alterar(timeline, {"v001":{"diagrama":{**props,"empuxo":"x"*19}}})

    def test_aprovar_travar_salvar_e_destravar_sem_renderizar_ou_alterar_vizinhas(self):
        from motor.montagem import gravar_timeline

        base = edicao.get("demo")["base"]
        selecao = {"id": "v002", "acao": "aprovar"}
        rascunho = edicao.salvar_rascunho("demo", {"base": base, "versao_rascunho": None,
                                                  "revisao_cena": selecao})["rascunho"]
        versao = rascunho["versao"]
        with self.assertRaisesRegex(ErroFluxo, "outra aba"):
            edicao.salvar_rascunho("demo", self.request_data({"v002": {"entrada": 1}}))
        with self.assertRaisesRegex(ErroFluxo, "v002 travada"):
            edicao.salvar_rascunho("demo", self.request_data({"v002": {"entrada": 1}}, versao))
        with self.assertRaisesRegex(ErroFluxo, "divisa"):
            edicao.salvar_rascunho("demo", self.request_data({"v001": {"fim": 1.8}}, versao))
        fila = Mock()
        salvo = edicao.aplicar("demo", {"base": base, "versao_rascunho": versao}, fila)
        self.assertIsNone(salvo["trabalho"])
        fila.assert_not_called()
        self.assertTrue(salvo["video"][1]["aprovada"])
        self.assertEqual(salvo["video"][0], self.timeline["video"][0])
        self.assertEqual(salvo["video"][2], self.timeline["video"][2])
        nova = deepcopy(self.timeline)
        nova["video"][1]["entrada"] = 1
        with self.assertRaisesRegex(ErroFluxo, "v002 travada"):
            gravar_timeline(self.ep, nova, True)
        rascunho = edicao.salvar_rascunho("demo", {"base": salvo["base"], "versao_rascunho": None,
                   "revisao_cena": {"id": "v002", "acao": "destravar"}})["rascunho"]
        edicao.salvar_rascunho("demo", self.request_data({"v002": {"entrada": 1}}, rascunho["versao"]))

    def test_substitui_motion_automatico_preservando_intervalo_e_outros_takes(self):
        timeline = deepcopy(self.timeline)
        timeline["video"][0] = {"id": "v001", "tipo": "motion", "inicio": 0, "fim": 2,
                                "paragrafo": 1, "direcao_visual": {"ancora_s": 1},
                                "template": "Habilidade", "midias": {}, "props": {"valor": 15}}
        dados = {"v001": {"substituir_motion": True, "fonte": "b", "entrada": 1.2, "revisar": False}}
        alterada = edicao._alterar(timeline, dados)
        cena = alterada["video"][0]
        self.assertEqual((cena["tipo"], cena["fonte"], cena["inicio"], cena["fim"], cena["saida"]),
                         ("clipe", "b", 0, 2, 3.2))
        self.assertNotIn("props", cena)
        self.assertEqual(alterada["video"][1:], timeline["video"][1:])
        with self.assertRaises(ErroFluxo):
            edicao._alterar(self.timeline, dados)

    def test_previa_recusa_duracao_invalida_e_timeline_antiga(self):
        fila = Mock()
        dados = self.request_data({})
        with self.assertRaisesRegex(ErroFluxo, "30 ou 60"):
            edicao.enfileirar_previa("demo", {**dados, "segundos": 90}, fila)
        with self.assertRaisesRegex(ErroFluxo, "timeline mudou"):
            edicao.enfileirar_previa("demo", {**dados, "base": "antiga", "segundos": 60}, fila)
        fila.assert_not_called()

    def test_aplica_rascunho_preserva_audio_e_enfileira_apenas_a_partir_do_render(self):
        antigo = self.ep.timeline.read_bytes()
        mudancas = {"v001": {"fim": 2.4, "fonte": "b", "entrada": 3, "revisar": False},
                    "v002": {"inicio": 2.4, "entrada": 0.2}}
        dados = self.request_data(mudancas)
        salvo = edicao.salvar_rascunho("demo", dados)["rascunho"]
        self.assertEqual(edicao.get("demo")["rascunho"]["alteracoes"], mudancas)
        self.assertEqual(self.ep.timeline.read_bytes(), antigo)

        def enfileirar(args):
            self.assertEqual(args, ["produzir", "demo", "--de", "render"])
            self.assertEqual(json.loads(self.ep.timeline.read_bytes())["video"][0]["fonte"], "b")
            return {"id": "tarefa"}

        result = edicao.aplicar("demo", {"base": salvo["base"], "versao_rascunho": salvo["versao"]}, enfileirar)
        self.assertEqual(result["alterados"], ["v001", "v002"])
        self.assertEqual(result["trabalho"], {"id": "tarefa"})
        self.assertEqual((self.ep.trabalho / edicao.ANTERIOR).read_bytes(), antigo)
        self.assertIsNone(edicao.get("demo")["rascunho"])
        novo = json.loads(self.ep.timeline.read_bytes())
        for campo in ("duracao", "trilha", "narracao", "legendas"):
            self.assertEqual(novo[campo], self.timeline[campo])
        self.assertEqual(novo["video"][0]["saida"], 5.4)
        self.assertEqual(novo["video"][0]["confianca"], 0.8)
        self.assertNotIn("enquadramento", novo["video"][0])
        self.assertEqual(novo["video"][1]["enquadramento"], {"origem": "manual"})
        self.assertEqual(novo["video"][2], self.timeline["video"][2])
        self.assertEqual(novo["para_revisar"], [])

    def test_recusa_erros_sem_gravar_timeline_nem_enfileirar(self):
        antigo = self.ep.timeline.read_bytes()
        fila = Mock()
        for mudancas, mensagem in [
            ({"v001": {"fim": 1.8}}, "buraco"),
            ({"v001": {"fim": 2.1}}, "sobreposição"),
            ({"v001": {"entrada": 9}}, "além da fonte"),
            ({"v001": {"fonte": "inexistente"}}, "Fonte não registrada"),
            ({"v003": {"fim": 6.1}}, "duração da timeline"),
            ({"v003": {"fim": 5.8}}, "preservar a narração"),
            ({"v001": {"entrada": True}}, "tempo inválido"),
            ({"v001": {"entrada": float("nan")}}, "tempo inválido"),
            ({"v001": {"movimento": "efeito-inventado"}}, "movimento inválido"),
            ({"v001": {"saida": 4}}, "Alteração inválida"),
        ]:
            with self.subTest(mudancas=mudancas), self.assertRaisesRegex(ErroFluxo, mensagem):
                edicao.aplicar("demo", self.request_data(mudancas), fila)
        self.assertEqual(self.ep.timeline.read_bytes(), antigo)
        fila.assert_not_called()

    def test_fila_recusa_e_arquivo_anterior_e_rascunho_sao_preservados(self):
        antigo = self.ep.timeline.read_bytes()
        anterior = self.ep.trabalho / edicao.ANTERIOR
        anterior.write_bytes(b"historico")
        mudancas = {"v001": {"movimento": "zoom_in"}}
        fila = Mock(side_effect=ErroFluxo("já tem uma tarefa ativa"))
        with self.assertRaisesRegex(ErroFluxo, "tarefa ativa"):
            edicao.aplicar("demo", self.request_data(mudancas), fila)
        self.assertEqual(self.ep.timeline.read_bytes(), antigo)
        self.assertEqual(anterior.read_bytes(), b"historico")
        self.assertEqual(edicao.get("demo")["rascunho"]["alteracoes"], mudancas)

    def test_conflito_com_aba_ou_edicao_manual(self):
        dados = self.request_data({"v001": {"entrada": 0}})
        primeira = edicao.salvar_rascunho("demo", dados)["rascunho"]
        with self.assertRaisesRegex(ErroFluxo, "outra aba"):
            edicao.salvar_rascunho("demo", dados)
        self.timeline["audio_fontes"] = {"volume_db": -8}
        self.json("timeline.json", self.timeline)
        with self.assertRaisesRegex(ErroFluxo, "timeline mudou"):
            edicao.aplicar("demo", dados, Mock())
        atual = edicao.get("demo")
        self.assertTrue(atual["rascunho"]["conflito"])
        edicao.salvar_rascunho("demo", {"base": atual["base"], "versao_rascunho": primeira["versao"], "alteracoes": {}})
        self.assertIsNone(edicao.get("demo")["rascunho"])

    def test_atinge_limite_da_fonte_com_velocidade_e_protege_sincronismo(self):
        auto = deepcopy(self.timeline)
        auto["video"][0]["velocidade"] = 2
        self.json("timeline.json", auto)
        with self.assertRaisesRegex(ErroFluxo, "além da fonte"):
            edicao.aplicar("demo", self.request_data({"v001": {"entrada": 7}}), Mock())
        auto["sincronizado"] = {"fonte": "a"}
        self.json("timeline.json", auto)
        with self.assertRaisesRegex(ErroFluxo, "acompanhar a fala"):
            edicao.aplicar("demo", self.request_data({"v001": {"fonte": "b", "entrada": 0}}), Mock())

    def test_fonte_externa_so_por_id_registrado_e_tipo_de_midia(self):
        externa = self.raiz / "externa.mp4"
        externa.touch()
        self.fontes["externa"] = {"caminho": str(externa), "duracao": 1}
        self.fontes["intrusa"] = {"caminho": "../externa.mp4", "duracao": 1}
        self.fontes["texto"] = {"caminho": str(self.ep.roteiro), "duracao": 1}
        self.json("trabalho/fontes.json", self.fontes)
        self.assertEqual(edicao.arquivo_fonte("demo", "externa"), externa)
        for fid in ("../externa.mp4", "intrusa", "texto"):
            with self.subTest(fid=fid), self.assertRaises(ErroFluxo):
                edicao.arquivo_fonte("demo", fid)
        with self.assertRaisesRegex(ErroFluxo, "Episódio inválido"):
            edicao.get("../demo")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg e FFprobe são necessários")
    def test_render_real_reutiliza_o_cache_do_take_que_nao_mudou(self):
        for fid, cor in (("a", "red"), ("b", "blue"), ("ia_x", "green")):
            caminho = self.ep.pasta / self.fontes[fid]["caminho"]
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color={cor}:s=160x90:r=30",
                            "-t", "10", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(caminho)], check=True)
            self.fontes[fid]["caminho"] = str(caminho)
        self.json("trabalho/fontes.json", self.fontes)
        self.timeline["trilha"] = []
        self.timeline["legendas"]["ativas"] = False
        self.json("timeline.json", self.timeline)
        with patch.dict(render.FORMATOS, {"horizontal": (160, 90)}), redirect_stdout(io.StringIO()):
            video = render.render(self.ep, formato="horizontal")
        antes = video.read_bytes()
        mudancas = {"v001": {"fim": 2.25, "fonte": "b", "entrada": 2}, "v002": {"inicio": 2.25, "entrada": 0.1}}
        edicao.aplicar("demo", self.request_data(mudancas), lambda args: {"args": args})
        log = io.StringIO()
        with patch.dict(render.FORMATOS, {"horizontal": (160, 90)}), redirect_stdout(log):
            video = render.render(self.ep, formato="horizontal")
        self.assertNotEqual(antes, video.read_bytes())
        self.assertAlmostEqual(float(ffprobe(video)["format"]["duration"]), 6, places=2)
        self.assertIn("v003 recuperado do cache", log.getvalue())
        self.assertNotIn("v001 recuperado do cache", log.getvalue())
        self.assertNotIn("v002 recuperado do cache", log.getvalue())

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg e FFprobe são necessários")
    def test_previa_recorta_takes_com_faixas_de_cor_diferentes_e_mantem_sincronia(self):
        fontes = {}
        for fid, cor, faixa in (("a", "red", "full"), ("b", "blue", "limited")):
            caminho = self.ep.pasta / self.fontes[fid]["caminho"]
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color={cor}:s=320x180:r=30",
                            "-t", "2", "-vf", f"setparams=range={faixa}", *render.CODEC_SEG, str(caminho)], check=True)
            fontes[fid] = caminho
        faixas_de_cor = [ffprobe(caminho)["streams"][0].get("color_range", "tv") for caminho in fontes.values()]
        self.assertEqual(faixas_de_cor, ["pc", "tv"])
        fontes["ia_x"] = fontes["a"]
        musica = self.ep.pasta / self.timeline["trilha"][0]["arquivo"]
        musica.parent.mkdir(exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
                        str(musica)], check=True)
        self.timeline["trilha"][0].update(inicio=2, fim=5, fade_s=0)
        self.json("trabalho/transcricao.json", {"palavras": [{"p": "Primeiro", "inicio": 2.3, "fim": 3.3}]})
        destino = self.ep.trabalho / "trecho.mp4"
        with (patch.dict(render.FORMATOS, {"horizontal": (320, 180)}),
              patch.object(render, "_seg_clipe", side_effect=lambda ep, item, *args: fontes[item["fonte"]]),
              redirect_stdout(io.StringIO())):
            video = render.render(self.ep, formato="horizontal", inicio=1.1, ate=5.1,
                                  timeline=self.timeline, destino_previa=destino)
        faixas = {s["codec_type"]: float(s["duration"]) for s in ffprobe(video)["streams"]}
        self.assertAlmostEqual(faixas["video"], 4, delta=1 / 30)
        self.assertAlmostEqual(faixas["audio"], 4, delta=1 / 30)

        def pico_em(segundo):
            pcm = subprocess.check_output(["ffmpeg", "-v", "error", "-ss", str(segundo), "-i", str(video),
                                           "-t", "0.1", "-vn", "-ac", "1", "-f", "s16le", "-"])
            return max(abs(amostra) for amostra, in struct.iter_unpack("<h", pcm))

        self.assertGreater(pico_em(1.25), pico_em(0.25) + 200)

    def test_get_head_post_e_validacao_http(self):
        class Fila:
            lock = threading.RLock()

            def ativo_do_episodio(self, nome):
                return None

            def adicionar(self, tipo, args, titulo, nome):
                return {"id": "teste", "status": "na_fila", "args": args}

            def resumo(self, tarefa):
                return tarefa

        class Handler(painel.Painel):
            token = "edicao-teste"
            fila = Fila()

        self.enterContext(patch.object(painel, "EPISODIOS", self.raiz))
        servidor = self.enterContext(ThreadingHTTPServer(("127.0.0.1", 0), Handler))
        Handler.porta = servidor.server_port
        tarefa = threading.Thread(target=servidor.serve_forever, daemon=True)
        tarefa.start()
        self.addCleanup(tarefa.join)
        self.addCleanup(servidor.shutdown)

        def req(metodo, rota, dados=None):
            conn = http.client.HTTPConnection("127.0.0.1", servidor.server_port, timeout=5)
            try:
                conn.request(metodo, "/api/edicao/demo" + rota, json.dumps(dados) if dados is not None else None,
                             {"Content-Type": "application/json", "X-FV-Token": Handler.token})
                resposta = conn.getresponse()
                return resposta.status, resposta.read()
            finally:
                conn.close()

        status, corpo = req("GET", "")
        self.assertEqual(status, 200)
        base = json.loads(corpo)["base"]
        self.assertEqual(req("HEAD", "/fonte/a"), (200, b""))
        dados = {"base": base, "versao_rascunho": None, "alteracoes": {"v001": {"entrada": 9}}}
        self.assertEqual(req("POST", "/aplicar", dados)[0], 400)
        dados["alteracoes"]["v001"]["entrada"] = 3
        status, salvo = req("POST", "/rascunho", dados)
        self.assertEqual(status, 200)
        dados["versao_rascunho"] = json.loads(salvo)["rascunho"]["versao"]
        status, resultado = req("POST", "/aplicar", dados)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(resultado)["trabalho"]["args"], ["produzir", "demo", "--de", "render"])


if __name__ == "__main__":
    unittest.main()
