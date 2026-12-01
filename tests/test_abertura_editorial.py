import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from motor import abertura_editorial as abertura, estudio
from motor.episodio import Episodio
from motor.util import ErroFluxo, gravar_json


class TestAberturaEditorial(unittest.TestCase):
    def setUp(self):
        self.ep = Episodio(Path(self.enterContext(tempfile.TemporaryDirectory())) / "piloto")
        self.ep.garantir_pastas()
        gravar_json(self.ep.pasta / "episodio.json", {"perfil": "estudio-teste", "titulo": "A luz e o ar"})
        gravar_json(self.ep.pasta / "roteiro.json", {"titulos": ["Luz e ar", "Por que o céu muda?"],
                                                   "paragrafos": [{"texto": "Veja a luz se espalhar."}]})
        self.timeline = {"duracao": 32, "fps": 30, "perfil": "estudio-teste", "narracao": {"arquivo": "narracao.wav"},
                         "video": [{"id": "m001", "tipo": "motion", "template": "CartaoTitulo",
                                    "inicio": 0, "fim": 32, "props": {"principal": "Luz e ar"}}], "para_revisar": []}
        gravar_json(self.ep.timeline, self.timeline)
        gravar_json(self.ep.trabalho / "fontes.json", {})
        self.ep.narracao.write_bytes(b"audio original")
        self.enterContext(patch.object(estudio, "abrir_ou_criar", return_value=self.ep))

        def video(_, *, destino_previa, **opcoes):
            self.assertEqual(opcoes["ate"], 20)
            destino_previa.write_bytes(b"video da abertura")
            return destino_previa

        def capas(_, *, pasta_saida, usar_ia, previa):
            self.assertFalse(usar_ia)
            self.assertEqual(previa[1], 20)
            capas = [pasta_saida / "thumbnail_1.jpg", pasta_saida / "thumbnail_2.jpg"]
            for i, capa in enumerate(capas):
                capa.write_bytes(f"capa {i}".encode())
            (pasta_saida / "thumbnails.jpg").write_bytes(b"folha")
            (pasta_saida / "thumbnails.json").write_text("[]", encoding="utf-8")
            return capas

        self.previa = self.enterContext(patch("motor.render.render", side_effect=video))
        self.capas = self.enterContext(patch("motor.thumbnail.gerar", side_effect=capas))

    def dados_escolha(self, estado):
        return {"versao": estado["versao"], "titulo": "Por que o céu muda?", "capa": "thumbnail_2.jpg"}

    def test_pausa_na_timeline_e_bloqueia_exportacao_ate_aprovacao(self):
        with patch.object(estudio, "_executar", return_value={}) as etapas:
            dados = estudio.produzir("piloto", revisar_abertura=True)
            self.assertEqual([c.args[1] for c in etapas.call_args_list], list(estudio.ETAPAS[:5]))
            self.assertEqual(dados["abertura"]["estado"], "pronta")
            self.assertEqual(dados["abertura"]["gancho"], "Veja a luz se espalhar.")
            self.assertEqual(list(self.ep.saida.iterdir()), [])
            with self.assertRaisesRegex(ErroFluxo, "Aprove"):
                estudio.produzir("piloto", de="render")
            r = abertura.aprovar(self.ep, self.dados_escolha(dados["abertura"]), lambda: {"id": "trabalho"})
            self.assertEqual(r["trabalho"]["id"], "trabalho")
            etapas.reset_mock()
            estudio.produzir("piloto", de="render", ate="publicacao")
            self.assertEqual([c.args[1] for c in etapas.call_args_list], ["render", "thumbnail", "publicacao"])
            self.assertEqual(etapas.call_args.args[-1]["escolha"], r["escolha"])

    def test_reusa_previa_integral_preserva_selecao_e_rejeita_versao_antiga(self):
        abertura.ativar(self.ep)
        primeira = abertura.preparar(self.ep)
        self.assertEqual(abertura.preparar(self.ep)["versao"], primeira["versao"])
        self.previa.assert_called_once()
        aprovacao = abertura.aprovar(self.ep, self.dados_escolha(primeira))
        trecho_fora = {"id": "m002", "tipo": "motion", "template": "CartaoTitulo", "inicio": 32, "fim": 40}
        gravar_json(self.ep.timeline, {**self.timeline, "duracao": 40, "para_revisar": ["m001"],
                                     "video": [*self.timeline["video"], trecho_fora]})
        self.assertEqual(abertura.estado(self.ep)["estado"], "aprovada")
        capas_ordenadas = [str(self.ep.saida / nome) for nome in ("thumbnail_2.jpg", "thumbnail_1.jpg")]
        resultado = {}
        with patch("motor.publicacao.gerar", return_value={"titulo": "selecionado", "avisos": [],
                   "capitulos": [], "tags": [], "thumbnails": capas_ordenadas}) as gerar:
            estudio._executar(self.ep, "publicacao", False, {}, None, None, resultado, aprovacao)
        self.assertEqual(gerar.call_args.kwargs["preferencia"],
                         {"titulo": "Por que o céu muda?", "thumbnail": "thumbnail_2.jpg"})
        self.assertEqual(resultado["thumbnails"], capas_ordenadas)
        self.assertEqual((self.ep.saida / "thumbnail_2.jpg").read_bytes(), b"capa 1")
        self.timeline["video"][0]["props"]["principal"] = "Novo texto do cartão"
        gravar_json(self.ep.timeline, self.timeline)
        self.assertEqual(abertura.estado(self.ep)["estado"], "desatualizada")
        with self.assertRaisesRegex(ErroFluxo, "prévia atual"):
            abertura.aprovar(self.ep, self.dados_escolha(primeira))
        segunda = abertura.preparar(self.ep)
        self.assertNotEqual(segunda["versao"], primeira["versao"])
        self.assertEqual(segunda["estado"], "pronta")

    def test_erro_ao_enfileirar_preserva_aprovacao_anterior(self):
        abertura.ativar(self.ep)
        estado = abertura.preparar(self.ep)
        dados = self.dados_escolha(estado)
        abertura.aprovar(self.ep, dados)

        def fila():
            raise ErroFluxo("fila indisponível")

        with self.assertRaisesRegex(ErroFluxo, "fila indisponível"):
            abertura.aprovar(self.ep, {**dados, "titulo": "Luz e ar"}, fila)
        self.assertEqual(abertura.estado(self.ep)["escolha"]["titulo"], dados["titulo"])
        with self.assertRaisesRegex(ErroFluxo, "da prévia"):
            abertura.aprovar(self.ep, {**dados, "capa": "../thumbnail_2.jpg"})

    def test_sem_ativar_fluxo_direto_existente(self):
        with patch.object(estudio, "_executar", return_value={}) as etapas:
            estudio.produzir("piloto", de="render", ate="verificar")
        self.assertEqual([c.args[1] for c in etapas.call_args_list], ["render", "thumbnail", "publicacao", "verificar"])
        self.assertFalse(abertura.estado(self.ep)["ativa"])
        self.previa.assert_not_called()
