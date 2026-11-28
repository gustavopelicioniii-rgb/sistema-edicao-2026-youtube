import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from motor import mistura
from motor.util import ErroFluxo


def perfil(pct=None, origem=None):
    m = {"imagens_pct": pct}
    if origem:
        m["origem_imagens"] = origem
    return {"estudio": {"midia": {"mistura": m}}}


class TestMistura(unittest.TestCase):
    def test_config_automatico_e_valores(self):
        self.assertIsNone(mistura.config({}))
        self.assertIsNone(mistura.config(perfil(None)))
        self.assertEqual(mistura.config(perfil(50)), {"pct": 0.5, "origem": "usuario_e_ia"})
        self.assertEqual(mistura.config(perfil(150, "ia"))["pct"], 1.0)
        with self.assertRaises(ErroFluxo):
            mistura.config(perfil(50, "youtube"))
        with self.assertRaises(ErroFluxo):
            mistura.config(perfil("metade"))

    def test_distribuir_soma_a_porcentagem(self):
        precisas = {1: 3, 2: 3, 3: 3, 4: 3}
        d = mistura.distribuir(precisas, 0.5)
        self.assertEqual(sum(d.values()), 6)
        self.assertTrue(all(0 <= d[i] <= precisas[i] for i in precisas))
        self.assertEqual(sum(mistura.distribuir(precisas, 0).values()), 0)
        self.assertEqual(mistura.distribuir(precisas, 1), precisas)
        # resto fracionário passa adiante: 25% de 4 parágrafos de 2 clipes = 2 imagens
        self.assertEqual(sum(mistura.distribuir({1: 2, 2: 2, 3: 2, 4: 2}, 0.25).values()), 2)

    def test_quer_imagem_converge_para_a_porcentagem(self):
        for pct in (0.25, 0.5, 0.75):
            t_img = t_tot = 0.0
            for k in range(60):
                dur = 2.0 + (k % 3) * 0.7
                if mistura.quer_imagem(t_img, t_tot, dur, pct):
                    t_img += dur
                t_tot += dur
            self.assertAlmostEqual(t_img / t_tot, pct, delta=0.05)
        self.assertFalse(mistura.quer_imagem(0, 0, 3, 0))
        self.assertTrue(mistura.quer_imagem(0, 0, 3, 1))

    def test_resumo_mede_tempo_de_tela(self):
        itens = [{"tipo": "clipe", "inicio": 0, "fim": 3, "fonte": "ia_abc"},
                 {"tipo": "clipe", "inicio": 3, "fim": 6, "fonte": "pb_1"},
                 {"tipo": "clipe", "inicio": 6, "fim": 8, "fonte": "us_x"},
                 {"tipo": "motion", "inicio": 8, "fim": 10}]
        r = mistura.resumo(itens, {"pct": 0.5, "origem": "ia"})
        self.assertEqual(r["imagens_pct"], 62.5)
        self.assertEqual(r["alvo_imagens_pct"], 50)

    def test_origens(self):
        self.assertTrue(mistura.usa_ia(None) and mistura.usa_usuario(None))
        self.assertFalse(mistura.usa_ia({"pct": .5, "origem": "usuario"}))
        self.assertFalse(mistura.usa_usuario({"pct": .5, "origem": "ia"}))


class TestMisturaPainel(unittest.TestCase):
    def test_validar_e_salvar_no_canal(self):
        from motor import painel
        self.assertEqual(painel.validar_mistura({"imagens_pct": "auto"}), {"imagens_pct": None, "origem_imagens": "usuario_e_ia"})
        self.assertEqual(painel.validar_mistura({"imagens_pct": "55", "origem_imagens": "ia"})["imagens_pct"], 55)
        with self.assertRaises(ErroFluxo):
            painel.validar_mistura({"imagens_pct": 50, "origem_imagens": "x"})
        with tempfile.TemporaryDirectory() as d:
            arq = Path(d) / "canal-x.json"
            arq.write_text(json.dumps({"idioma": "pt", "estudio": {"nicho": "n"}}), encoding="utf-8")
            with mock.patch.object(painel, "PERFIS", Path(d)):
                painel.salvar_mistura_canal("canal-x", {"imagens_pct": 50, "origem_imagens": "usuario"})
                with self.assertRaises(ErroFluxo):
                    painel.salvar_mistura_canal("nao-existe", {"imagens_pct": 50})
            dados = json.loads(arq.read_text(encoding="utf-8"))
            self.assertEqual(dados["estudio"]["midia"]["mistura"], {"imagens_pct": 50, "origem_imagens": "usuario"})
            self.assertEqual(dados["estudio"]["nicho"], "n")


if __name__ == "__main__":
    unittest.main()
