import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path

from motor.lote_catalogo import expandir, manifesto
from motor.diretor_plano import validar

class LoteCatalogo(unittest.TestCase):
    def test_arquivo_avulso_usa_modo_binario(self):
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            pasta = Path(tmp)
            bruto = b"\xff\xd8\xff"
            (pasta / "0.part").write_bytes(bruto)
            entrada = {"nome":"p01_porto.jpg", "tamanho":3, "referencia":False}
            _, abrir = expandir(pasta, [entrada], stack)[0]
            with abrir() as f:
                self.assertEqual(f.read(), bruto)

    def test_manifesto_invalido(self):
        with self.assertRaises(ValueError):
            manifesto(b"arquivo,paragrafo\np01.jpg,-1\n", "manifesto.csv")

    def test_diretor_rejeita_plano_com_buraco(self):
        base = [{"inicio": 0, "fim": 2, "paragrafo":1}]
        with self.assertRaisesRegex(ValueError,"buraco"):
            validar({"segmentos":[{"inicio":.5,"fim":2}]},base,{},[],{})
