"""Ganchos, conferência de título e Shorts (adaptados do youtube-agent-skill, MIT).
Rode: .venv\\Scripts\\python -m unittest discover tests"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from motor import ganchos, roteirista, shorts, titulos  # noqa: E402


class TestGanchos(unittest.TestCase):
    def test_formulas_vem_do_projeto_original(self):
        ids = {f["id"] for f in ganchos.formulas_originais()}
        self.assertEqual(len(ids), 21)
        self.assertEqual(ids, set(ganchos.FORMULAS_PT))  # todas traduzidas
        self.assertIn("the-statistic", ganchos.lista_para_prompt())

    def test_nota_premia_especifico_e_direto(self):
        fraco = ganchos.nota("Hoje o vídeo vai falar sobre uma coisa incrível e muito interessante, pessoal.")
        forte = ganchos.nota("Você paga dez mil reais por um erro que quase ninguém percebe antes de comprar um carro.")
        self.assertGreater(forte["nota"], fraco["nota"] + 15)
        self.assertEqual(fraco["faixa"], "fraca")
        self.assertIn(forte["mais_fraca"], ganchos.PROPRIEDADES)

    def test_abertura_pega_so_o_inicio(self):
        t = "Primeira frase curta. Segunda frase também curta. " + "palavra " * 40 + "."
        self.assertEqual(ganchos.abertura(t), "Primeira frase curta. Segunda frase também curta.")

    def test_escolher_so_troca_com_margem(self):
        orig = "Monster trucks são populares."
        melhor = {"formula": "the-warning", "texto": "Você perde dez mil reais se cometer este erro antes de comprar?"}
        r = ganchos.escolher(orig, [melhor])
        self.assertTrue(r["trocou"])
        self.assertEqual(r["escolhido"]["formula"], "the-warning")
        r2 = ganchos.escolher(melhor["texto"], [{"formula": "x", "texto": orig}])
        self.assertFalse(r2["trocou"])

    def test_roteirista_aplica_o_melhor_gancho(self):
        dados = {"paragrafos": [{"texto": "Monster trucks são populares.", "capitulo": "", "busca": "b",
                                 "busca_alternativa": ""}],
                 "ganchos": [{"formula": "the-warning",
                              "texto": "Você perde dez mil reais se cometer este erro antes de comprar?"}]}
        d = roteirista.aplicar_melhor_gancho(dados)
        self.assertTrue(d["gancho"]["trocou"])
        self.assertTrue(d["paragrafos"][0]["texto"].startswith("Você perde"))
        self.assertEqual(len(d["ganchos"]), 1)

    def test_prompt_tem_regras_e_formulas(self):
        from motor.episodio import carregar_perfil
        sistema, _, _ = roteirista.montar_pedido(carregar_perfil("documentario-en"), "tema", None, 2, [])
        self.assertIn("the-list", sistema)
        self.assertIn("Uma ideia só", sistema)


class TestTitulos(unittest.TestCase):
    def test_par_titulo_thumbnail(self):
        ruim = titulos.conferir("O Segredo dos Monster Trucks", "O *SEGREDO* DOS MONSTER TRUCKS")
        bom = titulos.conferir("Por que um navio de 400 mil toneladas não afunda?", "FERRO QUE *FLUTUA*")
        self.assertIn("repete_thumb", ruim["tipos"])
        self.assertIn("vago", ruim["tipos"])
        self.assertNotIn("repete_thumb", bom["tipos"])
        self.assertGreater(bom["nota"], ruim["nota"])

    def test_limites(self):
        r = titulos.conferir("x" * 101)
        self.assertTrue(any("limite" in p for p in r["problemas"]))
        self.assertIn("gritando", titulos.conferir("ISSO MUDA TUDO AGORA")["tipos"])


class TestShorts(unittest.TestCase):
    TRECHOS = [{"i": 0, "inicio": 0.25, "fim": 25.0, "texto": "Você perde dez mil reais com este erro?", "capitulo": None},
               {"i": 1, "inicio": 25.5, "fim": 52.0, "texto": "Hoje vamos falar de um assunto.", "capitulo": "Parte A"},
               {"i": 2, "inicio": 52.5, "fim": 80.0, "texto": "Ninguém percebe o motivo antes.", "capitulo": None},
               {"i": 3, "inicio": 80.5, "fim": 150.0, "texto": "Parágrafo longo demais.", "capitulo": None}]

    def test_candidatos_respeitam_duracao_e_paragrafos_inteiros(self):
        cands = shorts.candidatos(self.TRECHOS, 20, 58)
        self.assertTrue(cands)
        for c in cands:
            self.assertTrue(20 <= c["duracao_s"] <= 58)
            self.assertIn(c["inicio"], {max(0.0, t["inicio"] - 0.15) for t in self.TRECHOS} | {0.1})
        self.assertFalse(any(c["de"] == 3 for c in cands))  # o parágrafo de 70 s não cabe

    def test_escolher_sem_sobreposicao(self):
        e = shorts.escolher(shorts.candidatos(self.TRECHOS, 20, 58), 3)
        for a, b in zip(e, e[1:]):
            self.assertLessEqual(a["fim"], b["inicio"])

    def test_textos(self):
        c = {"capitulo": None, "abertura": "Você perde dez mil reais com este erro? E depois."}
        self.assertEqual(shorts.titulo_short(c, {}), "Você perde dez mil reais com este erro? #shorts")
        self.assertEqual(shorts.texto_tela(c, {"thumbnail": {"texto": "FERRO QUE *FLUTUA* NO MAR"}}),
                         "FERRO QUE FLUTUA\nNO MAR")


if __name__ == "__main__":
    unittest.main()
