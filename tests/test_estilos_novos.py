"""Estilos originais do estúdio (02/12/2026): cada um muda a edição de verdade e tem imagem de exemplo na galeria."""
import unittest
from pathlib import Path

from motor.estilos_video import ESTILOS_COM_DIRECAO_VISUAL, PRESETS, opcoes, resolver

NOVOS = ("explicador-dinamico", "minimal-tipografico", "colagem-papel", "misterio-noir", "neon-tech", "retro-vhs")
PAINEL = Path(__file__).resolve().parents[1] / "painel"
PERFIL = {"identidade": {"fonte_titulo": "Arial", "cor_primaria": "#fff"}, "formato": "horizontal",
          "ritmo": {"take_medio_s": 3.5, "transicao": "corte", "transicao_s": 0},
          "efeitos": {"movimentos": [], "zoom": 1.12}, "legendas": {"ativas": True, "modo": "bloco", "fonte": "Arial"},
          "estudio": {"midia": {"ia": {}}}}


class TestEstilosNovos(unittest.TestCase):
    def test_todos_tem_nome_descricao_imagem_e_direcao(self):
        for id_ in NOVOS:
            p = PRESETS[id_]
            self.assertTrue(p["nome"] and p["descricao"], id_)
            self.assertTrue((PAINEL / f"estilo-{id_}.jpg").is_file(), id_)
            self.assertIn(id_, ESTILOS_COM_DIRECAO_VISUAL)
            self.assertEqual(opcoes({"estilo": id_})["id"], id_)
            for hab in p["limites_por_minuto"]:
                self.assertIn(hab, p["habilidades"], id_)

    def test_estilo_muda_ritmo_cor_legenda_e_visual_da_ia(self):
        r = resolver(PERFIL, {}, {"estilo_video": {"id": "explicador-dinamico"}})
        self.assertEqual(r["ritmo"]["take_medio_s"], 2.3)
        self.assertIn("punch", r["efeitos"]["movimentos"])
        self.assertEqual((r["legendas"]["modo"], r["legendas"]["fonte"], r["legendas"]["cor_destaque"]),
                         ("palavra", "Impact", "#ffd400"))
        self.assertEqual(r["identidade"]["fonte_titulo"], "Impact")
        self.assertIn("vivid", r["estudio"]["midia"]["ia"]["estilo"])
        noir = resolver(PERFIL, {}, {"estilo_video": {"id": "misterio-noir"}})
        self.assertEqual((noir["ritmo"]["transicao"], noir["identidade"]["cor_fundo"]), ("fade", "#0b0b0b"))
        self.assertIn("film noir", noir["estudio"]["midia"]["ia"]["estilo"])
        # o perfil original não é alterado
        self.assertEqual(PERFIL["ritmo"]["take_medio_s"], 3.5)

    def test_escolha_do_usuario_na_legenda_prevalece(self):
        r = resolver(PERFIL, {}, {"estilo_video": {"id": "neon-tech", "legenda": "desligada"}})
        self.assertFalse(r["legendas"]["ativas"])

    def test_estilos_antigos_continuam_iguais(self):
        r = resolver(PERFIL, {}, {"estilo_video": {"id": "explicador-visual"}})
        self.assertEqual(r["ritmo"]["take_medio_s"], 3.5)
        self.assertFalse(r["estudio"]["cartoes_capitulo"])


if __name__ == "__main__":
    unittest.main()
