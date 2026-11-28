from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess
import unittest
from unittest.mock import Mock, patch

from motor import studio_qualidade as qualidade
from motor.util import ErroFluxo

PERFIL = {
    "ritmo": {"take_medio_s": 4},
    "estudio": {"duracao_alvo_min": 8, "palavras_por_minuto": 120,
                "midia": {"clipes_por_take": .5, "min_por_paragrafo": 2, "max_por_paragrafo": 6,
                          "mistura": {"imagens_pct": 50, "origem_imagens": "ia"},
                          "ia": {"passos": 4, "limite_diario_neurons": 9500}}},
}


class PrevisaoTest(unittest.TestCase):
    def setUp(self):
        for alvo, valor in (("_perfil", (PERFIL, None)), ("imagens_ia.disponivel", True), ("imagens_ia.uso_hoje", 0.0)):
            p = patch("motor.studio_qualidade." + alvo, return_value=valor)
            p.start()
            self.addCleanup(p.stop)

    def test_reaproveita_proporcao_do_enquadramento_e_cota_do_perfil(self):
        resultado = qualidade.previsao({"canal": "canal"})
        self.assertEqual(resultado["imagens_estimadas"], 34)
        self.assertEqual(resultado["cabem_hoje"], 164)
        self.assertFalse(resultado["excede"])

    def test_reseta_as_21h_no_horario_de_brasilia(self):
        with patch.object(qualidade.imagens_ia, "uso_hoje", return_value=9400):
            r = qualidade.previsao({"canal": "canal"}, agora=datetime(2026, 11, 29, 1, tzinfo=timezone.utc))
        self.assertEqual(r["cabem_hoje"], 1)
        self.assertTrue(r["excede"])
        self.assertEqual(r["sugerido_em"], "2026-11-29T21:00:00-03:00")

    def test_mistura_automatica_propria_e_com_roteiro(self):
        auto = qualidade.previsao({"canal": "canal", "imagens_pct": "auto"})
        self.assertEqual(auto["estado"], "automatico")
        self.assertIsNone(auto["imagens_estimadas"])
        usuario = qualidade.previsao({"canal": "canal", "origem_imagens": "usuario"})
        self.assertEqual(usuario["imagens_estimadas"], 0)
        self.assertIsNone(usuario["cabem_hoje"])
        texto = ("texto " * 30 + "\n\n") * 3
        r = qualidade.previsao({"canal": "canal", "imagens_pct": 100, "roteiro": texto})
        self.assertEqual(r["base"], "roteiro")
        self.assertEqual(r["imagens_estimadas"], 6)

    def test_saldo_ilegivel_e_numeros_invalidos(self):
        with patch.object(qualidade.imagens_ia, "uso_hoje", side_effect=ValueError("JSON")):
            self.assertEqual(qualidade.previsao({"canal": "canal"})["estado"], "saldo_indisponivel")
        for valor in ("NaN", True, 101):
            with self.subTest(valor=valor), self.assertRaises(ErroFluxo):
                qualidade.previsao({"canal": "canal", "imagens_pct": valor})

    def test_material_proprio_descontado_quando_mistura_aceita(self):
        with patch.object(qualidade, "_paragrafos", return_value=("narracao", [(1, 30, 3), (2, 25, 1)])):
            ia = qualidade.previsao({"canal": "canal", "imagens_pct": 100})
            misturado = qualidade.previsao({"canal": "canal", "imagens_pct": 100, "origem_imagens": "usuario_e_ia"})
        self.assertEqual(ia["imagens_estimadas"], 8)
        self.assertEqual(misturado["imagens_estimadas"], 4)


class AvisoTest(unittest.TestCase):
    def test_fim_de_producao_e_erro(self):
        trabalho = {"tipo": "produzir", "episodio": "teste", "titulo": "Meu vídeo"}
        self.assertEqual(qualidade.mensagem_producao({**trabalho, "status": "ok", "etapa": "shorts"}),
                         ("Vídeo pronto: Meu vídeo", ""))
        self.assertEqual(qualidade.mensagem_producao({**trabalho, "status": "erro", "etapa": "render"}),
                         ("A produção parou em Renderização", "Meu vídeo"))
        self.assertIsNone(qualidade.mensagem_producao({**trabalho, "status": "ok", "args": ["--ate", "roteiro"]}))
        self.assertIsNone(qualidade.mensagem_producao({**trabalho, "status": "cancelado"}))

    def test_windows_default_desligado_e_opcao_isolada(self):
        trabalho = {"tipo": "produzir", "episodio": "teste", "status": "ok", "titulo": "Pronto & seguro"}
        with (patch.object(qualidade.os, "name", "nt"),
              patch.object(qualidade.threading, "Thread") as thread,
              patch.object(qualidade.subprocess, "run") as run):
            thread.return_value = Mock()
            self.assertFalse(qualidade.notificar_windows(trabalho))
            thread.assert_not_called()
            self.assertTrue(qualidade.notificar_windows(trabalho, habilitado=True))
            run.assert_not_called()
            thread.call_args.kwargs["target"]()
            self.assertIn(b"Pronto & seguro", run.call_args.kwargs["input"])
            self.assertNotIn("Pronto & seguro", run.call_args.args[0][-1])


class DiagnosticoTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("powershell.exe"), "Windows PowerShell indisponível")
    def test_identifica_so_o_script_absoluto_e_protege_outras_invocacoes(self):
        script = Path(__file__).resolve().parents[1] / "ferramentas" / "encerrar-painel-antigo.ps1"
        comando = r"""
$ErrorActionPreference = 'Stop'
. '__SCRIPT__'
$old = 'C:\Videos\VIDEOS CLAUDE CODE\fluxo-video'
$new = 'C:\Documents\sistema edicao 2026 youtube'
$base = 'C:\Python\python3.12.exe'
$p = @{ Name = 'python3.12.exe'; ExecutablePath = $base }
$p.CommandLine = '"C:\Python\python3.12.exe" -u "' + $old + '\fv.py" painel --porta 8765'
if ((Obter-IdentidadePainel $p $new $old).estado -ne 'antigo') { throw 'antigo absoluto' }
$p.CommandLine = '"C:\Python\python3.12.exe" "' + $new + '\fv.py" painel'
if ((Obter-IdentidadePainel $p $new $old).estado -ne 'atual') { throw 'atual absoluto' }
$p.CommandLine = '"C:\Python\python3.12.exe" -c "ignore" "' + $old + '\fv.py" painel'
if ((Obter-IdentidadePainel $p $new $old).estado -ne 'desconhecido') { throw 'script como argumento' }
$p.ExecutablePath = $old + '\.venv\Scripts\python.exe'
$p.CommandLine = '"' + $p.ExecutablePath + '" fv.py painel'
if ((Obter-IdentidadePainel $p $new $old).estado -ne 'possivel_antigo') { throw 'nao confundir exe com cwd' }
"""
        resultado = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
             comando.replace("__SCRIPT__", str(script).replace("'", "''"))],
            text=True, capture_output=True, timeout=15,
        )
        self.assertEqual(resultado.returncode, 0, resultado.stdout + resultado.stderr)


if __name__ == "__main__":
    unittest.main()
