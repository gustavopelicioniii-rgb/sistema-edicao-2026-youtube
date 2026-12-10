"""Ponte Meta AI: pedido -> você baixa a imagem -> a vigia entrega à cena ou vira thumbnail. Sem login nem automação."""
import io
import os
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from motor import ponte_meta as pm
from motor.util import ErroFluxo, ler_json
from tests.test_revisao_cenas import BaseCenas


def _png(destino: Path, cor="teal", quando: float | None = None) -> Path:
    from PIL import Image
    Image.new("RGB", (120, 68), cor).save(destino, "PNG")
    if quando is not None:
        os.utime(destino, (quando, quando))
    return destino


class BaseMeta(BaseCenas):
    def setUp(self):
        super().setUp()
        raiz = Path(self.ep.pasta).parent
        self.downloads = Path(tempfile.mkdtemp(dir=raiz))
        self.vigiada = Path(tempfile.mkdtemp(dir=raiz))
        for alvo in (patch.object(pm, "ARQ", self.downloads / ".pedidos" / "meta.json"), patch.object(pm, "EPISODIOS", raiz),
                     patch("motor.ponte_flow.pasta_vigiada", lambda: self.vigiada)):
            alvo.start()
            self.addCleanup(alvo.stop)
        self.pastas = [self.vigiada, self.downloads]


class TestPedidos(BaseMeta):
    def test_prompt_da_cena_e_da_thumbnail(self):
        cena = self.tl["video"][1]["id"]
        p = pm.pedir(self.ep, "cena", cena)
        self.assertEqual((p["status"], p["url"]), ("aguardando", pm.META_URL))
        self.assertIn("horizontal 16:9", p["prompt"])
        frase = next(c["frase"] for c in __import__("motor.revisao_cenas").revisao_cenas.estado(self.ep)["cenas"] if c["id"] == cena)
        self.assertIn(frase.rstrip(". "), p["prompt"])  # sem @busca: usa a frase dita
        self.assertNotIn("..", p["prompt"])
        t = pm.pedir(self.ep, "thumbnail", texto="Navios flutuam")
        self.assertIn('"NAVIOS FLUTUAM"', t["prompt"])
        # pedir de novo para a mesma cena substitui o anterior
        pm.pedir(self.ep, "cena", cena, descricao="a steel screw sinking")
        self.assertEqual(len([x for x in pm.pendentes(self.ep.nome) if x["alvo"] == "cena"]), 1)
        with self.assertRaises(ErroFluxo):
            pm.pedir(self.ep, "audio")

    def test_expira_e_cancela(self):
        p = pm.pedir(self.ep, "thumbnail", texto="X")
        self.assertEqual(pm.cancelar(p["id"])["status"], "cancelado")
        q = pm.pedir(self.ep, "thumbnail", texto="Y")
        with patch.object(pm.time, "time", return_value=q["criado"] + pm.EXPIRA_S + 1):
            self.assertEqual(pm.pendentes(self.ep.nome), [])


class TestChegada(BaseMeta):
    def test_imagem_nova_vai_para_a_cena_e_sai_da_pasta(self):
        cena = self.tl["video"][1]["id"]
        antiga = _png(self.downloads / "antiga.png", "red", time.time() - 3600)  # já estava lá: nunca é usada
        p = pm.pedir(self.ep, "cena", cena)
        nova = _png(self.downloads / "meta-ai-image.png", "blue", p["criado"] + 5)
        with patch.object(pm.time, "time", return_value=p["criado"] + 30), redirect_stdout(io.StringIO()):
            entregues = pm.verificar(self.pastas)
        self.assertEqual(len(entregues), 1)
        self.assertFalse(nova.exists())
        self.assertTrue(antiga.exists())
        self.assertTrue((self.vigiada / "_importados" / self.ep.nome / "meta-ai-image.png").exists())
        item = next(i for i in ler_json(self.ep.timeline)["video"] if i["id"] == cena)
        midia = ler_json(self.ep.trabalho / "midia.json")["itens"][item["fonte"]]
        self.assertEqual((midia["provedor"], midia["gerada_por_ia"]), ("meta", True))
        self.assertEqual(pm.pendentes(self.ep.nome), [])

    def test_sem_pedido_nada_acontece_e_episodio_ocupado_espera(self):
        _png(self.downloads / "qualquer.png", quando=time.time() - 10)
        self.assertEqual(pm.verificar(self.pastas), [])
        p = pm.pedir(self.ep, "cena", self.tl["video"][0]["id"])
        arq = _png(self.downloads / "x.png", quando=p["criado"] + 2)
        with patch.object(pm.time, "time", return_value=p["criado"] + 20):
            self.assertEqual(pm.verificar(self.pastas, ocupado=lambda ep: True), [])
        self.assertTrue(arq.exists())

    def test_thumbnail_vira_opcao(self):
        p = pm.pedir(self.ep, "thumbnail", texto="Navios")
        _png(self.vigiada / "thumb.png", "orange", p["criado"] + 1)
        with patch.object(pm.time, "time", return_value=p["criado"] + 20), redirect_stdout(io.StringIO()):
            pm.verificar(self.pastas)
        thumb = self.ep.saida / "thumbnail_meta_1.jpg"
        self.assertTrue(thumb.is_file())
        from PIL import Image
        self.assertEqual(Image.open(thumb).size, (1280, 720))
        self.assertEqual(ler_json(self.ep.saida / "thumbnails.json")[-1]["origem"], "meta")


if __name__ == "__main__":
    unittest.main()
