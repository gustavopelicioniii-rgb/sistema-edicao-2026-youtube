import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from motor.edicao import validar_timeline
from motor.episodio import Episodio, PERFIL_BASE
from motor.estilos_video import opcoes, resolver
from motor.habilidades import preparar_item
from motor.montagem import Seletor, montar
from motor.util import gravar_json, mesclar


def transcricao(*blocos):
    return [{"p": p, "inicio": round(inicio + i * passo, 3), "fim": round(inicio + (i + 1) * passo, 3)}
            for texto, inicio, passo in blocos for i, p in enumerate(texto.split())]


class DirecaoVisual(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.ep = Episodio(Path(pasta.name))
        self.ep.garantir_pastas()
        gravar_json(self.ep.pasta / "episodio.json", {"perfil": "estudio-teste"})
        self.fontes = {
            "acervo": {"duracao": 120, "origem": "youtube",
                       "titulo_original": "Bonde em circulação"},
            "cidade": {"duracao": 120, "origem": "local"},
            "ia_cidade": {"duracao": 120, "origem": "local"},
        }
        planos = []
        for fid, ficha in self.fontes.items():
            arquivo = self.ep.fontes_dir / f"{fid}.mp4"
            arquivo.touch()
            ficha["caminho"] = str(arquivo)
            planos.extend({"fonte": fid, "plano": i, "inicio": i * 12, "fim": (i + 1) * 12,
                           "dur": 12, "lum": 64} for i in range(10))
        gravar_json(self.ep.trabalho / "fontes.json", self.fontes)
        gravar_json(self.ep.trabalho / "planos.json", planos)
        self.perfil = mesclar(PERFIL_BASE, {
            "nome": "estudio-teste", "idioma": "pt", "efeitos": {"movimentos": []},
            "ritmo": {"take_medio_s": 4, "take_min_s": 1.5, "take_max_s": 6,
                      "variacao": [1], "alinhar_cortes_a_palavras": False},
        })

    def montar(self, estilo="canal", palavras=None, duracao=41, *, audio_fontes=None):
        if palavras is not None:
            self.ep.narracao.touch()
            gravar_json(self.ep.trabalho / "transcricao.json", {"palavras": palavras})
        perfil = resolver(self.perfil, {}, {"estilo_video": opcoes({"estilo": estilo})})
        if audio_fontes is not None:
            perfil = mesclar(perfil, {"audio": {"audio_das_fontes_db": audio_fontes}})
        with patch("motor.montagem.duracao", return_value=duracao):
            timeline = montar(self.ep, perfil, usar_clip=False)
        validar_timeline(timeline, self.fontes, self.ep)
        return timeline

    def automaticos(self, timeline):
        return {i["habilidade"]: i for i in timeline["video"] if i.get("direcao_visual")}

    def test_explicador_sincroniza_empuxo_cronologia_e_quantidade_com_transcricao(self):
        empuxo = ("Há duas forças atuando. Quando o navio flutua, o empuxo equilibra o peso do navio. "
                  "A força vem da água.")
        historia = ("Em 1901, o primeiro protótipo foi testado. Em 1903, o novo modelo entrou em operação. "
                    "A equipe acompanhou a mudança por vários meses.")
        numero = "O navio leva mais de 200 mil toneladas de carga durante uma viagem longa."
        palavras = transcricao((empuxo, .6, .4), (historia, 12, .43), (numero, 28, .25))
        self.ep.roteiro.write_text("\n\n".join([empuxo, historia, numero.replace("200", "300")]), encoding="utf-8")

        tl = self.montar("explicador-visual", palavras)
        cenas = self.automaticos(tl)
        self.assertEqual(tl["versao"], 1)
        self.assertEqual(tl["direcao_visual"], {
            "versao": 1, "estilo": "explicador-visual", "motor": "algoritmo",
        })
        self.assertEqual(set(cenas), {"empuxo", "linha_do_tempo", "numero_grande"})
        diagrama = cenas["empuxo"]
        self.assertEqual(diagrama["template"], "DiagramaEmpuxo")
        self.assertEqual(diagrama["props"]["contexto"], "empuxo equilibra o peso")
        ancora_empuxo = next(w["inicio"] for w in palavras if w["p"] == "empuxo")
        self.assertEqual(diagrama["direcao_visual"]["ancora_s"], ancora_empuxo)
        self.assertLessEqual(diagrama["inicio"], ancora_empuxo)
        self.assertLess(ancora_empuxo - diagrama["inicio"], .35)
        cronologia = cenas["linha_do_tempo"]
        self.assertEqual(cronologia["props"]["marcos"], [
            {"data": "1901", "texto": "o primeiro protótipo foi testado"},
            {"data": "1903", "texto": "o novo modelo entrou em operação"},
        ])
        self.assertEqual(cronologia["direcao_visual"]["evidencia"]["origem"], "transcricao")
        destaque = cenas["numero_grande"]
        self.assertEqual(destaque["props"]["rotulo"], "mais de 200 mil toneladas")
        self.assertEqual(destaque["props"]["valor"], 200_000)
        ancora = next(w["inicio"] for w in palavras if w["p"] == "mais")
        self.assertAlmostEqual(destaque["inicio"] + destaque["props"]["entrada_texto_s"], ancora)
        self.assertEqual(tl["duracao"], self.montar(palavras=palavras)["duracao"])
        for cena in cenas.values():
            self.assertEqual(preparar_item(cena, self.fontes)["template"], cena["template"])

    def test_corte_rapido_leva_o_numero_para_o_take_seguinte(self):
        # no Explicador dinâmico (takes de ~2,3 s) o número é dito no fim de um take: sem adiar, ele se perdia
        from motor import direcao_visual
        texto = ("Hoje um navio moderno duzentas mil toneladas e mesmo assim ele continua flutuando "
                 "no mar aberto sem nenhum problema.")
        palavras = transcricao((texto, .3, .38))
        self.ep.roteiro.write_text(texto, encoding="utf-8")
        destaque = self.automaticos(self.montar("explicador-dinamico", palavras, duracao=10)).get("numero_grande")
        self.assertIsNotNone(destaque)
        self.assertEqual(destaque["props"]["valor"], 200_000)
        ancora = next(w["inicio"] for w in palavras if w["p"] == "duzentas")
        self.assertLessEqual(destaque["inicio"] - ancora, direcao_visual._ADIAR_MAX)
        with patch.object(direcao_visual, "_ADIAR_MAX", -1):
            self.assertNotIn("numero_grande", self.automaticos(self.montar("explicador-dinamico", palavras, duracao=10)))

    def test_documentario_identifica_origem_cadastrada_sobre_o_mesmo_take(self):
        self.ep.roteiro.write_text(
            "// fv midia\n@fontes: acervo\nO bonde atravessou o centro durante décadas e ligou bairros distantes.\n\n"
            "// fv midia\n@fontes: ia_cidade\nA rua mudou desde que a linha foi desativada.",
            encoding="utf-8",
        )
        gravar_json(self.ep.trabalho / "midia.json", {"itens": {
            "acervo": {"origem": "Arquivo Municipal do Recife"},
            "ia_cidade": {"origem": "Arquivo Municipal do Recife"},
        }})
        base = self.montar()
        doc = self.montar("documentario-arquivo")
        creditos = [i for i in doc["video"] if i.get("habilidade") == "legenda_nome"]
        self.assertEqual(len(creditos), 1)
        credito, original = creditos[0], base["video"][0]
        self.assertEqual(credito["props"]["nome"], "Arquivo Municipal do Recife")
        self.assertEqual(credito["props"]["descricao"], "Bonde em circulação")
        self.assertEqual(credito["direcao_visual"]["evidencia"]["campo"], "midia.origem")
        for chave in ("id", "inicio", "fim"):
            self.assertEqual(credito[chave], original[chave])
        self.assertEqual(credito["midias"]["fundo"], {k: original[k] for k in ("fonte", "entrada")})
        self.assertEqual(doc["video"][1:], base["video"][1:])

    def test_preserva_cartao_fonte_manual_e_material_atribuido_no_catalogo(self):
        self.ep.roteiro.write_text(
            "@titulo: Medidas; fundo=nenhum\n@fontes: acervo\nA medição indica mais de 25 toneladas de carga.\n\n"
            "// fv midia\n@fontes: cidade\nSão mais de 15 quilômetros a partir da entrada do bairro.",
            encoding="utf-8",
        )
        gravar_json(self.ep.trabalho / "midia.json", {"itens": {"cidade": {"catalogo_id": "item_escolhido"}}})
        self.assertEqual(self.montar("explicador-visual")["video"], self.montar()["video"])

    def test_compara_navio_e_parafuso_e_reconhece_equilibrio_em_linguagem_falada(self):
        gancho = "Como um navio de aço consegue flutuar enquanto um parafuso de aço afunda?"
        contexto = ("Quando o cargueiro flutua em equilíbrio, o peso dele puxa pra baixo "
                    "e a água empurra pra cima com a mesma força. Esse empurrão é o empuxo.")
        self.ep.roteiro.write_text(gancho + "\n\n" + contexto, encoding="utf-8")
        tl = self.montar("explicador-visual", transcricao((gancho, 0, .32), (contexto, 6, .3)), duracao=22)
        cenas = self.automaticos(tl)
        self.assertEqual(cenas["contraste_flutuacao"]["props"], {"navio": "Navio", "objeto": "Parafuso"})
        self.assertEqual(cenas["empuxo"]["props"]["empuxo"], "Empuxo")
        self.assertGreater(cenas["empuxo"]["direcao_visual"]["ancora_s"], cenas["contraste_flutuacao"]["fim"])

    def test_janela_de_take_longo_cabe_na_fonte_mesmo_com_plano_curto_no_fim(self):
        seletor = Seletor(self.ep, self.perfil, usar_clip=False)
        plano = {"fonte": "acervo", "plano": 9, "inicio": 114, "fim": 120, "dur": 6}
        self.assertEqual(seletor._janela(plano, 8.5), 111.5)
        self.assertEqual(seletor._janela(plano, 4), 115)

    def test_prefere_reuso_relevante_a_imagem_nova_com_baixa_confianca(self):
        seletor = Seletor(self.ep, self.perfil, usar_clip=True)
        rank = [{**p, "score": .8 if p["fonte"] == "acervo" else .1}
                for p in seletor.planos if p["plano"] == 0]
        seletor.usados.add(("acervo", 0))
        seletor.vezes[("acervo", 0)] = 1
        with patch("motor.analise.buscar", return_value=rank):
            escolha = seletor.escolher(4, "steamer", None, priorizar_relevancia=True)
        self.assertEqual(escolha["fonte"], "acervo")
        self.assertFalse(escolha["revisar"])

    def test_fallback_de_roteiro_e_deterministico_e_preserva_o_qualificador(self):
        self.ep.roteiro.write_text(
            "Mais de duzentas mil toneladas de carga passam pela balança antes de sair do porto.",
            encoding="utf-8",
        )
        primeira = self.montar("explicador-visual")
        numero = self.automaticos(primeira)["numero_grande"]
        self.assertEqual(numero["props"]["rotulo"], "Mais de duzentas mil toneladas")
        self.assertEqual(numero["props"]["valor"], 200_000)
        self.assertEqual(numero["direcao_visual"]["evidencia"]["origem"], "roteiro_estimado")
        self.assertEqual(primeira, self.montar("explicador-visual"))
        self.assertEqual(self.montar("documentario-vox")["direcao_visual"]["estilo"], "documentario-vox")
        self.assertFalse(self.automaticos(self.montar("explicador-visual", audio_fontes=-10)))

    def test_fala_tem_prioridade_e_intervalos_nao_viram_quantidade_pontual(self):
        self.ep.roteiro.write_text("O navio transporta 80 toneladas e a carga toda sai pelo cais.", encoding="utf-8")
        fala = "O navio transporta entre 50 e 80 toneladas e a carga toda sai pelo cais."
        self.assertFalse(self.automaticos(self.montar("explicador-visual", transcricao((fala, 0, .32)))))

    def test_documentario_nao_assume_procedencia_pelo_titulo_da_fonte(self):
        self.ep.roteiro.write_text(
            "// fv midia\n@fontes: acervo\nVeja estas imagens de arquivo do bonde atravessando o centro.",
            encoding="utf-8",
        )
        self.assertFalse(self.automaticos(self.montar("documentario-arquivo")))

    def test_vox_usa_recorte_do_acervo_sem_mudar_bordas_e_rotula_ilustracao(self):
        self.ep.roteiro.write_text(
            "// fv midia\n@fontes: cidade\n@destaque: Dia do julgamento | 2016\n"
            "O julgamento foi confirmado após a apresentação dos documentos.",
            encoding="utf-8",
        )
        gravar_json(self.ep.trabalho / "midia.json", {"itens": {"cidade": {"editorial_ilustracao": True}}})
        doc = self.montar("documentario-vox")
        colagem = self.automaticos(doc)["colagem_editorial"]
        self.assertEqual(colagem["template"], "Habilidade")
        self.assertEqual(colagem["props"]["texto"], "Dia do julgamento")
        self.assertEqual(colagem["props"]["selo"], "2016")
        self.assertEqual(colagem["props"]["fonte"], "Ilustração")
        self.assertEqual(colagem["midias"]["fundo"]["fonte"], "cidade")
        self.assertEqual(colagem["inicio"], doc["video"][0]["inicio"])


if __name__ == "__main__":
    unittest.main()
