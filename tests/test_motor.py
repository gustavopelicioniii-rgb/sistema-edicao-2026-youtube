"""Testes das partes puras do motor (sem mídia). Rode: .venv\\Scripts\\python -m unittest discover tests"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from motor.episodio import carregar_perfil  # noqa: E402
from motor.legendas import agrupar, alinhar_ao_roteiro, gerar_ass  # noqa: E402
from motor.montagem import _fatias, _parse_diretiva, ancorar_paragrafos, ler_roteiro  # noqa: E402
from motor.util import PERFIS, cor_ass, mesclar  # noqa: E402
from motor.enquadramento import decidir, expressao_x  # noqa: E402


def palavras(texto, passo=0.4):
    return [{"p": w, "inicio": i * passo, "fim": i * passo + passo * 0.8} for i, w in enumerate(texto.split())]


class TestPerfis(unittest.TestCase):
    def test_perfis_de_exemplo_carregam_e_herdam_base(self):
        for nome in ("games-comparacao", "documentario-en", "cortes-conversa", "compilacao-acao"):
            p = carregar_perfil(nome)
            for chave in ("idioma", "formato", "identidade", "ritmo", "legendas", "audio", "motion"):
                self.assertIn(chave, p)
            self.assertIn("transicao_s", p["ritmo"])  # herdado do _base
        self.assertNotEqual(carregar_perfil("games-comparacao")["identidade"]["cor_primaria"],
                            carregar_perfil("documentario-en")["identidade"]["cor_primaria"])

    def test_perfil_inexistente(self):
        with self.assertRaises(Exception):
            carregar_perfil("nao-existe")

    def test_motor_nao_tem_conteudo_de_canal(self):
        raiz = PERFIS.parent
        proibidos = ["GTA", "Trailer", "Leonida", "Apollo", "#ff2bd6", "#d9b25f"]
        fontes = list((raiz / "motor").glob("*.py")) + list((raiz / "motion" / "src").glob("*.tsx"))
        for f in fontes:
            txt = f.read_text(encoding="utf-8")
            for termo in proibidos:
                self.assertNotIn(termo, txt, f"{termo} encontrado em {f.name}")

    def test_mesclar(self):
        self.assertEqual(mesclar({"a": {"b": 1, "c": 2}}, {"a": {"c": 3}}), {"a": {"b": 1, "c": 3}})


class TestRoteiro(unittest.TestCase):
    def test_diretivas(self):
        d = _parse_diretiva("@comparar: A | B ; esquerda=t1@11.3 ; titulo=X")
        self.assertEqual(d["nome"], "comparar")
        self.assertEqual(d["args"], ["A", "B"])
        self.assertEqual(d["kv"]["esquerda"], "t1@11.3")

    def test_ler_roteiro_associa_diretiva_ao_paragrafo_seguinte(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "r.txt"
            p.write_text("// comentário\nPrimeiro parágrafo.\n\n@data: 1969 | Evento\nSegundo parágrafo.\n",
                         encoding="utf-8")
            pars = ler_roteiro(p)
        self.assertEqual(len(pars), 2)
        self.assertEqual(pars[0]["diretivas"], [])
        self.assertEqual(pars[1]["diretivas"][0]["nome"], "data")

    def test_ancoragem_usa_palavras(self):
        pars = [{"texto": "um dois tres"}, {"texto": "quatro cinco seis"}]
        w = palavras("um dois tres quatro cinco seis", passo=1.0)
        self.assertEqual(ancorar_paragrafos(pars, w, 6.0), [0.0, 3.0])

    def test_ancoragem_sem_transcricao_e_proporcional(self):
        pars = [{"texto": "a b"}, {"texto": "c d"}]
        self.assertEqual(ancorar_paragrafos(pars, [], 10.0), [0.0, 5.0])


class TestRitmo(unittest.TestCase):
    def test_fatias_cobrem_intervalo_e_respeitam_minimo(self):
        ritmo = {"take_medio_s": 2.0, "take_min_s": 1.0, "take_max_s": 3.0, "variacao": [1.0, 0.8, 1.25]}
        f = _fatias(0.0, 11.3, ritmo, [])
        self.assertAlmostEqual(f[0][0], 0.0)
        self.assertAlmostEqual(f[-1][1], 11.3)
        for (a, b), (c, _) in zip(f, f[1:]):
            self.assertAlmostEqual(b, c)
        self.assertTrue(all(b - a >= 1.0 - 1e-6 for a, b in f))


class TestLegendas(unittest.TestCase):
    def test_alinhamento_corrige_grafia_e_mantem_tempos(self):
        w = palavras("as poores decisões da sua")
        out, frac = alinhar_ao_roteiro(w, "as piores decisões da sua")
        self.assertEqual(out[1]["p"], "piores")
        self.assertEqual(out[1]["inicio"], w[1]["inicio"])
        self.assertGreater(frac, 0.9)

    def test_alinhamento_com_numero_diferente_de_palavras(self):
        w = palavras("canal oficial do monsteriano publicado")
        out, _ = alinhar_ao_roteiro(w, "canal oficial do Monster Jam, publicado")
        self.assertEqual([x["p"] for x in out], ["canal", "oficial", "do", "Monster", "Jam,", "publicado"])
        self.assertAlmostEqual(out[3]["inicio"], w[3]["inicio"])
        self.assertAlmostEqual(out[4]["fim"], w[3]["fim"])

    def test_agrupar_quebra_em_fim_de_frase(self):
        g = agrupar(palavras("Oi. Tudo bem com você?"), 40)
        self.assertEqual([x["p"] for x in g[0]], ["Oi."])

    def test_gerar_ass(self):
        estilo = carregar_perfil("games-comparacao")["legendas"]
        with tempfile.TemporaryDirectory() as d:
            p = gerar_ass(palavras("uma frase curta"), estilo, 1920, 1080, Path(d) / "x.ass")
            txt = p.read_text(encoding="utf-8")
        self.assertIn("PlayResX: 1920", txt)
        self.assertEqual(txt.count("Dialogue:"), 3)  # modo palavra: um evento por palavra

    def test_cor_ass(self):
        self.assertEqual(cor_ass("#ff8000"), "&H000080FF")


class TestYoutube(unittest.TestCase):
    def test_links_com_trechos(self):
        from motor.episodio import Episodio
        from motor.fontes import ler_links
        with tempfile.TemporaryDirectory() as d:
            ep = Episodio(Path(d))
            ep.links.write_text("# c\nhttps://y/a | 0:05-0:20, 1:02:03-1:02:10\nhttps://y/b\n", encoding="utf-8")
            lk = ler_links(ep, com_trechos=True)
            self.assertEqual(ler_links(ep), ["https://y/a", "https://y/b"])
        self.assertEqual(lk[0]["trechos"], [(5.0, 20.0), (3723.0, 3730.0)])
        self.assertEqual(lk[1]["trechos"], [])

    def test_picos_sem_sobreposicao(self):
        from motor.youtube import _picos
        hm = [{"start_time": i, "end_time": i + 1, "value": v} for i, v in enumerate([0.1, 0.9, 1.0, 0.2, 0.8])]
        p = _picos(hm, n=3, largura=2.0)
        centros = [x["centro"] for x in p]
        self.assertTrue(all(abs(a - b) >= 2.0 for a, b in zip(centros, centros[1:])))

    def test_vtt_remove_repeticao(self):
        from motor.youtube import _vtt
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.vtt"
            p.write_text("WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nola <c>mundo</c>\n\n"
                         "00:00:02.000 --> 00:00:03.000\nola mundo\nde novo\n", encoding="utf-8")
            self.assertEqual([x["texto"] for x in _vtt(p)], ["ola mundo", "de novo"])


CFG_ROSTO = carregar_perfil("cortes-conversa")["vertical"]["rosto"]


def trilha(cx, falando, dur=8.0, passo=0.1):
    """Rosto parado em cx; boca mexe quando falando(t) é verdadeiro."""
    return [(round(i * passo, 2), {"cx": cx, "cy": 0.4, "w": 0.12, "h": 0.2,
                                   "boca": 1.0 if falando(i * passo) else 0.05})
            for i in range(int(dur / passo))]


class TestEnquadramento(unittest.TestCase):
    def test_segue_quem_fala_com_histerese(self):
        tr = {"r1": trilha(0.25, lambda t: t < 4), "r2": trilha(0.75, lambda t: t >= 4)}
        tre = decidir(tr, 8.0, None, CFG_ROSTO, 0.316)
        self.assertEqual([t["rosto"] for t in tre], ["r1", "r2"])
        self.assertAlmostEqual(tre[0]["cx"], 0.25)
        # a troca é confirmada após min_troca_s, mas o corte volta para o início da fala
        self.assertGreaterEqual(tre[1]["inicio"], 4.0)
        self.assertLessEqual(tre[1]["inicio"], 4.0 + CFG_ROSTO["janela_s"])

    def test_piscada_curta_nao_troca(self):
        tr = {"r1": trilha(0.25, lambda t: True), "r2": trilha(0.75, lambda t: 3.0 <= t < 3.4)}
        tre = decidir(tr, 8.0, None, CFG_ROSTO, 0.316)
        self.assertEqual([t["rosto"] for t in tre], ["r1"])

    def test_rosto_pequeno_nao_define_quadro(self):
        tr = {"r1": [(t, {**r, "w": 0.04}) for t, r in trilha(0.85, lambda t: True)]}
        tre = decidir(tr, 8.0, None, CFG_ROSTO, 0.316)
        self.assertIsNone(tre[0]["cx"])
        self.assertIn("pequenos", tre[0]["motivo"])

    def test_sem_rosto(self):
        tre = decidir({}, 5.0, None, CFG_ROSTO, 0.316)
        self.assertIsNone(tre[0]["cx"])
        self.assertIsNone(expressao_x(tre, 3414, 1080, "corte", 0.3))

    def test_expressao_x_por_trechos(self):
        tre = [{"inicio": 0.0, "fim": 4.0, "cx": 0.25}, {"inicio": 4.0, "fim": 8.0, "cx": 0.75}]
        e = expressao_x(tre, 3414, 1080, "corte", 0.3)
        self.assertEqual(e, "if(lt(t,4.000),314,2020)")
        # cx extremo é limitado à borda do quadro
        self.assertEqual(expressao_x([{"inicio": 0, "fim": 1, "cx": 0.99}], 3414, 1080, "corte", 0), "2334")
        self.assertIn("(t-4.000)/0.300", expressao_x(tre, 3414, 1080, "suave", 0.3))


if __name__ == "__main__":
    unittest.main()


class TestEfeitos(unittest.TestCase):
    def test_movimento_vazio_e_desconhecido(self):
        from motor.efeitos import filtro_movimento
        self.assertEqual(filtro_movimento(None, 1920, 1080, 3), "")
        self.assertEqual(filtro_movimento("nenhum", 1920, 1080, 3), "")
        with self.assertRaises(ValueError):
            filtro_movimento("girar", 1920, 1080, 3)

    def test_movimento_termina_no_tamanho_do_quadro(self):
        from motor.efeitos import MOVIMENTOS, filtro_movimento
        for m in MOVIMENTOS[1:]:
            f = filtro_movimento(m, 1920, 1080, 3.0)
            self.assertTrue(f.endswith("scale=1920:1080:flags=lanczos,setsar=1"), m)

    def test_atempo_encadeia_fora_da_faixa(self):
        from motor.efeitos import atempo
        self.assertEqual(atempo(1.5), "atempo=1.5000")
        self.assertEqual(atempo(3.0), "atempo=2.0,atempo=1.5000")
        self.assertEqual(atempo(0.25), "atempo=0.5,atempo=0.5000")

    def test_atribuir_rodizio_velocidade_e_flash(self):
        from motor.efeitos import atribuir
        itens = [{"tipo": "clipe", "inicio": 0}, {"tipo": "motion", "inicio": 1},
                 {"tipo": "clipe", "inicio": 2}, {"tipo": "clipe", "inicio": 3, "movimento": "punch"}]
        atribuir(itens, {"movimentos": ["zoom_in", "zoom_out"], "velocidade": 1.5, "flash_apos_motion": True})
        self.assertEqual(itens[0]["movimento"], "zoom_in")
        self.assertEqual(itens[2]["movimento"], "zoom_out")
        self.assertEqual(itens[3]["movimento"], "punch")  # não sobrescreve a edição manual
        self.assertTrue(itens[2]["flash"])
        self.assertNotIn("flash", itens[0])
        self.assertEqual(itens[3]["velocidade"], 1.5)
