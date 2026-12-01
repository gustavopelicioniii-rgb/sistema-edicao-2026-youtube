"""Testes do domínio local. O banco e os episódios vivem em uma pasta temporária."""
import io
import json
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from motor import studio_os as studio
from motor.util import ErroFluxo


class TestStudioOS(unittest.TestCase):
    def setUp(self):
        temporario = tempfile.TemporaryDirectory()
        self.addCleanup(temporario.cleanup)
        self.raiz = Path(temporario.name).resolve()
        substituicao = patch.object(studio, "RAIZ", self.raiz)
        substituicao.start()
        self.addCleanup(substituicao.stop)
        self.escrever("perfis/_base.json", {"idioma": "pt-BR", "estudio": {"voz": {"provedor": "piper"}}})
        self.escrever("perfis/legado.json", {"formato": "horizontal"})
        self.escrever("episodios/legado/episodio.json", {"perfil": "legado", "titulo": "Vídeo antigo"})
        self.escrever("episodios/legado/roteiro.txt", "@busca trens\nTexto anterior.\n")

    def escrever(self, relativo, dados):
        arquivo = self.raiz / relativo
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(dados, bytes):
            arquivo.write_bytes(dados)
        else:
            arquivo.write_text(dados if isinstance(dados, str) else json.dumps(dados), encoding="utf-8")

    def revisar(self, etapa, action="aprovar"):
        return studio.post("revisoes", {"action": action, "episodio": "legado", "etapa": etapa})["item"]

    def test_migra_banco_anterior_sem_duplicar_e_preserva_legado(self):
        with closing(sqlite3.connect(self.raiz / studio.BANCO)) as db, db:
            for sql in studio.MIGRACOES[0]:
                db.execute(sql)
            db.execute("PRAGMA user_version = 1")
            db.execute("INSERT INTO eventos VALUES (7, 'legado', 'Histórico', 'legado', '{}', '2026-11-26')")
        for _ in range(2):
            self.assertEqual(studio.get("eventos")["items"][0]["id"], 7)
            self.assertEqual(studio.get("roteiro", {"episodio": "legado"})["texto"], "@busca trens\nTexto anterior.\n")
            self.assertEqual(studio.get("canais")["items"][0]["perfil"], "legado")
        with closing(sqlite3.connect(self.raiz / studio.BANCO)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], len(studio.MIGRACOES))
            self.assertEqual(db.execute("SELECT count(*) FROM eventos").fetchone()[0], 1)
        self.assertFalse((self.raiz / "episodios/legado/roteiro.json").exists())

    def test_migracao_concorrente_e_banco_futuro(self):
        with ThreadPoolExecutor(max_workers=4) as executores:
            contagens = list(executores.map(lambda _: len(studio.get("canais")["items"]), range(8)))
        self.assertEqual(contagens, [1] * 8)
        with closing(sqlite3.connect(self.raiz / studio.BANCO)) as db:
            db.execute("PRAGMA user_version = 99")
        with self.assertRaisesRegex(ErroFluxo, "mais recente"):
            studio.get("eventos")

    def test_ideia_promove_uma_vez_e_preserva_referencia(self):
        dados = {"action": "criar", "perfil": "legado", "titulo": "Uma ideia",
                 "referencias": [{"url": "https://example.org/achado", "coletado": "2026-11-26"}]}
        ideia = studio.post("ideias", dados)["item"]
        promover = {"action": "promover", "id": ideia["id"]}
        primeira = studio.post("ideias", promover)["item"]
        segunda = studio.post("ideias", promover)["item"]
        self.assertEqual(primeira["episodio"], segunda["episodio"])
        self.assertEqual(primeira["status"], "em_producao")
        self.assertEqual(studio.get("ideias", {"episodio": primeira["episodio"]})["items"][0]["referencias"],
                         dados["referencias"])
        pasta = self.raiz / "episodios" / primeira["episodio"]
        self.assertEqual(json.loads((pasta / "episodio.json").read_text(encoding="utf-8"))["perfil"], "legado")
        self.assertTrue((pasta / "fontes/baixados").is_dir())
        with self.assertRaisesRegex(ErroFluxo, "já foi definido"):
            studio.post("ideias", {"action": "atualizar", "id": ideia["id"], "episodio": None})

    def test_agenda_confirma_envio_e_agendamento_separadamente(self):
        agenda = studio.post("agenda", {"action": "criar", "episodio": "legado", "data": "2026-12-01T22:00"})["item"]
        base = {"id": agenda["id"], "youtube_video_id": "abcd1234EFG"}
        self.assertEqual(agenda["status"], "planejado")
        self.assertEqual(agenda["data"], "2026-12-01T22:00:00-03:00")
        self.assertEqual(len(studio.get("agenda", {"inicio": "2026-12-02", "fuso": "UTC"})["items"]), 1)
        with self.assertRaisesRegex(ErroFluxo, "confirmação"):
            studio.post("agenda", {**base, "action": "atualizar", "status": "agendado"})
        enviado = studio.post("agenda", {**base, "action": "confirmar", "status": "enviado"})["item"]
        self.assertNotIn("youtube_video_id", enviado)
        agendado = studio.post("agenda", {**base, "action": "confirmar", "status": "agendado"})["item"]
        self.assertEqual(agendado["youtube_video_id"], "abcd1234EFG")
        with self.assertRaises(ErroFluxo):
            studio.post("agenda", {"id": agenda["id"], "action": "excluir"})
        publicado = studio.post("agenda", {**base, "action": "confirmar", "status": "publicado"})["item"]
        self.assertTrue(publicado["youtube_url"].endswith("abcd1234EFG"))

    def test_canal_sobrepoe_perfil_e_rejeita_caminhos_perigosos(self):
        cfg = {"action": "salvar", "perfil": "legado", "nome": "Canal", "ativo": False,
               "avatar_url": "/estatico/arte%20canal.webp", "capa_url": "https://example.org/capa.png",
               "youtube_id": "UC" + "0" * 22, "voz": {"provedor": "windows", "windows_voz": "Maria"}}
        item = studio.post("canais", cfg)["item"]
        self.assertEqual(item["avatar_url"], cfg["avatar_url"])
        self.assertEqual(item["voz"]["windows_voz"], "Maria")
        self.assertEqual(studio.get("canais", {"ativo": False})["items"], [item])
        for endereco in ("/estatico/%2e%2e/arquivo.png", "/static//evil.org/a.png", "javascript:alert(1)",
                         "/estatico/%5ccapa.png", "/estatico/capa.svg"):
            with self.subTest(endereco=endereco), self.assertRaises(ErroFluxo):
                studio.post("canais", {"perfil": "legado", "avatar_url": endereco})
        self.assertEqual(studio.get("canais")["items"][0], item)
        self.assertTrue(studio.post("canais", {"action": "excluir", "perfil": "legado"})["item"]["ativo"])

    def test_edicao_preserva_texto_e_invalida_dependentes(self):
        alvo = {"episodio": "legado"}
        self.escrever("episodios/legado/narracao.wav", b"voz antiga")
        self.escrever("episodios/legado/trabalho/midia.json", {"itens": {"c1": {}}})
        self.assertEqual(self.revisar("roteiro")["status"], "aprovado")
        self.revisar("narracao")
        self.revisar("midia")
        editado = studio.post("roteiro", {**alvo, "action": "salvar", "texto": "Novo texto.\r\n", "versao_base": 0})
        self.assertEqual(editado["texto"], "Novo texto.\n")
        self.assertEqual([r["texto"] for r in editado["revisoes"]], ["Novo texto.\n", "@busca trens\nTexto anterior.\n"])
        status = {item["etapa"]: item["status"] for item in studio.get("revisoes", alvo)["items"]}
        self.assertEqual(status["roteiro"], "pendente")
        self.assertEqual(status["midia"], "desatualizado")
        self.revisar("roteiro")
        self.revisar("narracao", "reabrir")
        with self.assertRaisesRegex(ErroFluxo, "refaça narracao"):
            self.revisar("narracao")
        self.escrever("episodios/legado/narracao.wav", b"voz atualizada")
        self.assertEqual(self.revisar("narracao")["status"], "aprovado")
        with self.assertRaisesRegex(ErroFluxo, "Recarregue"):
            studio.post("roteiro", {**alvo, "texto": "Edição concorrente", "versao_base": 0})
        restaurado = studio.post("roteiro", {**alvo, "action": "restaurar", "versao": 1})
        self.assertEqual(restaurado["versao"], 3)
        self.assertEqual(restaurado["texto"], "@busca trens\nTexto anterior.\n")

    def test_thumb_altera_somente_texto_e_exige_novo_artefato(self):
        alvo = {"episodio": "legado"}
        arquivo = "episodios/legado/roteiro.json"
        self.escrever(arquivo, {"titulos": ["Título anterior"], "thumbnail": {"texto": "Texto original", "busca": "trem"}})
        self.escrever("episodios/legado/saida/thumbnail_1.jpg", b"capa original")
        self.revisar("thumb")
        editado = studio.post("thumb", {**alvo, "texto": "Nova *capa*"})
        dados = json.loads((self.raiz / arquivo).read_text(encoding="utf-8"))
        self.assertEqual(dados, {"titulos": ["Título anterior"], "thumbnail": {"texto": "Nova *capa*", "busca": "trem"}})
        self.assertEqual(editado["revisoes"][-1]["texto"], "Texto original")
        self.assertEqual(editado["principal"], "thumbnail_1.jpg")
        with self.assertRaisesRegex(ErroFluxo, "refaça thumb"):
            self.revisar("thumb")
        self.escrever("episodios/legado/saida/thumbnail_1.jpg", b"capa nova")
        self.assertEqual(self.revisar("thumb")["status"], "aprovado")

    def test_transicao_rejeitada_registra_evento_e_preserva_aprovacao(self):
        alvo = {"episodio": "legado"}
        with self.assertRaisesRegex(ErroFluxo, "aprove roteiro"):
            studio.post("ideias", {**alvo, "action": "transicionar", "etapa": "narracao"})
        self.assertEqual(studio.get("eventos", alvo)["items"][0]["tipo"], "ideias.recusado")
        self.revisar("roteiro")
        transicao = studio.post("ideias", {**alvo, "action": "transicionar", "etapa": "narracao"})
        self.assertEqual(transicao["item"]["etapa"], "narracao")
        with self.assertRaisesRegex(ErroFluxo, "aprove narracao"):
            studio.post("ideias", {**alvo, "action": "transicionar", "etapa": "midia"})
        eventos = studio.get("eventos", {**alvo, "tipo": "producao.transicao"})["items"]
        self.assertEqual([e["dados"]["para"] for e in eventos], ["narracao"])

    def test_midia_resolve_cenas_e_propoe_troca(self):
        self.escrever("episodios/legado/trabalho/midia.json",
                      {"itens": {"a": {"licenca": "acervo próprio"}}, "paragrafos": {"0": {"fontes": ["a"]}}})
        self.escrever("episodios/legado/timeline.json",
                      {"video": [{"tipo": "clipe", "id": "c1", "fonte": "a", "candidatos": [{"fonte": "b"}]}]})
        alvo = {"episodio": "legado"}
        self.assertEqual(studio.get("midia", alvo)["items"][0]["cenas"], ["c1"])
        troca = studio.post("midia", {**alvo, "action": "trocar", "cena": "c1", "candidato": 1})
        self.assertEqual(troca["comando"], ["trocar", "legado", "c1", "--candidato", "1"])
        with self.assertRaises(ErroFluxo):
            studio.post("midia", {**alvo, "action": "trocar", "cena": "c1", "candidato": 2})

    def test_automacao_versiona_executa_em_ordem_e_retorna_comandos(self):
        padrao = studio.get("automacoes")["items"][0]
        self.assertEqual([item["id"] for item in padrao["nos"]],
                         ["roteiro", "midia", "narracao", "render", "publicacao"])
        cfg = studio.post("automacoes", {"action": "salvar", "versao_base": 1,
                                         "nos": ["roteiro", "midia", "narracao", "render"]})["item"]
        self.assertEqual(cfg["versao"], 2)
        self.assertEqual([r["versao"] for r in studio.get("automacoes", {"id": "padrao", "versoes": True})["items"]],
                         [2, 1])
        inicio = studio.post("automacoes", {"action": "disparar", "episodio": "legado"})
        self.assertEqual(inicio["comando"], ["produzir", "legado", "--de", "roteiro", "--ate", "roteiro"])
        execucao = {"execucao": inicio["item"]["id"]}
        espera = studio.post("automacoes", {**execucao, "action": "concluir", "no": "roteiro"})
        self.assertEqual(espera["item"]["status"], "aguardando_revisao")
        with self.assertRaisesRegex(ErroFluxo, "aprove roteiro"):
            studio.post("automacoes", {**execucao, "action": "retomar"})
        self.revisar("roteiro")
        previa = studio.post("automacoes", {**execucao, "action": "retomar"})
        self.assertEqual(previa["item"]["no"], "midia")
        voz = studio.post("automacoes", {**execucao, "action": "concluir", "no": "midia"})
        self.assertEqual(voz["item"]["no"], "narracao")
        studio.post("automacoes", {**execucao, "action": "falhar", "erro": "provedor indisponível"})
        tentativa = studio.post("automacoes", {**execucao, "action": "retomar"})
        self.assertEqual(tentativa["item"]["tentativa"], 2)
        self.assertEqual(voz["comando"], tentativa["comando"])
        studio.post("automacoes", {**execucao, "action": "interromper"})
        with self.assertRaisesRegex(ErroFluxo, "limite de tentativas"):
            studio.post("automacoes", {**execucao, "action": "retomar"})
        self.assertEqual(studio.get("automacoes", execucao)["items"][0]["status"], "interrompido")

    def test_retomada_usa_erro_existente_do_motor(self):
        self.escrever("episodios/legado/trabalho/producao.json",
                      {"etapas": {"render": {"status": "erro", "quando": "2026-11-26 10:00:00"}}})
        retomada = studio.post("automacoes", {"action": "retomar", "episodio": "legado", "ate": "render"})
        self.assertEqual(retomada["comando"], ["produzir", "legado", "--de", "render", "--ate", "render"])

    def test_custos_separam_moedas_origem_e_uso(self):
        base = {"provedor": "Serviço", "operacao": "gerar", "unidade": "imagem", "categoria": "imagens",
                "quantidade": 1, "episodio": "legado"}
        with patch.object(studio, "_agora", return_value="2026-11-27T15:00:00+00:00"):
            for id_, origem, valor, moeda, quando in (
                ("a", "real", 1.25, "BRL", "2026-11-27T11:00:00-03:00"),
                ("b", "estimado", 0.15, "BRL", "2026-11-27T11:00:00-03:00"),
                ("c", "real", 2, "USD", "2026-11-27T11:00:00-03:00"),
                ("d", "desconhecido", None, None, "2026-11-27T11:00:00-03:00"),
                ("e", "real", 5, "BRL", "2026-11-26T11:00:00-03:00"),
                ("f", "real", 7, "BRL", "2026-11-26T13:00:00-03:00"),
            ):
                dados = {**base, "id": id_, "origem": origem, "valor": valor, "moeda": moeda, "quando": quando}
                item = studio.post("cost", dados)["item"]
                self.assertEqual(studio.post("cost", dados)["item"], item)
            resumo = studio.get("custos", {"inicio": "2026-11-26"})
        self.assertEqual(resumo["total_hoje"], 1.4)
        self.assertEqual(resumo["total_ontem_equivalente"], 5)
        self.assertEqual(resumo["categorias"][0], {"categoria": "imagens", "total": 13.4, "real": 13.25, "estimado": 0.15})
        self.assertEqual(resumo["uso"][0]["quantidade"], 6)
        with self.assertRaisesRegex(ErroFluxo, "nulo"):
            studio.post("cost", {**base, "origem": "desconhecido", "valor": 0, "moeda": "BRL"})

    def test_falha_ao_substituir_roteiro_desfaz_operacao_sqlite(self):
        alvo = {"episodio": "legado"}
        anterior = studio.get("roteiro", alvo)
        self.revisar("roteiro")
        with patch.object(studio.os, "replace", side_effect=PermissionError("em uso")):
            with self.assertRaisesRegex(ErroFluxo, "em uso"):
                studio.post("roteiro", {**alvo, "texto": "Outra versão."})
        self.assertEqual(studio.get("roteiro", alvo), anterior)
        self.assertEqual(studio.get("revisoes", {**alvo, "etapa": "roteiro"})["items"][0]["status"], "aprovado")
        self.assertFalse(studio.get("eventos", {"tipo": "roteiro.salvar"})["items"])

    def test_limite_da_automacao_preserva_no_que_ja_concluiu(self):
        dados = {"episodio": "legado"}
        # fluxos antigos com a pesquisa de tendências continuam válidos: o nó é descartado
        studio.post("automacoes", {"action": "salvar", "limite_custo": 1, "nos": ["pesquisa", {"id": "roteiro", "aprovacao": False}, {"id": "midia", "aprovacao": False}]})
        self.assertEqual([n["id"] for n in studio.get("automacoes")["items"][0]["nos"]], ["roteiro", "midia"])
        inicio = studio.post("automacoes", {**dados, "action": "disparar"})
        self.assertEqual(inicio["item"]["no"], "roteiro")
        custo = studio.post("cost", {**dados, "provedor": "serviço", "operacao": "roteiro", "unidade": "consulta",
                                     "quantidade": 1, "origem": "real", "valor": 1, "moeda": "BRL"})["item"]
        execucao = {"execucao": inicio["item"]["id"]}
        bloqueado = studio.post("automacoes", {**execucao, "action": "concluir", "no": "roteiro"})
        self.assertEqual(bloqueado["item"]["status"], "limite_custo")
        self.assertEqual(bloqueado["item"]["no"], "midia")
        self.assertIsNone(bloqueado["comando"])
        studio.post("cost", {"id": custo["id"], "action": "excluir"})
        retomar = studio.post("automacoes", {**execucao, "action": "retomar"})
        self.assertEqual(retomar["item"]["no"], "midia")

    def test_cli_compartilha_funcoes_e_retorna_erros(self):
        saida = io.StringIO()
        with redirect_stdout(saida):
            codigo = studio.cli(["get", "roteiro", '{"episodio":"legado"}'])
        self.assertEqual(codigo, 0)
        self.assertEqual(json.loads(saida.getvalue()), studio.get("roteiro", {"episodio": "legado"}))
        erro = io.StringIO()
        with redirect_stderr(erro):
            codigo = studio.cli(["post", "roteiro", '{"episodio":"../legado","texto":"x"}'])
        self.assertEqual(codigo, 1)
        self.assertIn("episodio inválido", json.loads(erro.getvalue())["erro"])


if __name__ == "__main__":
    unittest.main()

