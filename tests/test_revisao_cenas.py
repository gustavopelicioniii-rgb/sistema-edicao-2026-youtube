"""Pacote 1: revisar cenas antes do render, IA automática nas cenas fracas e o status "revisar"."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from motor import revisao_cenas as rc
from motor.episodio import PERFIL_BASE, Episodio
from motor.estilos_video import opcoes, resolver
from motor.montagem import montar
from motor.util import ErroFluxo, gravar_json, ler_json, mesclar
from tests.test_direcao_visual import transcricao

TEXTO = ("Um navio de carga moderno atravessa o oceano levando produtos.\n\n"
         "Um parafuso de aço afunda na hora quando cai na água do mar.")


def _jpg(destino: Path) -> Path:
    from PIL import Image
    destino.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (64, 36), "purple").save(destino, "JPEG")
    return destino


class BaseCenas(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.ep = Episodio(Path(pasta.name))
        self.ep.garantir_pastas()
        gravar_json(self.ep.pasta / "episodio.json", {"perfil": "estudio-teste"})
        fontes, planos = {}, []
        for fid in ("navio", "mar"):
            arq = self.ep.fontes_dir / f"{fid}.mp4"
            arq.touch()
            fontes[fid] = {"caminho": str(arq), "duracao": 60, "origem": "local"}
            planos += [{"fonte": fid, "plano": i, "inicio": i * 6, "fim": (i + 1) * 6, "dur": 6, "lum": 64} for i in range(10)]
        gravar_json(self.ep.trabalho / "fontes.json", fontes)
        gravar_json(self.ep.trabalho / "planos.json", planos)
        self.ep.roteiro.write_text(TEXTO, encoding="utf-8")
        self.palavras = transcricao((TEXTO.split("\n\n")[0], .2, .4), (TEXTO.split("\n\n")[1], 4.6, .4))
        self.ep.narracao.touch()
        gravar_json(self.ep.trabalho / "transcricao.json", {"palavras": self.palavras})
        self.perfil = resolver(mesclar(PERFIL_BASE, {"nome": "estudio-teste", "idioma": "pt", "efeitos": {"movimentos": []},
                                                     "ritmo": {"take_medio_s": 3, "take_min_s": 1.5, "take_max_s": 4,
                                                               "variacao": [1], "alinhar_cortes_a_palavras": False}}),
                               {}, {"estilo_video": opcoes({"estilo": "canal"})})
        with patch("motor.montagem.duracao", return_value=9.5), redirect_stdout(io.StringIO()):
            self.tl = montar(self.ep, self.perfil, usar_clip=False)
        self.tl["video"][1]["revisar"] = True
        self.tl["video"][1]["confianca"] = 0.18
        gravar_json(self.ep.timeline, self.tl)
        # o perfil do episódio em disco precisa existir para ep.perfil(); usamos o do teste
        self.p_perfil = patch.object(Episodio, "perfil", lambda s, n=None: self.perfil)
        self.p_perfil.start()
        self.addCleanup(self.p_perfil.stop)
        self.p_clip = patch("motor.analise._clip", side_effect=RuntimeError("sem CLIP no teste"))
        self.p_clip.start()
        self.addCleanup(self.p_clip.stop)


class TestEstadoETroca(BaseCenas):
    def test_estado_lista_cenas_com_frase_e_fraca(self):
        e = rc.estado(self.ep)
        self.assertEqual(e["estado"], "pronta")
        self.assertEqual(len(e["cenas"]), len(self.tl["video"]))
        fraca = e["cenas"][1]
        self.assertTrue(fraca["fraca"])
        self.assertEqual(e["fracas"], 1)
        self.assertTrue(e["cenas"][0]["frase"].startswith("Um navio"))

    def test_trocar_marca_manual_e_tira_o_alerta(self):
        alvo = self.tl["video"][1]
        nova = "mar" if alvo["fonte"] == "navio" else "navio"
        with redirect_stdout(io.StringIO()):
            item = rc.trocar(self.ep, alvo["id"], nova, 12.0)
        self.assertEqual((item["fonte"], item["entrada"], item["selecao"], item["revisar"]), (nova, 12.0, "manual", False))
        self.assertTrue((self.ep.trabalho / "timeline_anterior.json").exists())
        self.assertEqual(rc.estado(self.ep)["fracas"], 0)
        with self.assertRaises(ErroFluxo):
            rc.trocar(self.ep, "nao-existe", "mar", 0)

    def test_aprovar_vale_para_a_montagem_aprovada(self):
        self.assertFalse(rc.aprovada(self.ep))
        rc.aprovar(self.ep)
        self.assertTrue(rc.aprovada(self.ep))
        self.assertEqual(rc.estado(self.ep)["estado"], "aprovada")
        with redirect_stdout(io.StringIO()):
            rc.trocar(self.ep, self.tl["video"][0]["id"], "mar", 30.0)
        self.assertFalse(rc.aprovada(self.ep))  # mexeu depois de aprovar: precisa aprovar de novo


class TestImagemNova(BaseCenas):
    def falso(self, ep, perfil, consulta, destino):
        return _jpg(destino), "gerada por IA (teste)"

    def test_gerar_ia_registra_fonte_e_troca_a_cena(self):
        alvo = self.tl["video"][1]
        with patch.object(rc, "_gerar_imagem", side_effect=self.falso), redirect_stdout(io.StringIO()):
            item = rc.gerar_ia(self.ep, alvo["id"])
        fid = item["fonte"]
        self.assertTrue(fid.startswith("ia_"))
        fontes = ler_json(self.ep.trabalho / "fontes.json")
        self.assertTrue(Path(fontes[fid]["caminho"]).is_file())
        self.assertGreaterEqual(fontes[fid]["duracao"], item["saida"])
        midia = ler_json(self.ep.trabalho / "midia.json")
        self.assertTrue(midia["itens"][fid]["gerada_por_ia"])
        cena = next(c for c in rc.estado(self.ep)["cenas"] if c["id"] == alvo["id"])
        self.assertEqual((cena["origem"], cena["fraca"]), ("ia", False))

    def test_usar_imagem_sua(self):
        from PIL import Image
        buf = io.BytesIO()
        Image.new("RGB", (80, 45), "orange").save(buf, "PNG")
        with redirect_stdout(io.StringIO()):
            item = rc.usar_imagem(self.ep, self.tl["video"][0]["id"], buf.getvalue(), "foto.png")
        self.assertTrue(item["fonte"].startswith("us_"))
        with self.assertRaises(ErroFluxo):
            rc.usar_imagem(self.ep, self.tl["video"][0]["id"], b"isso nao e imagem")


class TestSubstituirFracas(BaseCenas):
    def test_troca_so_as_fracas_e_respeita_limite_e_origem(self):
        tl = json.loads(json.dumps(self.tl))
        tl["video"][0]["confianca"] = 0.1
        with patch.object(rc, "_ia_disponivel", return_value="cloudflare"), \
                patch.object(rc, "_gerar_imagem", side_effect=lambda ep, p, c, d: (_jpg(d), "IA")), \
                redirect_stdout(io.StringIO()):
            limitado = rc.substituir_fracas(self.ep, mesclar(self.perfil, {"estudio": {"midia": {"ia_automatica_max": 1}}}),
                                            json.loads(json.dumps(tl)))
            completo = rc.substituir_fracas(self.ep, self.perfil, json.loads(json.dumps(tl)))
        self.assertEqual(sum(1 for i in limitado["video"] if i.get("ia_automatica")), 1)
        self.assertEqual(limitado["video"][0]["selecao"], "ia")  # a mais fraca primeiro
        trocadas = [i for i in completo["video"] if i.get("ia_automatica")]
        self.assertEqual(len(trocadas), 2)
        self.assertEqual(completo["para_revisar"], [])
        so_suas = mesclar(self.perfil, {"estudio": {"midia": {"mistura": {"imagens_pct": 50, "origem_imagens": "usuario"}}}})
        desligada = mesclar(self.perfil, {"estudio": {"midia": {"ia_automatica": False}}})
        with patch.object(rc, "_ia_disponivel", return_value="cloudflare"), patch.object(rc, "_gerar_imagem") as g:
            for perfil in (so_suas, desligada):
                self.assertFalse(any(i.get("ia_automatica") for i in rc.substituir_fracas(self.ep, perfil, json.loads(json.dumps(tl)))["video"]))
            g.assert_not_called()

    def test_sem_gerador_mantem_e_avisa(self):
        with patch.object(rc, "_ia_disponivel", return_value=None), redirect_stdout(io.StringIO()) as saida:
            tl = rc.substituir_fracas(self.ep, self.perfil, json.loads(json.dumps(self.tl)))
        self.assertIn("não há gerador", saida.getvalue())
        self.assertEqual(tl["video"][1]["fonte"], self.tl["video"][1]["fonte"])


class TestStatus(BaseCenas):
    def test_status_revisar_ate_aprovar(self):
        from motor import painel
        rc.ativar(self.ep)
        gravar_json(self.ep.trabalho / "producao.json", {"etapas": {
            "timeline": {"status": "ok", "quando": "2026-12-04 10:00:00"},
            "render": {"status": "ok", "quando": "2026-12-03 10:00:00"},
            "verificar": {"status": "ok", "quando": "2026-12-03 10:01:00"}}})
        self.assertEqual(painel.status_episodio(self.ep.pasta, None), ("revisar", "timeline"))
        rc.aprovar(self.ep)
        self.assertEqual(painel.status_episodio(self.ep.pasta, None)[0], "pronto")


if __name__ == "__main__":
    unittest.main()
