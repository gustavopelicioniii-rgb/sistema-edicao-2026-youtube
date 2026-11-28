"""Biblioteca e montagem de trilhas com áudio sintético, sem rede."""
from __future__ import annotations

import shutil
import tempfile
import unittest
import wave
from array import array
from pathlib import Path
from unittest.mock import patch

from motor import banco, episodio, publicacao, roteirista, trilhas
from motor.util import ErroFluxo, duracao, gravar_json, ler_json


class TrilhasTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.raiz = Path(temp.name).resolve()
        self.perfis = self.raiz / "perfis"
        self.eps = self.raiz / "episodios"
        self.perfis.mkdir()
        for modulo, chave, valor in [(trilhas, "RAIZ", self.raiz), (trilhas, "PERFIS", self.perfis),
                                     (trilhas, "EPISODIOS", self.eps), (episodio, "PERFIS", self.perfis),
                                     (banco, "RAIZ", self.raiz)]:
            p = patch.object(modulo, chave, valor)
            p.start()
            self.addCleanup(p.stop)
        self.perfil_path = self.perfis / "teste.json"
        gravar_json(self.perfil_path, {"idioma": "pt", "estudio": {"monetizado": True},
                                      "audio": {"loudness_lufs": -14}, "identidade_extra": True})
        self.ep = episodio.Episodio(self.eps / "exemplo")
        self.ep.garantir_pastas()
        gravar_json(self.ep.pasta / "episodio.json", {"perfil": "teste", "titulo": "Manter título"})

    def faixa(self, nome, clima="misteriosa", duracao=65, comercial=True, **extras):
        self.n = getattr(self, "n", 0) + 1
        identificador = f"{self.n:024x}"
        pasta = self.raiz / "trilhas" / clima
        pasta.mkdir(parents=True, exist_ok=True)
        caminho = pasta / f"{identificador}.wav"
        caminho.write_bytes(b"audio")
        meta = ler_json(pasta / "_licenca.json", {"faixas": {}})
        meta["faixas"][caminho.name] = {"id": identificador, "origem": "Minha", "licenca": "Declaração",
                                      "titulo": nome, "duracao_s": duracao, "uso_comercial": comercial, **extras}
        gravar_json(pasta / "_licenca.json", meta)
        return identificador

    def ajustar(self, climas, modo="video"):
        return trilhas.post({"acao": "configurar_perfil", "perfil": "teste", "climas": climas, "modo": modo,
                              "volume_db": -23, "ducking_intensidade": 7})

    def test_perfil_herda_audio_e_preserva_campos_que_ja_existiam(self):
        resp = self.ajustar(["epica", "misteriosa", "épica"], "paragrafos")["perfil"]
        self.assertEqual(resp["climas"], ["épica", "misteriosa"])
        self.assertEqual(resp["modo"], "paragrafos")
        arquivo = ler_json(self.perfil_path)
        self.assertTrue(arquivo["identidade_extra"])
        self.assertEqual(arquivo["audio"], {"loudness_lufs": -14, "trilha_db": -23,
                                           "ducking_intensidade": 7, "ducking": True})
        self.assertNotIn("ritmo", arquivo)

    def test_prefere_duracao_e_filtra_uso_comercial_e_clima_por_canal(self):
        self.ajustar(["misteriosa"])
        self.faixa("Misteriosa curta", duracao=30)
        certa = self.faixa("Misteriosa apta", duracao=140)
        proibida = self.faixa("Misteriosa proibida", duracao=100, comercial=False)
        self.faixa("Misteriosa desconhecida", duracao=101, comercial=None)
        self.faixa("Épica", clima="épica", duracao=100)
        perfil = self.ep.perfil()
        resultado, motivo = trilhas.selecionar(self.ep, perfil, 100)
        self.assertEqual([f["titulo"] for f in resultado], ["Misteriosa apta", "Misteriosa curta"])
        self.assertEqual(resultado[0]["id"], certa)
        self.assertIn("preferências do canal", motivo)
        self.assertIn("cobre a duração", motivo)
        with self.assertRaisesRegex(ErroFluxo, "uso comercial confirmado"):
            trilhas.aplicar(self.ep.nome, {"trilha_id": proibida})
        self.assertNotIn("trilha_id", self.ep.config)

    def test_clima_do_roteiro_desempata_e_opcao_do_video_vence(self):
        self.ajustar(["misteriosa", "épica"])
        epi = self.faixa("Épica", clima="épica")
        mis = self.faixa("Misteriosa")
        gravar_json(self.ep.pasta / "roteiro.json", {"clima": "épica"})
        perfil = self.ep.perfil()
        faixas, motivo = trilhas.selecionar(self.ep, perfil, 40)
        self.assertEqual(faixas[0]["id"], epi)
        self.assertIn("tom do roteiro", motivo)
        faixas, motivo = trilhas.selecionar(self.ep, perfil, 40, config={"trilha_clima": "misteriosa"})
        self.assertEqual(faixas[0]["id"], mis)
        self.assertIn("definido para o vídeo", motivo)

    def test_emenda_duas_musicas_no_mesmo_clima_sem_intervalos(self):
        self.ajustar(["misteriosa"])
        ids = {self.faixa("Uma", duracao=44), self.faixa("Duas", duracao=38)}
        self.faixa("Outras", clima="épica", duracao=65)
        resultado = trilhas.compor(self.ep, self.ep.perfil(), 65)
        faixas = resultado["trilha"]
        self.assertEqual({f["trilha_id"] for f in faixas}, ids)
        self.assertEqual(len(faixas), 2)
        a, b = faixas
        self.assertEqual(a["inicio"], 0)
        self.assertEqual(b["fim"], 65)
        sobreposicao = a["fim"] - b["inicio"]
        self.assertGreater(sobreposicao, 0)
        self.assertAlmostEqual(a["fade_out_s"], sobreposicao, places=3)
        self.assertAlmostEqual(b["fade_in_s"], sobreposicao, places=3)
        self.assertEqual(resultado["audio_trilha"]["ducking_intensidade"], 7)
        self.assertEqual(a["volume_db"], -23)
        self.assertTrue((self.ep.pasta / a["arquivo"]).is_file())

    def test_modo_paragrafos_e_atribuicao_apenas_para_o_audio_usado(self):
        self.ajustar(["misteriosa"], "paragrafos")
        self.faixa("Uma", duracao=125, atribuir=True, autor="Ana")
        self.faixa("Duas", duracao=135, atribuir=True, credito="Duas por Rui", site="https://example.invalid/audio")
        self.faixa("Não usada", duracao=145, atribuir=True)
        layout = trilhas.compor(self.ep, self.ep.perfil(), 114, [0, 8, 50, 75, 103])
        self.assertEqual(len(layout["trilha"]), 2)
        self.assertEqual(layout["trilha"][0]["fim"], 50)
        texto = publicacao.bloco_creditos_trilha(layout, publicacao.ROTULOS["pt"])
        self.assertIn("Uma — Ana", texto)
        self.assertIn("Duas por Rui", texto)
        self.assertNotIn("Não usada", texto)
        self.assertEqual(texto.count("Duas por Rui"), 1)

    def test_pacote_preserva_credito_obrigatorio_e_descarta_trilha_anterior(self):
        p = ler_json(self.perfil_path)
        p["estudio"]["publicacao"] = {"creditos_midia": False}
        gravar_json(self.perfil_path, p)
        gravar_json(self.ep.timeline, {"perfil": "teste", "video": [], "audio_trilha": {},
                                     "trilha": [{"credito": {"id": "a", "titulo": "Tema",
                                                             "credito": "Tema por Ana", "licenca": "Autoria declarada"}}]})
        gravar_json(self.ep.trabalho / "midia.json", {"creditos": [{"tipo": "musica", "origem": "Trilha antiga"}]})
        gravar_json(self.ep.pasta / "roteiro.json", {"titulos": ["Título válido"], "descricao": "á" * 3400})
        (self.ep.saida / "exemplo_teste_horizontal.mp4").touch()
        with patch.object(publicacao, "duracao", return_value=65):
            pacote = publicacao.gerar(self.ep)
        self.assertIn("Tema por Ana", pacote["descricao"])
        self.assertNotIn("Trilha antiga", pacote["descricao"])
        self.assertLessEqual(len(pacote["descricao"].encode("utf-8")), 5000)
        self.assertIn("Tema por Ana", (self.ep.saida / "PUBLICAR.md").read_text(encoding="utf-8"))

    def test_troca_muda_apenas_audio_e_pode_ser_repetida(self):
        escolhida = self.faixa("Escolhida", duracao=110, atribuir=True)
        tl = {"duracao": 65, "video": [{"id": "t1", "inicio": 0, "fim": 65, "fonte": "origem"}],
              "narracao": {"arquivo": "narracao.wav"}, "legendas": {"ativas": True}, "trilha": []}
        gravar_json(self.ep.timeline, tl)
        audio = b"manter narracao"
        self.ep.narracao.write_bytes(audio)
        pedido = {"acao": "aplicar", "episodio": self.ep.nome, "trilha_id": escolhida}
        self.assertTrue(trilhas.post(pedido)["reexportar"])
        depois = ler_json(self.ep.timeline)
        self.assertEqual({k: depois[k] for k in ("video", "narracao", "legendas")}, {k: tl[k] for k in
                         ("video", "narracao", "legendas")})
        self.assertEqual(self.ep.narracao.read_bytes(), audio)
        self.assertFalse(trilhas.post(pedido)["reexportar"])
        self.assertEqual(trilhas.get({"episodio": self.ep.nome})["episodio"]["trilha_id"], escolhida)

    def test_legado_lido_com_licenca_de_pasta_e_desconhecido_nao_e_elegivel(self):
        pasta = self.raiz / "trilhas" / "calma"
        pasta.mkdir(parents=True)
        (pasta / "antiga.mp3").write_bytes(b"audio")
        lista = trilhas.get({"clima": "calma"})["items"]
        self.assertIsNone(lista[0]["uso_comercial"])
        self.assertFalse(lista[0]["apta"])
        gravar_json(pasta / "_licenca.json", {"origem": "Mixkit", "uso_comercial": True})
        item = trilhas.get({"clima": "calma"})["items"][0]
        self.assertEqual(item["id"], lista[0]["id"])
        self.assertTrue(item["apta"])
        self.assertEqual(item["origem"], "Mixkit")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg indisponível")
    def test_importa_audio_real_sem_rede_mede_bpm_e_limita_previa(self):
        caminho = self.raiz / "batidas.wav"
        taxa = 8000
        pulsos = array("h", [0] * (taxa * 20))
        for batida in range(1, 40):
            inicio = batida * taxa // 2
            for i in range(100):
                pulsos[inicio + i] = 16000
        with wave.open(str(caminho), "wb") as arquivo:
            arquivo.setparams((1, 2, taxa, 0, "NONE", "not compressed"))
            arquivo.writeframes(pulsos.tobytes())
        dados = {"arquivo": caminho.name, "origem": "Minha", "licenca": "Autoria declarada", "clima": "calma",
                 "energia": 4, "uso_comercial": True, "atribuir": True, "autor": "Autor de teste"}
        item = trilhas.importar(caminho, dados)["item"]
        self.assertEqual(item["duracao_s"], 20)
        self.assertEqual(item["bpm"], 120)
        pasta = self.raiz / "trilhas" / "calma"
        self.assertTrue((pasta / (item["id"] + ".wav")).is_file())
        meta = ler_json(pasta / "_licenca.json")["faixas"]
        self.assertEqual(meta[item["id"] + ".wav"]["autor"], "Autor de teste")
        previa = trilhas.previa(item["id"])
        self.assertLessEqual(duracao(previa), 15.05)
        self.assertEqual(trilhas.previa(item["id"]), previa)
        with self.assertRaises(ErroFluxo):
            trilhas.importar(caminho, {**dados, "arquivo": "../outra.wav"})
        with self.assertRaises(ErroFluxo):
            trilhas.importar(caminho, {**dados, "arquivo": "falso.flac"})
        self.assertEqual(len(trilhas.get()["items"]), 1)

    def test_roteiro_novo_e_legado_preservam_classificacao_opcional(self):
        dados = {"paragrafos": [{"texto": f"Parágrafo número {i}."} for i in range(3)], "titulos": ["Título válido"]}
        self.assertIsNone(roteirista.validar(dados)["clima"])
        self.assertEqual(roteirista.validar({**dados, "clima": "épica"})["clima"], "épica")


if __name__ == "__main__":
    unittest.main()
