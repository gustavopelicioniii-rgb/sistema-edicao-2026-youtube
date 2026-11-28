"""Story 2.4: o transporte com o Google é sempre substituído por fixtures."""
import contextlib
import io
import json
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import fv
import test_studio_integracoes as fixtures
from motor import studio_integracoes as integracao, studio_os, studio_servicos as servicos
from motor.util import ErroFluxo


class PublicacaoTest(unittest.TestCase):
    def setUp(self):
        fixtures.IntegracoesTest.setUp(self)
        patch.object(studio_os, "RAIZ", self.raiz).start()
        self.entrada = fixtures.IntegracoesTest.criar_pacote(self)
        self.episodio = self.raiz / "episodios" / "ep"
        self.saida = self.episodio / "saida"
        self.pacote_path = self.saida / "publicacao.json"
        self.gravar(self.episodio / "episodio.json", {"perfil": "canal", "titulo": "Pauta"})
        self.gravar(self.raiz / "perfis" / "canal.json", {"estudio": {"publicacao": {"feito_para_criancas": True}}})
        self.chamadas = []
        self.status_remoto = {"privacyStatus": "private", "uploadStatus": "processed"}

    def gravar(self, caminho, valor):
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_text(json.dumps(valor, ensure_ascii=False), encoding="utf-8")

    def conectar_fixture(self, *escopos):
        fixtures.IntegracoesTest.conectar_fixture(self, *escopos)

    def aprovar_fixture(self):
        return patch.object(servicos, "_pacote_aprovado", return_value=True)

    def rede_google(self, url, **op):
        retorno = fixtures.IntegracoesTest.auth_resposta(self, url, op)
        if retorno:
            return retorno
        if url.startswith(integracao._UPLOAD + "/videos?") and op.get("method") == "POST":
            self.chamadas.append(("iniciar", json.loads(op["data"])))
            return fixtures.resposta({}, headers={"location": fixtures.UPLOAD_URL})
        if url == fixtures.UPLOAD_URL:
            faixa = op["headers"]["Content-Range"]
            self.chamadas.append(("chunk", faixa))
            if faixa.startswith("bytes */"):
                return fixtures.resposta({"id": fixtures.VIDEO}, 201)
            _, fim = map(int, faixa.split(" ")[1].split("/")[0].split("-"))
            if fim < 10:
                return fixtures.resposta({}, 308, {"range": f"bytes=0-{fim}"})
            return fixtures.resposta({"id": fixtures.VIDEO}, 201)
        if url.startswith(integracao._UPLOAD + "/thumbnails/set?"):
            video = parse_qs(urlsplit(url).query)["videoId"][0]
            self.chamadas.append(("thumbnail", video))
            self.assertEqual(video, fixtures.VIDEO)
            return fixtures.resposta({"items": []})
        if url.startswith(integracao._DATA + "/videos?"):
            if op.get("method") == "PUT":
                alvo = json.loads(op["data"])
                self.chamadas.append(("alterar", alvo["status"]))
                self.assertEqual(alvo["id"], fixtures.VIDEO)
                self.status_remoto.update(alvo["status"])
                return fixtures.resposta({"id": fixtures.VIDEO})
            return fixtures.resposta({"items": [{"id": fixtures.VIDEO,
                                      "snippet": {"channelId": fixtures.CANAL}, "status": self.status_remoto}]})
        self.fail("Requisição inesperada: " + url)

    def test_revisao_exportavel_sem_credencial_e_declaracao_de_ia(self):
        (self.saida / "PUBLICAR.md").write_text("Pacote", encoding="utf-8")
        self.gravar(self.episodio / "timeline.json", {"mistura": {"imagens_pct": 20}})
        with self.aprovar_fixture():
            r = servicos.studio_get("publicar", {"acao": "revisao", "episodio": "ep"})["revisao"]
        self.assertFalse(r["youtube"]["configurado"])
        self.assertTrue(r["feito_para_criancas"])
        self.assertTrue(r["conteudo_sintetico"])
        self.assertIn("mistura", r["motivo_sintetico"])
        self.assertEqual(r["arquivos"], {"video": "/arquivo/ep/saida/video.mp4",
                                        "thumbnail": "/arquivo/ep/saida/capa.jpg",
                                        "publicar_md": "/arquivo/ep/saida/PUBLICAR.md"})
        self.gravar(self.episodio / "timeline.json", {"video": [{"fonte": "imagem"}]})
        self.gravar(self.episodio / "trabalho" / "midia.json", {"itens": {"imagem": {"gerada_por_ia": True}}})
        r = integracao.get("publicar", {"acao": "revisao", "episodio": "ep"})["revisao"]
        self.assertIn("registros de mídia", r["motivo_sintetico"])
        self.gravar(self.episodio / "timeline.json", {"video": [{"fonte": "meu"}],
                    "mistura": {"imagens_pct": 100, "origem_imagens": "usuario"}})
        r = integracao.get("publicar", {"acao": "revisao", "episodio": "ep"})["revisao"]
        self.assertFalse(r["conteudo_sintetico"])
        self.rede.assert_not_called()

    def test_validacoes_e_pacote_alterado_antes_da_rede(self):
        for dados, codigo in [
            ({"titulo": "x" * 101}, "titulo_invalido"),
            ({"descricao": "á" * 2501}, "descricao_invalida"),
            ({"tags": ["palavra " + "x" * 491]}, "tags_invalidas"),
            ({"titulo": "\ud800"}, "titulo_invalido"),
            ({"privacidade": "public"}, "confirmacao_publica_necessaria"),
            ({"privacidade": "unlisted", "agendar_em": "2026-11-30 18:00"}, "privacidade_invalida"),
            ({"agendar_em": "2026-02-31 18:00"}, "agendamento_invalido"),
        ]:
            with self.subTest(codigo=codigo):
                r = integracao.post("publicar", {**self.entrada, **dados})
                self.assertEqual(r["erro"]["codigo"], codigo)
        revisao = integracao.get("publicar", {"episodio": "ep", "acao": "revisao"})["revisao"]
        (self.saida / "video.mp4").write_bytes(b"arquivo mudou")
        r = integracao.post("publicar", {**self.entrada, "versao": revisao["versao"]})
        self.assertEqual(r["erro"]["codigo"], "revisao_desatualizada")
        self.rede.assert_not_called()

    def test_canal_vinculado_e_teste_oauth_com_avatar(self):
        self.conectar_fixture(integracao._ENVIAR)
        studio_os.post("canais", {"perfil": "canal", "youtube_id": fixtures.OUTRO_CANAL})
        r = integracao.get("publicar", {"episodio": "ep", "acao": "revisao"})["revisao"]
        self.assertEqual(r["canal_esperado"], fixtures.OUTRO_CANAL)
        self.assertIsNone(r["youtube"]["canal"])
        r = integracao.post("publicar", self.entrada)
        self.assertEqual(r["erro"]["codigo"], "canal_divergente")
        self.rede.assert_not_called()
        avatar = "https://yt3.ggpht.com/teste"
        self.rede.side_effect = [
            fixtures.resposta({"access_token": fixtures.TOKEN}),
            fixtures.resposta({"items": [{"id": fixtures.CANAL, "snippet": {"title": "Canal verificado",
                               "thumbnails": {"default": {"url": avatar}}}}]}),
        ]
        r = integracao.post("youtube", {"acao": "verificar", "canal_id": fixtures.CANAL})
        self.assertEqual(r["canal"], {"id": fixtures.CANAL, "titulo": "Canal verificado", "avatar_url": avatar})
        self.assertEqual(r["cota"]["envios_padrao_por_dia"], 100)
        self.assertNotIn(fixtures.TOKEN, repr(r))
        self.assertNotIn(fixtures.REFRESH, repr(r))

    def test_upload_informa_progresso_recusa_concorrencia_e_grava_id(self):
        self.conectar_fixture(integracao._ENVIAR)
        self.status_remoto["uploadStatus"] = "uploaded"
        segundo_chunk = threading.Event()
        liberar = threading.Event()

        def rede(url, **op):
            if op.get("headers", {}).get("Content-Range") == "bytes 4-7/11":
                segundo_chunk.set()
                if not liberar.wait(5):
                    self.fail("Teste não liberou o upload")
            return self.rede_google(url, **op)

        self.rede.side_effect = rede
        with patch.object(integracao, "_CHUNK", 4), self.aprovar_fixture(), ThreadPoolExecutor() as executor:
            tentativa = executor.submit(servicos.studio_post, "publicar", self.entrada)
            try:
                self.assertTrue(segundo_chunk.wait(5))
                consulta = servicos.studio_get("publicar", self.entrada)
                self.assertTrue(consulta["progresso"]["ativo"])
                self.assertEqual(consulta["progresso"]["percentual"], 36)
                self.assertIsNone(consulta["recibo"]["video_id"])
                concorrente = servicos.studio_post("publicar", self.entrada)
                self.assertEqual(concorrente["erro"]["codigo"], "publicacao_em_andamento")
            finally:
                liberar.set()
            r = tentativa.result(5)
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["progresso"]["fase"], "processando")
        self.assertEqual(r["progresso"]["percentual"], 100)
        self.assertFalse(r["progresso"]["ativo"])
        self.assertEqual(json.loads(self.pacote_path.read_text(encoding="utf-8"))["video_id"], fixtures.VIDEO)
        self.assertEqual(studio_os.get("agenda", {"episodio": "ep"})["items"], [])
        self.status_remoto["uploadStatus"] = "processed"
        r = servicos.studio_post("publicar", {"episodio": "ep", "acao": "verificar"})
        self.assertEqual(r["progresso"]["fase"], "concluido")
        self.assertEqual([nome for nome, _ in self.chamadas].count("iniciar"), 1)

    def test_retomada_carrega_pedido_e_capa_sem_reabrir_upload(self):
        self.conectar_fixture(integracao._ENVIAR)
        falhar_capa = True

        def rede(url, **op):
            nonlocal falhar_capa
            if "/thumbnails/set?" in url and falhar_capa:
                falhar_capa = False
                return fixtures.resposta({"error": {"errors": [{"reason": "quotaExceeded"}]}}, 403)
            return self.rede_google(url, **op)

        self.rede.side_effect = rede
        with self.aprovar_fixture():
            r = servicos.studio_post("publicar", {**self.entrada, "titulo": "Revisão final", "conteudo_sintetico": True})
        self.assertEqual(r["erro"]["codigo"], "cota_excedida")
        self.assertEqual(r["recibo"]["video_id"], fixtures.VIDEO)
        (self.saida / "video.mp4").unlink()
        tentativa = {"acao": "retomar", "episodio": "ep", "confirmado": True}
        r = servicos.studio_post("publicar", tentativa)
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["recibo"]["thumbnail"], "enviada")
        self.assertEqual(r["recibo"]["titulo"], "Revisão final")
        self.assertEqual([nome for nome, _ in self.chamadas], ["iniciar", "chunk", "thumbnail"])

    def test_horario_customizado_cria_registro_proprio_e_reutiliza(self):
        self.conectar_fixture(integracao._ENVIAR, integracao._AGENDAR)
        data = "2026-11-30T18:00"
        pauta = studio_os.post("agenda", {"acao": "criar", "episodio": "ep", "data": data})["item"]
        self.rede.side_effect = self.rede_google
        with self.aprovar_fixture():
            r = servicos.studio_post("publicar", {**self.entrada, "agendar_em": data})
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["recibo"]["agendado_em"], "2026-11-30T21:00:00Z")
        self.assertNotEqual(r["agenda_id"], pauta["id"])
        verificado = servicos.studio_post("publicar", {"episodio": "ep", "acao": "verificar"})
        self.assertEqual(verificado["agenda_id"], r["agenda_id"])
        agendas = {item["id"]: item for item in studio_os.get("agenda", {"episodio": "ep"})["items"]}
        self.assertEqual(len(agendas), 2)
        self.assertEqual(agendas[pauta["id"]]["status"], "planejado")
        self.assertEqual(agendas[r["agenda_id"]]["youtube_video_id"], fixtures.VIDEO)

    def test_publico_confirmado_so_depois_da_capa(self):
        self.conectar_fixture(integracao._ENVIAR, integracao._AGENDAR)
        self.rede.side_effect = self.rede_google
        r = integracao.post("publicar", {**self.entrada, "privacidade": "public", "confirmado_publico": True})
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["recibo"]["estado"], "publicado")
        self.assertEqual([nome for nome, _ in self.chamadas], ["iniciar", "chunk", "thumbnail", "alterar"])
        self.assertEqual(self.chamadas[0][1]["status"]["privacyStatus"], "private")
        self.assertEqual(self.chamadas[-1][1]["privacyStatus"], "public")

    def test_cli_previa_validada_sem_confirmacao(self):
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout), self.aprovar_fixture():
            self.assertEqual(fv.main(["publicar", "ep", "--agendar", "2026-11-30 18:00"]), 0)
        self.assertEqual(json.loads(stdout.getvalue())["revisao"]["agendar_em"], "2026-11-30T21:00:00Z")
        with self.assertRaises(ErroFluxo):
            servicos.studio_post("publicar", self.entrada)
        self.rede.assert_not_called()


if __name__ == "__main__":
    unittest.main()
