import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from motor import painel, studio_servicos
from motor.util import ErroFluxo


class TestEncadeamento(unittest.TestCase):
    def fila_sem_worker(self, arquivo=None):
        with patch.object(painel.threading.Thread, "start"):
            return painel.Fila(arquivo)

    def test_render_espera_troca_e_so_roda_com_sucesso(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "fila.db"
            fila = self.fila_sem_worker(path)
            troca = fila.adicionar("midia", ["trocar"], "Troca", "episodio")
            render = fila.adicionar("produzir", ["render"], "Render", "episodio", depende_de=troca["id"])
            self.assertIs(fila._proximo(), troca)
            self.assertIsNone(fila._proximo())
            troca["status"] = "ok"
            fila._salvar(troca)
            reaberta = self.fila_sem_worker(path)
            self.assertEqual(reaberta._proximo()["id"], render["id"])

    def test_render_cancelado_se_troca_falhou_ou_foi_interrompida(self):
        for estado in ("erro", "cancelado", "rodando"):
            with self.subTest(estado=estado), TemporaryDirectory() as tmp:
                path = Path(tmp) / "fila.db"
                fila = self.fila_sem_worker(path)
                troca = fila.adicionar("midia", ["trocar"], "Troca", "ep")
                render = fila.adicionar("produzir", ["render"], "Render", "ep", depende_de=troca["id"])
                troca["status"] = estado
                fila._salvar(troca)
                fila = self.fila_sem_worker(path)
                self.assertIsNone(fila._proximo())
                self.assertEqual(fila.obter(render["id"])["status"], "cancelado")

    def test_acompanhamento_prioriza_automacao_rodando(self):
        with TemporaryDirectory() as tmp:
            ep = Path(tmp) / "ep"
            ep.mkdir()
            (ep / "episodio.json").write_text(json.dumps({"perfil": "teste"}), encoding="utf-8")
            fila = self.fila_sem_worker()
            historico = fila.adicionar("produzir", ["produzir"], "Histórico", "ep")
            historico["status"] = "ok"
            atual = fila.adicionar("automacao", ["produzir"], "Em andamento", "ep")
            fila._proximo()
            fila.adicionar("produzir", ["produzir"], "Próxima", "ep", depende_de=atual["id"])
            with patch.object(painel, "EPISODIOS", Path(tmp)):
                self.assertEqual(painel.acompanhar("ep", fila)["trabalho"]["id"], atual["id"])


class TestReciboCalendario(unittest.TestCase):
    def test_atualiza_apenas_a_data_vinculada_no_recibo(self):
        data = "2027-01-03T18:00:00-03:00"
        dias = [{"id":"dia-1","status":"planejado","data":data},
                {"id":"dia-2","status":"planejado","data":"2027-01-04T18:00:00-03:00"}]
        recibo = {"video_id":"abcd1234EFG","agenda_id":"dia-1",
                  "agendamento_solicitado":"2027-01-03T21:00:00Z","estado":"agendado"}
        with patch.object(studio_servicos, "_modulo") as modulo, \
             patch.object(studio_servicos, "studio_get", return_value={"items":dias}), \
             patch.object(studio_servicos, "studio_post") as post:
            modulo.return_value.post.return_value = {"ok":True,"recibo":recibo}
            post.side_effect = lambda _, d: {"item":{"id":d["id"],"status":d["status"]}}
            studio_servicos._publicar({"acao":"verificar","episodio":"ep"})
        self.assertEqual([(c.args[1]["id"], c.args[1]["status"]) for c in post.call_args_list],
                         [("dia-1","enviado"),("dia-1","agendado")])

    def test_recibo_sem_vinculo_nao_confirma_pauta(self):
        with patch.object(studio_servicos, "_modulo") as modulo, \
             patch.object(studio_servicos, "studio_post") as post:
            modulo.return_value.post.return_value = {"ok":True,"recibo":{"video_id":"abcd1234EFG","estado":"agendado"}}
            studio_servicos._publicar({"acao":"verificar","episodio":"ep"})
        post.assert_not_called()

    def test_data_alterada_rejeitada_antes_do_envio(self):
        with patch.object(studio_servicos, "_modulo") as modulo, \
             patch.object(studio_servicos, "studio_get", return_value={"items":[{"data":"2027-01-01T18:00:00-03:00"}]}):
            with self.assertRaises(ErroFluxo):
                studio_servicos._publicar({"episodio":"ep","agenda_id":"dia-1",
                                            "agendar_em":"2027-01-02T21:00:00Z","confirmado":True})
        modulo.return_value.post.assert_not_called()
