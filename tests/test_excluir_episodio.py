import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import patch

from motor import painel
from motor.util import ErroFluxo


class FilaTeste:
    lock = threading.RLock()
    ativo = False

    def ativo_do_episodio(self, nome):
        return self.ativo


class ExcluirEpisodioTest(unittest.TestCase):
    def setUp(self):
        temporario = tempfile.TemporaryDirectory()
        self.addCleanup(temporario.cleanup)
        self.raiz = Path(temporario.name)
        patch_raiz = patch.object(painel, "EPISODIOS", self.raiz)
        patch_raiz.start()
        self.addCleanup(patch_raiz.stop)
        self.fila = FilaTeste()
        self.ep = self.raiz / "teste"
        self.ep.mkdir()
        (self.ep / "episodio.json").write_text('{"titulo":"Teste"}', encoding="utf-8")
        (self.ep / "video.mp4").write_bytes(b"amostra")

    def test_ativo_e_nome_invalido_nao_movem(self):
        self.fila.ativo = True
        with self.assertRaisesRegex(ErroFluxo, "trabalho ativo"):
            painel.excluir_episodio("teste", self.fila)
        with self.assertRaisesRegex(ErroFluxo, "inválido"):
            painel.excluir_episodio("../teste", self.fila)
        self.assertTrue(self.ep.exists())
        self.assertFalse((self.raiz / ".lixeira").exists())

    def test_http_requer_token_e_move_sem_apagar(self):
        class Handler(painel.Painel):
            token = "teste-token"
            fila = self.fila

        with painel.ServidorExclusivo(("127.0.0.1", 0), Handler) as server:
            Handler.porta = server.server_port
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}/api/episodio/teste/excluir"
                def excluir(token):
                    return urlopen(Request(url, data=b"{}", headers={"X-FV-Token": token}), timeout=5)

                with self.assertRaises(HTTPError) as sem_token:
                    excluir("incorreto")
                self.assertEqual(sem_token.exception.code, 403)
                self.assertTrue(self.ep.exists())
                with excluir(Handler.token) as resposta:
                    resultado = json.load(resposta)
                destino = self.raiz / resultado["lixeira"]
                self.assertTrue(resultado["ok"])
                self.assertEqual((destino / "video.mp4").read_bytes(), b"amostra")
                self.assertFalse(self.ep.exists())
                self.assertEqual(list(self.raiz.glob("*/episodio.json")), [])
                with self.assertRaises(HTTPError) as repetida:
                    excluir(Handler.token)
                self.assertEqual(repetida.exception.code, 400)
            finally:
                server.shutdown()
                thread.join(timeout=5)
