"""Fase 2: Colar do chat, produção em lote, horário de início, legendas e CREDITOS.txt."""
import unittest
from datetime import datetime
from unittest import mock

from motor import painel
from motor.colar_chat import metadados_validos, separar
from motor.estilos_video import LEGENDAS, opcoes, resolver
from motor.publicacao import arquivo_creditos
from motor.util import ErroFluxo

RESPOSTA = """Claro! Aqui está o seu roteiro.

**Título:** Por que os navios de aço não afundam?

**Títulos alternativos:**
1. O segredo dos navios de aço
2. "Como 200 mil toneladas flutuam"

## Roteiro

[MÚSICA DE ABERTURA]

NARRADOR: Imagine um bloco de aço do tamanho de um prédio. Ele deveria afundar, certo?

Mas os navios modernos pesam centenas de milhares de toneladas e mesmo assim flutuam.

(pausa)

O segredo está na água que eles empurram para o lado, um princípio de dois mil anos.

**Descrição:**
Neste vídeo você vai entender o princípio de Arquimedes.
00:00 Introdução
01:20 O empuxo

**Tags:** navios, física, arquimedes, #ciência
"""


class TestColarChat(unittest.TestCase):
    def test_separa_roteiro_e_metadados(self):
        r = separar(RESPOSTA)
        self.assertEqual(r["paragrafos"], 3)
        self.assertTrue(r["roteiro"].startswith("Imagine um bloco de aço"))
        self.assertNotIn("NARRADOR", r["roteiro"])
        self.assertNotIn("MÚSICA", r["roteiro"])
        self.assertNotIn("pausa", r["roteiro"])
        self.assertEqual(r["titulos"], ["Por que os navios de aço não afundam?", "O segredo dos navios de aço",
                                        "Como 200 mil toneladas flutuam"])
        self.assertIn("Arquimedes", r["descricao"])
        self.assertEqual(r["tags"], ["navios", "física", "arquimedes", "ciência"])
        self.assertEqual([c["tempo"] for c in r["capitulos"]], ["00:00", "01:20"])
        self.assertEqual(r["avisos"], [])

    def test_texto_sem_rotulos_vira_roteiro(self):
        texto = "Primeiro parágrafo com várias palavras.\n\nSegundo parágrafo com várias palavras.\n\nTerceiro parágrafo aqui."
        r = separar(texto)
        self.assertEqual(r["paragrafos"], 3)
        self.assertEqual(r["titulos"], [])

    def test_avisa_roteiro_curto_e_recusa_vazio(self):
        self.assertTrue(separar("Só um parágrafo com algumas palavras.")["avisos"])
        with self.assertRaises(ErroFluxo):
            separar("   ")

    def test_metadados_respeitam_limites(self):
        m = metadados_validos({"titulos": ["x" * 150, "", "B"], "descricao": "d", "tags": ["a"] * 50, "lixo": 1})
        self.assertEqual(len(m["titulos"][0]), 100)
        self.assertEqual(len(m["tags"]), 40)
        self.assertNotIn("lixo", m)
        self.assertEqual(metadados_validos({}), {})


class TestLoteEHorario(unittest.TestCase):
    def test_proxima_hora(self):
        base = datetime(2026, 12, 1, 22, 0).astimezone()
        self.assertEqual(painel.proxima_hora("23:00", base).hour, 23)
        amanha = painel.proxima_hora("07:05", base)
        self.assertEqual((amanha.day, amanha.hour, amanha.minute), (2, 7, 5))
        for ruim in ("25:00", "7h", "", "12:60"):
            with self.assertRaises(ErroFluxo):
                painel.proxima_hora(ruim, base)

    def test_lote_continua_depois_de_um_erro(self):
        servidor = painel.Painel.__new__(painel.Painel)
        chamadas = []

        def falso(d):
            chamadas.append(d)
            if d.get("tema") == "ruim":
                raise ErroFluxo("escolha um canal")
            return {"episodio": d["tema"], "id": "x", "titulo": d["tema"]}

        with mock.patch.object(servidor, "_produzir", side_effect=falso, create=True):
            r = servidor._produzir_lote({"comum": {"canal": "c", "iniciar_as": "23:00"},
                                         "itens": [{"tema": "a"}, {"tema": "ruim"}, {"tema": "b", "canal": "d"}, "x"]})
        self.assertEqual([c["episodio"] for c in r["criados"]], ["a", "b"])
        self.assertEqual([e["item"] for e in r["erros"]], [2, 4])
        self.assertEqual(chamadas[2]["canal"], "d")
        self.assertEqual(chamadas[0]["iniciar_as"], "23:00")

    def test_lote_vazio_ou_grande_demais(self):
        servidor = painel.Painel.__new__(painel.Painel)
        with self.assertRaises(ErroFluxo):
            servidor._produzir_lote({"itens": []})
        with self.assertRaises(ErroFluxo):
            servidor._produzir_lote({"itens": [{"tema": "t"}] * (painel.LIMITE_LOTE + 1)})


class TestLegendas(unittest.TestCase):
    def test_estilos_de_legenda(self):
        self.assertEqual(LEGENDAS, ("canal", "bloco", "palavra", "discreta", "desligada"))
        self.assertEqual(opcoes({"legenda": "palavra"})["legenda"], "palavra")
        with self.assertRaises(ErroFluxo):
            opcoes({"legenda": "neon"})
        perfil = {"legendas": {"ativas": True, "modo": "bloco", "negrito": False}}
        palavra = resolver(perfil, {}, {"estilo_video": {"legenda": "palavra"}})
        self.assertEqual(palavra["legendas"]["modo"], "palavra")
        desligada = resolver(perfil, {}, {"estilo_video": {"legenda": "desligada"}})
        self.assertFalse(desligada["legendas"]["ativas"])


class TestCreditos(unittest.TestCase):
    def test_creditos_por_midia_usada(self):
        midia = {"itens": {"pb_1": {"provedor": "pixabay", "autor": "Ana", "licenca": "Pixabay", "pagina": "https://p/1"},
                           "nao_usado": {"provedor": "pexels", "autor": "Zé"}}}
        tl = {"video": [{"tipo": "clipe", "fonte": "pb_1", "inicio": 0, "fim": 3},
                        {"tipo": "clipe", "fonte": "ia_x", "inicio": 3, "fim": 5},
                        {"tipo": "motion", "inicio": 5, "fim": 8, "midias": {"fundo": {"fonte": "pb_1"}}}]}
        txt = arquivo_creditos("Vídeo", midia, tl)
        self.assertIn("[pb_1] Pixabay", txt)
        self.assertIn("Autor: Ana", txt)
        self.assertIn("0:00–0:03, 0:05–0:08", txt)
        self.assertIn("[ia_x] Imagem gerada por IA", txt)
        self.assertNotIn("Zé", txt)


if __name__ == "__main__":
    unittest.main()
