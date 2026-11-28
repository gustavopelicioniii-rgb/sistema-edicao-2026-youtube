import contextlib
import io
import shutil
import tempfile
import unittest
from collections import deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from motor import painel
from motor.util import ErroFluxo, _blocos_ffmpeg, gravar_json, progresso, rodar_ffmpeg_com_progresso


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

    def test_leitor_de_progresso_respeita_blocos(self):
        linhas = io.StringIO("out_time_us=1050000\nspeed=N/A\nprogress=continue\n"
                             "out_time_ms=3500000\nspeed=2.5x\nprogress=end\n")
        primeiro, ultimo = _blocos_ffmpeg(linhas)
        self.assertEqual(primeiro, {"out_time_us": "1050000", "speed": "N/A", "progress": "continue"})
        self.assertEqual(ultimo["out_time_ms"], "3500000")
        self.assertEqual(ultimo["progress"], "end")

    def test_producao_agendada_persiste_e_nao_bloqueia_outro_episodio(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(painel.threading.Thread, "start"):
            arquivo = Path(tmp) / "fila.sqlite3"
            fila = painel.Fila(arquivo)
            futuro = datetime.now(timezone.utc) + timedelta(hours=4)
            agenda = fila.adicionar("produzir", ["produzir", "ep"], "Após reset", "ep", iniciar_em=futuro)
            livre = fila.adicionar("produzir", ["produzir", "outro"], "Imediato", "outro")
            reaberta = painel.Fila(arquivo)
            self.assertEqual(reaberta.obter(agenda["id"])["iniciar_em"], futuro.isoformat())
            self.assertEqual(reaberta._proximo()["id"], livre["id"])
            self.assertIsNone(reaberta._proximo())
            self.assertEqual(reaberta.ativo_do_episodio("ep")["status"], "na_fila")
            with patch.object(painel, "EPISODIOS", Path(tmp)):
                self.assertEqual(painel.acompanhar("ep", reaberta)["titulo"], "Após reset")

    def test_previa_usa_segmento_indicado_mesmo_se_outro_mais_recente(self):
        fila = painel.Fila()
        t = {"id": "x", "episodio": "teste", "status": "rodando", "etapa": "render", "args": [],
             "linhas": deque(), "n": 0}
        fila.trabalhos.append(t)
        caminho = "trabalho/segmentos/horizontal/v007_a.mp4"
        with tempfile.TemporaryDirectory() as tmp, patch.object(painel, "EPISODIOS", Path(tmp)):
            ep = Path(tmp) / "teste"
            gravar_json(ep / "episodio.json", {})
            (ep / caminho).parent.mkdir(parents=True)
            (ep / caminho).touch()
            (ep / caminho).with_name("v999_b.mp4").touch()
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                progresso(7, 10, "take v007", fase="takes", arquivo=caminho)
            fila._linha(t, buf.getvalue().strip())
            self.assertIn(caminho, painel.acompanhar("teste", fila)["previa"]["url"])
            fila._linha(t, '[progresso] 0/12 exportando | progresso={"fase":"exportacao"}')
            self.assertIsNone(painel.acompanhar("teste", fila)["previa"])

    @unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg precisa estar instalado")
    def test_erro_do_ffmpeg_inclui_stderr_e_nao_publica_conclusao(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), self.assertRaisesRegex(ErroFluxo, "opcao_inexistente"):
            rodar_ffmpeg_com_progresso([shutil.which("ffmpeg"), "-opcao_inexistente"], 5, "Exportando")
        self.assertIn("0/5", buf.getvalue())
        self.assertNotIn("5/5", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
