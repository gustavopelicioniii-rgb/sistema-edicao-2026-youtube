"""Testes de contrato. Nenhuma chamada externa usa credenciais ou grava no YouTube."""
from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit
from urllib.request import ProxyHandler, build_opener
from unittest.mock import patch

from motor import studio_integracoes as studio


CANAL = "UC" + "C" * 22
OUTRO_CANAL = "UC" + "D" * 22
VIDEO = "A" * 11
OUTRO_VIDEO = "B" * 11
AGORA = datetime(2026, 11, 27, 12, tzinfo=timezone.utc)
CLIENTE = "teste.apps.googleusercontent.com"
SEGREDO = "segredo-ficticio"
REFRESH = "refresh-ficticio"
TOKEN = "access-ficticio"
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos?upload_id=teste-interno"


def resposta(dados, status=200, headers=None):
    corpo = dados if isinstance(dados, bytes) else json.dumps(dados).encode()
    return status, headers or {}, corpo


def tabela(colunas, linhas):
    return resposta({"columnHeaders": [{"name": nome} for nome in colunas], "rows": linhas})


class IntegracoesTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.raiz = Path(temp.name)
        self.env = {"STUDIO_INTEGRACOES_DIR": str(self.raiz / "estado")}
        self.addCleanup(patch.stopall)
        patch.object(studio, "RAIZ", self.raiz).start()
        patch.object(studio, "chave", side_effect=self.env.get).start()
        patch.object(studio, "_agora", return_value=AGORA).start()
        patch.object(studio, "_oauth_pendente", None).start()
        patch.object(studio, "_oauth_erro", None).start()
        self.rede = patch.object(studio, "_request", side_effect=AssertionError("Consulta externa inesperada")).start()

    def conectar_fixture(self, *escopos):
        self.env.update(STUDIO_YOUTUBE_CLIENT_ID=CLIENTE, STUDIO_YOUTUBE_CLIENT_SECRET=SEGREDO)
        studio._salvar_conta({"client_id": CLIENTE, "canal": {"id": CANAL, "titulo": "Canal teste"},
                             "verificado_em": studio._iso(AGORA), "escopos": [studio._LEITURA, *escopos],
                             "refresh_token": REFRESH}, ativar=True)

    def auth_resposta(self, url, op):
        if url == studio._OAUTH:
            self.assertEqual(parse_qs(op["data"].decode())["refresh_token"], [REFRESH])
            return resposta({"access_token": TOKEN})
        if url.startswith(studio._DATA + "/channels?"):
            self.assertEqual(op["token"], TOKEN)
            self.assertEqual(parse_qs(urlsplit(url).query)["mine"], ["true"])
            return resposta({"items": [{"id": CANAL, "snippet": {"title": "Canal teste"}}]})
        return None

    def criar_pacote(self):
        saida = self.raiz / "episodios" / "ep" / "saida"
        saida.mkdir(parents=True)
        (saida / "video.mp4").write_bytes(b"video-teste")
        (saida / "capa.jpg").write_bytes(b"foto-teste")
        (saida / "publicacao.json").write_text(json.dumps({"video": "saida/video.mp4", "thumbnail": "capa.jpg",
                                                           "titulo": "Título", "descricao": "Descrição", "tags": ["testes"]}),
                                               encoding="utf-8")
        return {"episodio": "ep", "canal_id": CANAL, "confirmado": True}

    def test_dashboard_cache_e_fallback_sem_gravar_ou_acessar_provedores(self):
        for recurso in ("integracoes", "youtube", "analytics", "nichos", "tendencias"):
            self.assertTrue(studio.get(recurso)["ok"])
        self.assertEqual(studio.get("analytics")["estado"], "conectar_canal")
        janela = studio.get("analytics")
        self.assertEqual(janela["atual"]["inicio"], "2026-10-30")
        self.assertEqual(janela["anterior"]["fim"], "2026-10-29")
        self.assertTrue(all(m is None for m in janela["atual"]["metricas"].values()))
        self.assertFalse((self.raiz / "estado").exists())
        self.assertEqual(studio.post("publicar", {"episodio": "ep", "confirmado": "true"})["erro"]["codigo"],
                         "parametros_invalidos")
        erro = studio.post("publicar", {"episodio": "ep", "confirmado": False})
        self.assertEqual(erro["erro"]["codigo"], "confirmacao_necessaria")
        self.rede.assert_not_called()

    def test_oauth_pkce_loopback_valida_state_e_nao_expoe_segredos(self):
        self.env.update(STUDIO_YOUTUBE_CLIENT_ID=CLIENTE, STUDIO_YOUTUBE_CLIENT_SECRET=SEGREDO)

        def rede(url, **op):
            if url == studio._OAUTH:
                valores = parse_qs(op["data"].decode())
                self.assertEqual(valores["grant_type"], ["authorization_code"])
                self.assertEqual(valores["client_secret"], [SEGREDO])
                self.assertEqual(valores["code"], ["codigo-teste"])
                self.assertTrue(43 <= len(valores["code_verifier"][0]) <= 128)
                return resposta({"access_token": TOKEN, "refresh_token": REFRESH,
                                 "scope": f"{studio._LEITURA} {studio._MONETARIO}"})
            return self.auth_resposta(url, op)

        self.rede.side_effect = rede
        iniciar = studio.post("youtube", {"acao": "conectar", "monetario": True, "upload": True})
        self.assertTrue(iniciar["ok"], iniciar)
        pendente = studio._oauth_pendente
        self.addCleanup(pendente["cancelado"].set)
        query = parse_qs(urlsplit(iniciar["url_autorizacao"]).query)
        escopos = set(query["scope"][0].split())
        self.assertEqual(escopos, {studio._LEITURA, studio._MONETARIO, studio._ENVIAR})
        self.assertEqual(query["code_challenge_method"], ["S256"])
        self.assertEqual(urlsplit(query["redirect_uri"][0]).hostname, "127.0.0.1")
        self.assertEqual(studio.get("youtube")["estado"], "autorizando")
        navegador = build_opener(ProxyHandler({}))
        with self.assertRaises(HTTPError) as erro:
            navegador.open(query["redirect_uri"][0] + "?state=invalido&code=errado", timeout=3)
        erro.exception.close()
        self.assertEqual(erro.exception.code, 400)
        self.rede.assert_not_called()
        with navegador.open(query["redirect_uri"][0] + "?state=" + query["state"][0] + "&code=codigo-teste", timeout=3):
            pass
        self.assertTrue(pendente["fim"].wait(3))
        conectado = studio.get("youtube")
        self.assertEqual(conectado["canal"]["id"], CANAL)
        self.assertTrue(conectado["recursos"]["receita"])
        self.assertFalse(conectado["recursos"]["publicar"])
        self.assertIsNone(conectado["cota"]["restante"])
        saida = json.dumps((iniciar, conectado))
        for segredo in (SEGREDO, REFRESH, TOKEN, "codigo-teste"):
            self.assertNotIn(segredo, saida)
        self.assertFalse(studio.post("youtube", {"acao": "desconectar"})["conectado"])
        self.assertIsNone(studio._ler("youtube"))

    def test_autorizacoes_e_cache_sao_isolados_por_canal(self):
        self.conectar_fixture(studio._ANALITICO)
        studio._salvar_conta({"client_id": CLIENTE, "canal": {"id": OUTRO_CANAL, "titulo": "Outro canal"},
                             "verificado_em": studio._iso(AGORA), "escopos": [studio._LEITURA],
                             "refresh_token": "outro-refresh"}, ativar=True)
        self.assertEqual(studio.get("youtube")["canal"]["id"], OUTRO_CANAL)
        self.assertEqual(len(studio.get("youtube")["canais"]), 2)
        estado = studio.get("youtube", {"canal_id": CANAL})
        self.assertTrue(estado["recursos"]["analytics"])
        self.assertEqual(estado["canal"]["id"], CANAL)
        _, chave_cache, _ = studio._filtro_analytics({}, CANAL)
        studio._salvar(chave_cache, {"ok": True, "estado": "disponivel", "filtros": {"canal_id": CANAL}})
        self.assertEqual(studio.get("analytics", {"canal_id": CANAL})["filtros"]["canal_id"], CANAL)
        self.assertFalse(studio.get("analytics")["cache"])
        studio.post("youtube", {"acao": "desconectar", "canal_id": CANAL})
        self.assertIsNone(studio._ler(chave_cache))
        self.assertIsNone(studio._conta(CANAL))
        self.assertEqual(studio.get("youtube")["canal"]["id"], OUTRO_CANAL)
        self.rede.assert_not_called()

    def test_analytics_periodos_ctr_ponderado_e_rpm_com_a_mesma_cobertura(self):
        self.conectar_fixture(studio._MONETARIO)
        filtros = {"video_id": VIDEO, "inicio": "2026-11-24", "fim": "2026-11-25", "moeda": "BRL"}
        alcance = b"date,channel_id,video_id,video_thumbnail_impressions,video_thumbnail_impressions_ctr\n"
        for dia, canal, video, imp, ctr in [
            ("20261124", CANAL, VIDEO, 100, .10), ("20261125", CANAL, VIDEO, 300, .02),
            ("20261125", CANAL, OUTRO_VIDEO, 1000, .90), ("20261125", OUTRO_CANAL, VIDEO, 200, .80),
        ]:
            alcance += f"{dia},{canal},{video},{imp},{ctr}\n".encode()
        base_report = {"startTime": "2026-11-24T08:00:00Z", "endTime": "2026-11-25T08:00:00Z"}
        recente = {**base_report, "createTime": "2026-11-26T10:00:00Z",
                   "downloadUrl": studio._REPORTING + "/media/novo"}
        velho = {**base_report, "createTime": "2026-11-25T10:00:00Z",
                 "downloadUrl": studio._REPORTING + "/media/velho"}

        def rede(url, **op):
            auth = self.auth_resposta(url, op)
            if auth:
                return auth
            query = parse_qs(urlsplit(url).query)
            self.assertEqual(op["token"], TOKEN)
            if url.startswith(studio._REPORTING + "/jobs?"):
                if not query.get("pageToken"):
                    return resposta({"nextPageToken": "p2"})
                return resposta({"jobs": [{"id": "alcance", "reportTypeId": "channel_reach_basic_a1"}]})
            if url.startswith(studio._REPORTING + "/jobs/alcance/reports?"):
                self.assertEqual(query["startTimeAtOrAfter"], ["2026-11-22T00:00:00Z"])
                return resposta({"reports": [velho, recente]})
            if url == recente["downloadUrl"]:
                return resposta(alcance)
            self.assertTrue(url.startswith(studio._ANALYTICS + "?"), url)
            self.assertEqual(query["filters"], ["video==" + VIDEO])
            self.assertEqual(query["ids"], ["channel==" + CANAL])
            if query["metrics"] == ["audienceWatchRatio"]:
                return tabela(["elapsedVideoTimeRatio", "audienceWatchRatio"], [[.15, 1.25]])
            if query["startDate"] == ["2026-11-22"]:
                return tabela([], [])
            if query["metrics"] == ["views,estimatedRevenue"]:
                self.assertEqual(query["currency"], ["BRL"])
                return tabela(["day", "views", "estimatedRevenue"], [["2026-11-24", 200, 3]])
            if query.get("dimensions") == ["day"]:
                return tabela(["day", "views", "averageViewPercentage"],
                              [["2026-11-24", 200, 40], ["2026-11-25", 600, 60]])
            return tabela(["views", "averageViewPercentage"], [[800, 54]])

        self.rede.side_effect = rede
        resultado = studio.post("analytics", filtros)
        self.assertTrue(resultado["ok"], resultado)
        self.assertEqual(resultado["atual"]["metricas"], {
            "views": 800, "average_view_percentage": 54, "estimated_revenue": 3,
            "rpm": 15, "impression_ctr": 4, "impressions": 400,
        })
        self.assertEqual(resultado["atual"]["cobertura"]["receita_ate"], "2026-11-24")
        self.assertEqual(resultado["anterior"]["inicio"], "2026-11-22")
        self.assertIsNone(resultado["anterior"]["metricas"]["views"])
        self.assertEqual(resultado["retencao"]["pontos"], [{"posicao_pct": 15, "assistido_pct": 125}])
        self.rede.reset_mock(side_effect=True)
        self.rede.side_effect = AssertionError("GET consultou o provedor")
        self.assertTrue(studio.get("analytics", filtros)["cache"])
        self.rede.assert_not_called()

    def test_analytics_ausencia_de_escopo_e_quota_sem_vazar_resposta_google(self):
        self.conectar_fixture()
        resultado = studio.post("analytics", {})
        self.assertEqual(resultado["erro"]["codigo"], "escopo_insuficiente")
        self.rede.assert_not_called()
        self.conectar_fixture(studio._ANALITICO)
        self.rede.side_effect = lambda url, **op: resposta(
            {"error": {"message": SEGREDO, "errors": [{"reason": "quotaExceeded"}]}}, 403
        )
        resultado = studio.post("analytics", {})
        self.assertEqual(resultado["erro"]["codigo"], "cota_excedida")
        self.assertNotIn(SEGREDO, repr(resultado))
        self.assertIsNone(studio.get("youtube")["cota"]["restante"])

    def test_garimpo_opcoes_importacao_cache_e_erro_preservam_procedencia(self):
        dados = {"videoId": VIDEO, "title": "Teste de tendências", "publishedAt": "2026-11-20T15:00:00Z",
                 "collectedAt": "2026-11-26T21:01:00Z", "audioLanguage": "pt-BR", "nicheName": "Cinema",
                 "channelId": CANAL, "views": 0, "outlier": 1.7, "url": "javascript:alert(1)", "token": SEGREDO}
        sem_rede = studio.post("tendencias", {"acao": "importar", "dados": {"videos": [dados]}})
        item = sem_rede["items"][0]
        self.assertEqual(item["coletado_em"], "2026-11-26T21:01:00Z")
        self.assertEqual(item["url"], f"https://www.youtube.com/watch?v={VIDEO}")
        self.assertEqual(item["views"], 0)
        self.assertNotIn(SEGREDO, repr(sem_rede))
        self.assertEqual(studio.get("tendencias", {"idioma": "pt-BR", "nicho": "cin", "canal_id": CANAL})["items"], [item])
        self.assertEqual(studio.get("tendencias", {"dias": 2})["items"], [])
        self.assertEqual(studio.get("tendencias", {"idioma": "en"})["items"], [])
        nicho = {"key": "opp:cinema", "theme": "Cinema", "language": "pt", "references": [{"video": dados}],
                 "evidence": {"videos": 3, "channels": 2, "medianOutlier": 2, "lastCollectedAt": dados["collectedAt"]}}
        grupo = studio.post("nichos", {"acao": "importar", "items": [nicho]})["items"][0]
        self.assertEqual(grupo["amostra"], {"videos": 3, "canais": 2})
        self.assertEqual(grupo["referencias"], [item])
        self.rede.assert_not_called()
        self.env["GARIMPO_PANEL_URL"] = "https://example.com/arbitrario"
        self.assertEqual(studio.post("tendencias", {})["erro"]["codigo"], "garimpo_configuracao")
        self.rede.assert_not_called()
        self.env["GARIMPO_PANEL_URL"] = "http://127.0.0.1:5182"
        self.rede.side_effect = lambda url, **op: resposta({}, 503)
        falha = studio.post("tendencias", {"idioma": "pt"})
        self.assertFalse(falha["ok"])
        self.assertTrue(falha["dados"]["desatualizado"])
        self.assertEqual(studio.get("tendencias")["items"], [item])

    def test_garimpo_usa_rotas_locais_documentadas_apenas_no_post(self):
        self.env["GARIMPO_PANEL_URL"] = "http://localhost:5182/"
        with patch.object(studio, "_request", return_value=resposta({"items": []})) as rede:
            self.assertEqual(studio.get("tendencias")["items"], [])
            rede.assert_not_called()
            self.assertTrue(studio.post("tendencias", {"dias": 12, "nicho_id": 2})["ok"])
            self.assertTrue(studio.post("nichos", {"idioma": "en"})["ok"])
        radar, nichos = [urlsplit(chamada.args[0]) for chamada in rede.call_args_list]
        self.assertEqual(radar.netloc, "127.0.0.1:5182")
        self.assertEqual(radar.path, "/api/videos")
        self.assertEqual(parse_qs(radar.query)["niche"], ["2"])
        self.assertEqual(nichos.path, "/api/opportunities")
        self.assertEqual(parse_qs(nichos.query)["language"], ["en"])

    def test_upload_privado_retoma_thumbnail_no_mesmo_id_e_confirma_agendamento(self):
        self.conectar_fixture(studio._ENVIAR, studio._AGENDAR)
        dados = {**self.criar_pacote(), "feito_para_criancas": False, "conteudo_sintetico": True,
                 "agendar_em": "2026-11-30T09:00:00-03:00", "agenda_id": "sessao-1"}
        agenda = "2026-11-30T12:00:00Z"
        chamadas = []
        publicado = {"privacyStatus": "private", "uploadStatus": "processed", "containsSyntheticMedia": True}

        def rede(url, **op):
            auth = self.auth_resposta(url, op)
            if auth:
                return auth
            self.assertEqual(op["token"], TOKEN)
            query = parse_qs(urlsplit(url).query)
            if url.startswith(studio._UPLOAD + "/videos?") and "uploadType" in query:
                chamadas.append("abrir_upload")
                insercao = json.loads(op["data"])
                self.assertEqual(insercao["status"], {"privacyStatus": "private", "containsSyntheticMedia": True,
                                                      "selfDeclaredMadeForKids": False})
                return resposta({}, headers={"location": UPLOAD_URL})
            if url == UPLOAD_URL:
                chamadas.append("enviar_midia")
                self.assertEqual(op["headers"]["Content-Range"], "bytes 0-10/11")
                return resposta({"id": VIDEO}, status=201)
            if url.startswith(studio._UPLOAD + "/thumbnails/set?"):
                chamadas.append("thumbnail")
                self.assertEqual(query["videoId"], [VIDEO])
                if chamadas.count("thumbnail") == 1:
                    return resposta({"error": {"message": SEGREDO}}, status=403)
                return resposta({"items": []})
            if url.startswith(studio._DATA + "/videos?") and op.get("method") == "PUT":
                chamadas.append("agendar")
                corpo = json.loads(op["data"])
                self.assertEqual(corpo["id"], VIDEO)
                self.assertEqual(corpo["status"]["publishAt"], agenda)
                self.assertEqual(corpo["status"]["privacyStatus"], "private")
                publicado.update(corpo["status"])
                return resposta({"id": VIDEO})
            if url.startswith(studio._DATA + "/videos?"):
                chamadas.append("verificar")
                return resposta({"items": [{"id": VIDEO, "snippet": {"channelId": CANAL}, "status": publicado,
                                             "processingDetails": {"processingStatus": "succeeded"}}]})
            self.fail(url)

        self.rede.side_effect = rede
        tentativa = studio.post("publicar", dados)
        self.assertFalse(tentativa["ok"], tentativa)
        self.assertEqual(tentativa["erro"]["codigo"], "acesso_negado")
        self.assertNotIn(SEGREDO, repr(tentativa))
        self.assertEqual(tentativa["recibo"]["video_id"], VIDEO)
        self.assertEqual(tentativa["recibo"]["thumbnail"], "pendente")
        self.assertEqual(tentativa["recibo"]["estado"], "enviado")
        self.assertEqual(studio.get("publicar", dados)["recibo"], tentativa["recibo"])
        concluido = studio.post("publicar", dados)
        self.assertTrue(concluido["ok"], concluido)
        self.assertEqual(concluido["recibo"]["agendado_em"], agenda)
        self.assertEqual(concluido["recibo"]["thumbnail"], "enviada")
        self.assertEqual(concluido["recibo"]["estado"], "agendado")
        self.assertIsNone(concluido["recibo"]["url"])
        self.assertEqual(chamadas, ["abrir_upload", "enviar_midia", "verificar", "thumbnail",
                                    "verificar", "thumbnail", "agendar", "verificar"])
        publicado["privacyStatus"] = "public"
        verificacao = studio.post("publicar", {"acao": "verificar", "episodio": "ep"})
        self.assertEqual(verificacao["recibo"]["estado"], "publicado")
        self.assertEqual(verificacao["recibo"]["agenda_id"], "sessao-1")
        self.assertEqual(verificacao["recibo"]["agendamento_solicitado"], agenda)
        self.assertTrue(verificacao["recibo"]["url"].endswith(VIDEO))

    def test_upload_interrompido_recupera_resposta_final_sem_reenviar(self):
        self.conectar_fixture(studio._ENVIAR)
        dados = {**self.criar_pacote(), "thumbnail": None}
        passos = []

        def rede(url, **op):
            auth = self.auth_resposta(url, op)
            if auth:
                return auth
            if url == UPLOAD_URL:
                passos.append(op["headers"]["Content-Range"])
                if len(passos) == 2:
                    raise studio.IntegracaoErro("rede_indisponivel", "Falha simulada.")
                return resposta({"id": VIDEO}, status=201)
            if url.startswith(studio._UPLOAD + "/videos?"):
                passos.append("iniciar")
                return resposta({}, headers={"location": UPLOAD_URL})
            return resposta({"items": [{"id": VIDEO, "snippet": {"channelId": CANAL},
                                         "status": {"privacyStatus": "private", "uploadStatus": "uploaded"}}]})

        self.rede.side_effect = rede
        falha = studio.post("publicar", dados)
        self.assertEqual(falha["erro"]["codigo"], "rede_indisponivel")
        self.assertIsNone(falha["recibo"]["video_id"])
        self.assertNotIn(UPLOAD_URL, repr(falha))
        self.assertEqual(studio.post("publicar", dados)["recibo"]["video_id"], VIDEO)
        self.assertEqual(passos, ["iniciar", "bytes 0-10/11", "bytes */11"])

    def test_agendamento_passado_e_caminho_fora_do_episodio_sao_recusados(self):
        self.conectar_fixture(studio._ENVIAR, studio._AGENDAR)
        dados = self.criar_pacote()
        passado = studio._iso(AGORA - timedelta(minutes=1))
        self.assertEqual(studio.post("publicar", {**dados, "agendar_em": passado})["erro"]["codigo"],
                         "agendamento_invalido")
        fora = self.raiz / "arquivo.mp4"
        fora.write_bytes(b"fora")
        self.assertEqual(studio.post("publicar", {**dados, "video": str(fora)})["erro"]["codigo"], "midia_invalida")
        self.rede.assert_not_called()

    def test_cli_retorna_status_json_e_codigo_de_erro(self):
        saida = io.StringIO()
        with redirect_stdout(saida):
            self.assertEqual(studio.cli(["get", "analytics", "--json", '{"dias":10}']), 0)
        self.assertEqual(json.loads(saida.getvalue())["atual"]["inicio"], "2026-11-17")
        with redirect_stdout(io.StringIO()):
            self.assertEqual(studio.cli(["post", "youtube", "--json", "[]"]), 1)


if __name__ == "__main__":
    unittest.main()

