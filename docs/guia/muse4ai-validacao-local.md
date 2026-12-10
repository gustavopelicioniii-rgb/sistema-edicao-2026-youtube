# Muse4AI — configuração local e resultados da validação

Validação realizada no Windows em 10 de dezembro de 2026. O Muse4AI é um projeto independente em beta pública. O README do projeto informa que ele se destina a uso não comercial. [Projeto Muse4AI](https://github.com/andrew-babo/muse4ai)

## Configuração realizada

- Foi instalada e aberta a versão `2.1.0-beta.3` do Muse4AI. O SHA-256 do instalador conferiu com o publicado pelo mantenedor. [Download e checksum](https://muse4ai.andrewbabo.com/download)
- A conta Muse foi configurada por login manual. O método de execução da conta foi alterado para **HTTP only** e confirmado pela API como `mode: http`. [Modos de conexão](https://muse4ai.andrewbabo.com/docs/proxies-and-modes)
- A API foi habilitada em **Settings → API & agent**. O Windows confirmou que o serviço escuta em `127.0.0.1:47821`.
- No `.env` local, foram configuradas `MUSE4AI_URL=http://127.0.0.1:47821` e `MUSE4AI_KEY` em linhas separadas. A chave tem escopo `generate` e o Git ignora o arquivo `.env`. [Permissões da chave](https://muse4ai.andrewbabo.com/docs/api-keys)

## Contrato conferido na API local

- `GET /v1/health` e `GET /v1/openapi.json` responderam com HTTP 200. O contrato informou a versão `2.1.0-beta.3`.
- `GET /v1/status` respondeu com HTTP 200 usando a chave local e informou uma conta pronta. Sem chave, respondeu com HTTP 401. Com a chave de geração, `GET /v1/accounts` respondeu com HTTP 403.
- `POST /v1/jobs` exige `kind` (`image` ou `video`) e `prompt`. O contrato também expõe `mode` (`text` ou `reference`), `reference_id`, `reference_asset_id`, `reference_ids`, `repeat`, `account` e `site`. Proporção e duração não aparecem como campos próprios no corpo de geração.
- O acompanhamento é pelo identificador em `GET /v1/jobs/{id}`. O contrato descreve as saídas em `outputs[]`, com `asset_id`, `download_url`, `mime`, dimensões e `duration_ms`. A rota de conteúdo descrita é `GET /v1/assets/{id}/content`. O teste de geração ainda não chegou à etapa de download. [Referência REST](https://muse4ai.andrewbabo.com/docs/rest-api)

## Resultados dos testes

- **Teste 0 — acesso à API local.** Passou, incluindo a autenticação do status e a confirmação de uma conta pronta.
- **Teste 1 — imagem do farol.** Foi enviado um pedido de imagem 16:9 com `kind: image` e `mode: text`. A API respondeu HTTP 202. Após 125 segundos, a geração ainda estava em preparação. Na checagem feita para este documento, o pedido aparecia como `queued`, sem mídia e sem código de erro. O tempo de geração e o download permanecem sem validação.
- **Testes 2 e 3 — vídeo, lote e episódio.** Pendentes. A validação alternativa com useapi.net também está pendente porque o ambiente não tem `USEAPI_TOKEN` configurado.
- **Regressão inicial.** Os 34 testes existentes de Flow, Gemini, imagens IA e ponte Meta passaram via `unittest`. Esse foi um recorte da suíte. O ambiente virtual não tinha `pytest` instalado.

O trabalho desta sessão foi a instalação, a configuração local e a validação da API. A implementação da ponte no motor, na CLI e no painel depende do primeiro teste de imagem concluído com mídia.
