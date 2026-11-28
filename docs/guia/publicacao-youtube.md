# Publicar no YouTube pelo Studio OS

## Configurar a conta

1. Crie ou selecione um projeto no Google Cloud e habilite a **YouTube Data API v3**. Para métricas, habilite também **YouTube Analytics** e **YouTube Reporting**. [Criar projeto](https://console.cloud.google.com/projectcreate) · [Data API](https://console.cloud.google.com/apis/library/youtube.googleapis.com) · [Analytics API](https://console.cloud.google.com/apis/library/youtubeanalytics.googleapis.com) · [Reporting API](https://console.cloud.google.com/apis/library/youtubereporting.googleapis.com)
2. Na plataforma Google Auth, preencha a identidade do app e configure **Público-alvo → Externo → Em teste**. Adicione como usuário de teste o e-mail que administra o canal. [Público-alvo](https://console.cloud.google.com/auth/audience)
3. Crie um cliente OAuth do tipo **App para computador**. No `.env` da pasta do Studio OS, preencha `STUDIO_YOUTUBE_CLIENT_ID` e `STUDIO_YOUTUBE_CLIENT_SECRET` com os valores do cliente. Edite o arquivo localmente. Reabra o painel. [Clientes OAuth](https://console.cloud.google.com/auth/clients) · [OAuth Desktop](https://developers.google.com/identity/protocols/oauth2/native-app)
4. Em **Configurações → YouTube**, habilite **Autorizar envio de vídeo e capa**. Para não listado, agendamento ou publicação pública, habilite também **Autorizar agendamento e mudança de privacidade**. Clique em **Conectar canal → Autorizar no Google**. Escolha a conta e o canal. Volte ao painel, clique em **Já autorizei** e então em **Testar conexão** para conferir nome e avatar.
5. Se o perfil local tiver um ID do YouTube vinculado em **Meus canais**, conecte esse mesmo canal. Perfis sem vínculo usam a conta ativa no painel. O modal mostra o canal de destino.

O token de atualização de um app externo **Em teste** dura sete dias para as permissões do YouTube. Reconecte quando a autorização expirar. Colocar o app em produção pode exigir verificação OAuth pelo Google. O Studio OS armazena os tokens e o estado do upload no SQLite privado da integração, por padrão na pasta de dados do perfil Windows do operador. [Validade dos tokens](https://developers.google.com/identity/protocols/oauth2#expiration)

## Revisar, enviar e acompanhar

1. Gere e verifique o vídeo final. Na tela do vídeo, aprove a edição, a thumbnail e o pacote. Abra **Publicar no YouTube** no vídeo ou em **Acompanhamento → Arquivos**.
2. Confirme o canal, escolha ou edite o título e revise descrição (incluindo capítulos e créditos), tags e thumbnail principal. Revise **Feito para crianças** e **Conteúdo alterado ou sintético**. A declaração sintética vem marcada quando a timeline ou os metadados apontam imagens de IA, ou quando a mistura pode incluí-las.
3. Escolha **Privado**, **Não listado** ou **Agendado**. Para agendar, selecione uma pauta existente ou informe data e hora de Brasília. Para **Público**, marque também a confirmação de visibilidade pública. Clique no botão de envio correspondente. O upload começa privado. O Studio OS aplica a visibilidade escolhida depois de enviar a capa.
4. A seção **Publicação** mostra a porcentagem confirmada em bytes pelo YouTube. Quando houver ID, **Atualizar estado do YouTube** consulta processamento, privacidade e agendamento. O recibo e o ID ficam em `saida/publicacao.json`. O calendário acompanha uma pauta vinculada explicitamente ou registra um agendamento criado na própria revisão.
5. Em uma falha, abra a revisão e escolha **Retomar envio**. O envio em andamento usa a mesma sessão e o offset confirmado. Com vídeo já recebido, o Studio OS mantém o ID e retoma o que falta, como a capa. Se o YouTube expirar a sessão sem devolver um ID, confira o canal no YouTube Studio antes de considerar um envio manual.

## Exportar ou usar o CLI

**Exportar pacote** oferece o `PUBLICAR.md`, o vídeo final, a thumbnail principal e o Markdown com os metadados editados nesta revisão. Use esses arquivos para subir manualmente no YouTube Studio quando a conexão ou a cota estiver indisponível.

O Google documenta **100 chamadas por dia** para `videos.insert`, com custo de uma unidade por chamada no bucket próprio **Video Uploads**. Confira a cota do seu projeto no Console. A atualização de privacidade e o upload de capa usam operações próprias. [Quota de videos.insert](https://developers.google.com/youtube/data/reference/rest/v3/videos/insert) · [Cotas no Console](https://console.cloud.google.com/apis/api/youtube.googleapis.com/quotas)

```powershell
.\fv.ps1 publicar meu-episodio
.\fv.ps1 publicar meu-episodio --privacidade private --confirmar
.\fv.ps1 publicar meu-episodio --agendar "2026-12-10 18:00" --confirmar
.\fv.ps1 publicar meu-episodio --status
.\fv.ps1 publicar meu-episodio --verificar
.\fv.ps1 publicar meu-episodio --retomar --confirmar
```

A primeira chamada revisa o pacote local. Para não listado, use `--privacidade unlisted`. Em um perfil sem vínculo, `--canal-id` seleciona uma conta conectada. A data de agendamento pode ser uma hora de Brasília ou um ISO 8601 com fuso. `--status` lê apenas o estado local e `--verificar` consulta o YouTube. A retomada reutiliza o pedido registrado, incluindo metadados, canal e visibilidade.
