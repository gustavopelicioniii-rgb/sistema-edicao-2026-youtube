import contextlib
import io
import unittest
from collections import deque

from motor import painel
from motor.util import progresso


class TestAcompanhamento(unittest.TestCase):
    def test_progresso_imprime_linha_que_o_painel_le(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            progresso(3, 10, "voz do parágrafo 3")
        m = painel.PROGRESSO_LOG.match(buf.getvalue().strip())
        self.assertEqual(m.groups(), ("3", "10", "voz do parágrafo 3"))

    def test_fila_guarda_contador_sem_poluir_o_log(self):
        fila = painel.Fila()
        t = {"id": "x", "etapa": None, "linhas": deque(), "n": 0}
        fila._linha(t, "=== [6/10] render ===")
        fila._linha(t, "[progresso] 4/12 renderizando o take v004 (horizontal)")
        fila._linha(t, "[render] 12 segmentos concatenados")
        self.assertEqual(t["etapa"], "render")
        self.assertEqual(t["progresso"], {"atual": 4, "total": 12, "msg": "renderizando o take v004 (horizontal)",
                                          "etapa": "render"})
        self.assertNotIn("[progresso] 4/12 renderizando o take v004 (horizontal)", t["linhas"])
        fila._linha(t, "=== [7/10] thumbnail ===")
        self.assertIsNone(t["progresso"])  # etapa nova zera o contador


if __name__ == "__main__":
    unittest.main()
