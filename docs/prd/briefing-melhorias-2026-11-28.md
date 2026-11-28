# Briefing — próximas melhorias do Studio OS (estúdio de 1 clique)

**Data:** 28/11/2026 · **Projeto:** `C:\Users\empre\Documents\sistema edicao 2026 youtube` · **Base:** story 2.1 (Studio OS)

Este briefing detalha seis melhorias, em ordem de prioridade. Para cada uma ele descreve:

- **Por que fazer:** o problema que hoje atrapalha.
- **Como está hoje:** levantado no código em 28/11.
- **O que construir:** com os arquivos envolvidos.
- **Como deve ficar a tela.**
- **Critérios de aceite:** o resultado final esperado, verificável.
- **Cuidados**, o que fica fora e uma estimativa de esforço.

Cada item deve virar uma story em `docs/stories/` antes de ser implementado (fluxo AIOS: @sm cria → @po valida → @dev implementa → @qa revisa). As estimativas consideram uma sessão de trabalho com IA.

| # | Melhoria | Prioridade | Esforço | Depende de |
|---|----------|-----------|---------|------------|
| 1 | Projeto no git com histórico próprio | Urgente | ~30 min | — |
| 2 | Progresso real da exportação final | Alta | ~2 h | — |
| 3 | Publicar direto no YouTube | Alta | ~4–6 h + configuração do Google | 1 |
| 4 | Editor de timeline visual | Média | ~2–3 dias | 1, 2 |
| 5 | Trilha sonora (biblioteca, clima por canal, escolha por vídeo) | Média | ~1 dia | — |
| 6 | Pequenas melhorias de qualidade | Baixa | ~3 h no total | — |

---

## 1. Projeto no git com histórico próprio

### Por que fazer
Hoje não existe nenhum ponto de restauração do código. Tudo o que foi construído (motor, painel Studio OS, mistura de imagens, acompanhamento, editor de takes) existe só no disco. Várias sessões de IA (Claude, Codex) editam os mesmos arquivos. Um erro de uma delas, um "apagar pasta" ou uma migração mal feita, como a da pasta antiga `Videos\VIDEOS CLAUDE CODE\fluxo-video`, que ficou vazia, não teria volta.

### Como está hoje
- O único repositório git ativo é o da pasta do usuário inteira, `C:\Users\empre`, na branch `feat/estudio-1-clique`. Ele **não tem nenhum commit**, e o `git status` lista a pasta pessoal toda: Documentos, Downloads, `.ssh`, `NTUSER.DAT` etc.
- Esse repositório gigante é perigoso: um `git add .` lá colocaria arquivos pessoais e chaves no índice.
- O projeto já tem um `.gitignore` bom, que ignora:
  - `.env`, `.venv/`, `motion/node_modules/` e `modelos/`;
  - `episodios/*/trabalho/` e `episodios/*/saida/`;
  - os vídeos baixados (`px_*`, `pb_*`);
  - `acervo/`, `trilhas/`, `referencias/`, `imagens_ia_cache/`, `painel_entradas/`, `studio_dados/` e as imagens `painel/canal-*`.

### O que construir
1. Rodar `git init` **dentro** de `Documents\sistema edicao 2026 youtube`, com branch `main`. O repositório aninhado passa a valer para essa pasta, e o repositório da pasta do usuário não é tocado nesta tarefa.
2. Completar o `.gitignore` com:
   - `studio_os.sqlite3`, porque guarda dados locais do painel e não código;
   - `*.sqlite3-wal` e `*.sqlite3-shm`;
   - `episodios/*/narracao.wav`, `episodios/*/fontes/*.mp4` e `episodios/*/fontes/imagens/`, porque mídia não vai para o git;
   - `__pycache__/`, que já está, e `*.pyc`;
   - `.claude/` local, se existir.
3. Antes do primeiro commit, rodar `git status --ignored` e conferir dois pontos: (a) **nenhum** `.env`, token ou chave entra; (b) o tamanho total do que será versionado fica abaixo de ~20 MB. Se algum arquivo passar de 5 MB, investigar antes de versionar.
4. Primeiro commit: `chore: versiona o Studio OS (estado de 28/11/2026)`. Depois, commits atômicos por story, com mensagem convencional e ID da story, por exemplo `feat: mistura vídeo × imagem [Story 2.1]`.
5. Opcional, só com confirmação do usuário: criar um repositório **privado** no GitHub e enviar com `git push`, que é atribuição do @devops. Nunca público, porque o código cita caminhos pessoais.
6. Documentar no `README.md` uma seção "Histórico e restauração" com `git log`, `git diff` e `git restore <arquivo>`.

### Critérios de aceite
- [ ] `git -C "<projeto>" log --oneline` mostra pelo menos 1 commit, e `git rev-parse --show-toplevel` aponta para a pasta do projeto, não para `C:\Users\empre`.
- [ ] `git ls-files | grep -i -E "\.env$|token|secret|\.sqlite3$"` não retorna nada.
- [ ] `git count-objects -vH` mostra menos de 20 MB.
- [ ] A suíte (`.venv\Scripts\python -m unittest discover -s tests`) passa igual depois do commit.
- [ ] Apagar um arquivo de teste e rodar `git restore` traz o arquivo de volta.

### Cuidados
- **Não** fazer commit no repositório da pasta do usuário e **não** apagar o `.git` de lá sem pedido explícito, porque ele pode ser de outra ferramenta.
- As sessões de IA paralelas precisam combinar quem faz commit, para evitar duas sessões commitando ao mesmo tempo.

### Fora do escopo
- Integração contínua (CI) e GitHub Actions; ficam para depois do repositório remoto.

---

## 2. Progresso real da exportação final

### Por que fazer
Na tela de acompanhamento, a montagem de um vídeo longo ficou travada em "551 de 551" por mais de uma hora. Os takes individuais são rápidos, e quase todo o tempo vai na **exportação final do FFmpeg**: mixagem da voz, trilha e legendas, codificação H.264 e normalização de volume. Hoje essa fase é um único passo sem andamento, e o usuário não sabe se travou.

### Como está hoje
- `motor/render.py` chama `rodar(ff, cwd=...)` na exportação. `rodar()`, em `motor/util.py`, usa `subprocess.run(capture_output=True)`, então só devolve a saída no fim.
- O contador da tela vem de linhas `[progresso] x/y msg` (`util.progresso`), que o painel lê em `Fila._linha` e mostra em `trabalho.progresso`.
- O render emite `progresso(k, n+1)` por take e `progresso(n+1, n+1, "exportando o vídeo final")` antes da exportação. É por isso que o contador fica cheio enquanto a etapa mais longa ainda roda.
- O mesmo render roda de novo para o formato vertical e os Shorts.

### O que construir
1. **Nova função em `util.py`: `rodar_ffmpeg_com_progresso(cmd, duracao_s, rotulo, cwd)`.**
   - Acrescenta ao comando `-progress pipe:1 -nostats`.
   - Lê o stdout linha a linha com `subprocess.Popen`, interpreta `out_time_us=` (ou `out_time_ms=`) e `speed=`.
   - A cada ~1 s chama `progresso(segundos_feitos, duracao_total, f"{rotulo} · {mm:ss} de {mm:ss} · {speed}x · faltam ~{eta}")`.
   - Guarda o stderr para a mensagem de erro, com o mesmo formato de `ErroFluxo` do `rodar()`.
   - Na exceção ou no cancelamento, mata o processo para não deixar ffmpeg órfão.
2. **Usar essa função na exportação final de `render.py`**, a chamada `rodar(ff, cwd=ep.trabalho)` perto do log `exportando WxH`, e nas exportações vertical e de Shorts.
3. **Dividir o passo Montagem em duas fases na barra:** "Renderizando takes (x de y)" e "Exportando (mm:ss de mm:ss)". O contador da tela passa a mostrar o tempo do vídeo exportado em vez de "551 de 551".
4. **Estimativa de tempo restante:** `(duração_total − feito) / speed`. Mostrar só depois de 5 s de exportação, para a estimativa se estabilizar.
5. Opcional: o mesmo leitor serve para os segmentos do Remotion (`Rendered X/Y`) e para a concatenação.

### Como deve ficar a tela
Durante a exportação:
- **Nesta etapa:** `12:30 de 21:00`.
- **Linha da barra:** `exportando o vídeo final (horizontal) · 2,4x · faltam ~3 min`, com a barra avançando em proporção.
- **Vertical e Shorts:** o rótulo muda para `(vertical)` e `(Short 1 de 3)`.

### Critérios de aceite
- [ ] Num episódio de ao menos 5 minutos, a barra da exportação avança de forma contínua, atualizando no máximo a cada 2 s, sem ficar parada por mais de 10 s com o FFmpeg trabalhando.
- [ ] O tempo restante estimado erra por menos de 30% na segunda metade da exportação.
- [ ] O cancelamento pelo botão "Parar produção" encerra o FFmpeg em até 3 s, sem ffmpeg órfão no Gerenciador de Tarefas.
- [ ] Erro do FFmpeg continua aparecendo na aba Diagnóstico com as últimas linhas do stderr.
- [ ] O MP4 final é idêntico ao de antes: mesma duração e codecs, e a verificação passa.
- [ ] Teste unitário do leitor de progresso com uma saída falsa de `-progress`, cobrindo linhas `out_time_us`, `speed=N/A` e `progress=end`.

### Cuidados
- `-progress` escreve no stdout. Não misturar com a saída que já é lida; o stderr segue capturado à parte.
- Windows: usar `encoding="utf-8", errors="replace"` e ler sem bloquear a thread da fila.

---

## 3. Publicar direto no YouTube

### Por que fazer
É o que fecha o "1 clique": hoje o vídeo sai pronto, com título, descrição, tags, capítulos e thumbnail, mas o usuário ainda precisa abrir o YouTube Studio, enviar e copiar tudo à mão.

### Como está hoje (boa notícia)
Boa parte já está **escrita** em `motor/studio_integracoes.py`, feita na migração do Codex:
- **Conexão OAuth para Desktop App:** `_conectar` e `_processar_oauth` sobem um servidor local de retorno, com escopos mínimos por função (`youtube.readonly`, `youtube.upload`, `youtube.force-ssl` para agendar).
- **Envio do vídeo em modo retomável:** `_enviar_video`, com `uploadType=resumable` e retomada pelo offset.
- **Status inicial:** sempre `privacyStatus: "private"`, com `selfDeclaredMadeForKids` e `containsSyntheticMedia`.
- **Agendamento:** `_agendar_google` usa `publishAt`.
- **Capa:** `_enviar_capa` chama `thumbnails/set`.
- **Leitura de volta:** `_ler_video` e `_recibo_leitura` confirmam o que o YouTube gravou.
- **Trava contra envio duplicado:** `_bloquear_publicacao`.
- **Tela de conexão** em Configurações (`painel/studio-extras.js`).

Ainda **não foi testado** de ponta a ponta. O `.env` **não tem** `STUDIO_YOUTUBE_CLIENT_ID` nem `STUDIO_YOUTUBE_CLIENT_SECRET`, e na story 2.1 a tarefa "Automação e publicação (AC2, AC6)" segue aberta.

### O que construir
1. **Configuração no Google, feita pelo usuário com um guia passo a passo:**
   - **Projeto:** criar um projeto no Google Cloud Console e ativar a **YouTube Data API v3** (também a YouTube Analytics API, para os números do painel).
   - **Tela de consentimento:** tipo "Externo", em modo **Teste**, com o e-mail do usuário como usuário de teste.
   - **Credencial:** tipo **App para computador (Desktop)**.
   - **Chaves no `.env`:** o usuário cola `STUDIO_YOUTUBE_CLIENT_ID` e `STUDIO_YOUTUBE_CLIENT_SECRET`. Nunca pelo chat.
   - **Limitação a avisar:** em modo Teste, o token de atualização expira em 7 dias. Para não expirar, é preciso publicar o app, e a verificação do Google pode ser exigida para o escopo de upload.
2. **Guia no painel:** em Configurações > YouTube, um passo a passo numerado com os links certos do Console e um botão "Testar conexão" que lê o canal e mostra nome e avatar.
3. **Botão "Publicar no YouTube"** na tela do vídeo e na aba Arquivos do acompanhamento, quando o status for "entregue". Ele abre uma janela de revisão com:
   - **Canal conectado:** nome e avatar. Se o perfil tem `youtube_id`, confere que é o mesmo canal (`_validar_canal`).
   - **Título:** escolhido entre as opções, com contador de caracteres.
   - **Descrição e tags:** editáveis.
   - **Capítulos:** já na descrição.
   - **Thumbnail:** a principal.
   - **Privacidade:** Privado, Não listado ou Agendado (data, hora e fuso de Brasília). Público direto só com confirmação dupla.
   - **"Conteúdo alterado ou sintético":** marcado automaticamente quando a mistura tiver imagens de IA (`timeline.mistura.imagens_pct > 0` ou itens `gerada_por_ia`), com explicação.
   - **"Feito para crianças":** padrão do canal.
   - **Botão final:** "Enviar como privado/agendado". Nunca envia sem esse clique.
4. **Acompanhamento do envio na mesma tela de produção:**
   - **Novo passo "Publicação":** % de upload, depois "processando no YouTube" e depois "agendado para 30/11 18:00" ou "privado".
   - **Persistência:** o `video_id` devolvido fica gravado em `saida/publicacao.json` e no calendário (o calendário editorial já distingue plano, envio, agendamento e publicação).
5. **Falhas:**
   - **Capa:** se a capa falhar depois do upload, a tentativa seguinte reenvia **só a capa** para o mesmo `video_id`, sem duplicar o vídeo.
   - **Cota diária da API:** se estourar (cerca de 6 envios por dia na cota padrão de 10.000 unidades; 1 envio custa 1.600), o painel avisa e oferece **exportar o pacote** (PUBLICAR.md + MP4 + capa) para o envio manual.
6. **Linha de comando:** `fv publicar <episodio> --privacidade private|unlisted --agendar "2026-11-30 18:00"`, com o mesmo fluxo e a mesma trava.

### Critérios de aceite
- [ ] Com as credenciais no `.env`, "Testar conexão" mostra o canal certo.
- [ ] Um episódio de teste é enviado como **privado**. No YouTube Studio, título, descrição, tags, thumbnail e o selo de conteúdo sintético batem com o que foi revisado.
- [ ] O agendamento para uma data futura aparece no YouTube Studio como "Programado" no horário de Brasília correto, e o calendário do painel muda para "agendamento confirmado".
- [ ] Clicar duas vezes em "Enviar" ou repetir após uma queda de conexão **não** cria um segundo vídeo. O histórico mostra o mesmo `video_id`.
- [ ] Simular a falha da capa e retomar faz a capa chegar ao mesmo vídeo.
- [ ] Sem credenciais, o botão aparece desabilitado com o link para o guia, e o "Exportar pacote" funciona.
- [ ] Testes: os testes existentes de OAuth e upload simulados continuam passando, e novos testes cobrem a janela de revisão (validações) e a marcação automática de conteúdo sintético.

### Cuidados
- **Nunca** publicar como público automaticamente; o padrão é privado ou agendado. O usuário decide cada envio.
- Os tokens ficam no servidor local (`studio_dados`, fora do git) e nunca aparecem no navegador nem nos logs.
- Respeitar as regras do YouTube: thumbnail que representa o vídeo, declaração de IA e material de banco com licença registrada nos créditos.

### Fora do escopo
- Publicação em TikTok e Instagram; existe a skill `short-video-distribution` para uma fase futura.
- Responder comentários.

---

## 4. Editor de timeline visual

### Por que fazer
A edição já funciona: trocar o take, escolher a sugestão do CLIP ou qualquer clipe e ajustar o início, com re-render automático. Mas ela é feita por uma **lista de formulários**, uma cena por cartão. Para revisar um vídeo de 10 minutos, com cerca de 150 takes, isso é lento. O usuário pediu explicitamente "a parte de edição de vídeo funcional", e o próximo nível é uma timeline de verdade.

### Como está hoje
- `timeline.json` tem `video` com itens `{id, tipo: clipe|motion, inicio, fim, paragrafo, fonte, entrada, saida, selecao, confianca, revisar, candidatos[], movimento}`, além de `narracao`, `trilha`, `legendas` e `mistura`.
- A aba Mídia (`painel/studio-paginas.js`, função `midia`) mostra o editor de takes em lista, e a troca vai por `POST /api/studio/midia` (ação `trocar`) seguido do render encadeado (`Fila.adicionar(..., encadeado=True)`).
- O render tem cache por take: só o take trocado é refeito, mas a exportação final é sempre completa.
- A transcrição tem os tempos de cada palavra em `trabalho/transcricao.json`.

### O que construir
1. **Nova rota `#/edicao/<episodio>`**, que também abre pelo botão "Editar" no acompanhamento e na tela do vídeo. Layout em três áreas:
   - **Monitor no topo:** player do MP4 atual. Ao clicar num take, ele pula para o trecho e toca do clipe de origem a janela exata (`fonte#t=entrada,saida`), mesmo antes do render.
   - **Painel lateral do take selecionado:**
     - parágrafo e trecho do roteiro falado naquele momento (das palavras da transcrição);
     - busca usada e nota do CLIP;
     - origem e licença;
     - a lista de **sugestões** com miniaturas;
     - **"Trocar por…"**, que abre a galeria de todos os clipes do episódio;
     - campo de início e movimento (zoom ou deriva);
     - para imagem, a duração do movimento.
   - **Timeline embaixo, com zoom horizontal:**
     - **Faixa 1, Vídeo:** um bloco por take com a miniatura do quadro central. Blocos de imagem de IA ou do usuário têm um selo; os marcados `revisar` ficam com borda âmbar.
     - **Faixa 2, Narração:** a forma de onda da voz, com os parágrafos separados.
     - **Faixa 3, Legenda:** o texto curto do que é falado.
     - **Faixa 4, Trilha:** blocos das músicas, com o volume.
     - **Agulha de reprodução** sincronizada com o monitor.
2. **Interações:**
   - **Clicar num bloco:** seleciona e toca.
   - **Arrastar as bordas** entre dois takes: muda o ponto de corte, mantendo a soma igual e a narração intacta. Com encaixe ("snap") no início de palavras, usando `transcricao.json`.
   - **Arrastar o conteúdo dentro do bloco**, com a tecla Alt: muda a `entrada`, isto é, que pedaço do clipe aparece.
   - **Soltar um clipe da galeria** sobre um bloco: troca o take.
   - **Teclado:** espaço toca e pausa; ←/→ vai para o take anterior ou o próximo; T troca pela próxima sugestão; Ctrl+Z desfaz.
   - **Marcar como revisado:** limpa o `revisar`.
3. **Salvar e renderizar:**
   - **As edições acumulam** num rascunho (`trabalho/timeline_rascunho.json`), com desfazer e refazer.
   - **"Aplicar e renderizar"** grava a `timeline.json` (guardando a anterior em `trabalho/timeline_anterior.json`) e enfileira só `render` e as etapas seguintes. O render reaproveita o cache dos takes não mexidos.
   - **Aviso de rascunho** não aplicado ao sair da página.
4. **Back-end:**
   - `GET /api/edicao/<ep>`: timeline + fontes + miniaturas + forma de onda.
   - `POST /api/edicao/<ep>/aplicar`: valida a timeline antes de gravar.
   - **Validações:** sem buracos nem sobreposições; `entrada + duração ≤ duração da fonte`; fonte existente em `fontes.json`; nada fora da duração da narração.
   - **Miniaturas:** reaproveitar `trabalho/analise/quadros/<fonte>/`, que já existe pela análise.
   - **Forma de onda:** gerada uma vez com ffmpeg (`showwavespic`) ou como pontos em JSON a partir do `narracao.wav`.
5. **Desempenho:** abrir um vídeo de 150 takes em menos de 2 s, carregando as miniaturas sob demanda (lazy).

### Critérios de aceite
- [ ] Num episódio real de 3 a 5 minutos, o usuário consegue, só pela timeline:
  - (a) trocar 3 takes por sugestões;
  - (b) mover um ponto de corte e encaixar no início de uma palavra;
  - (c) mudar o pedaço visível de um clipe;
  - (d) aplicar e ver o MP4 novo refletindo as três mudanças.
- [ ] O render depois da aplicação refaz só os takes alterados; o log mostra os demais vindo do cache.
- [ ] Desfazer e refazer funcionam em pelo menos 20 passos; recarregar a página com rascunho pendente oferece "continuar rascunho".
- [ ] Timeline inválida (por exemplo, `entrada` além do fim do clipe) é recusada com mensagem clara, sem corromper a `timeline.json`.
- [ ] Uso só pelo teclado funciona: navegação entre takes, tocar e trocar.
- [ ] Testes do validador de timeline e das rotas novas.

### Cuidados
- A narração é a espinha dorsal: o editor **não** permite mudar a duração total nem desalinhar a voz; os cortes só movem as bordas entre takes.
- A edição manual de `timeline.json` continua valendo, e o editor lê o que estiver no arquivo.

### Fora do escopo
- Cortar e reordenar a narração.
- Adicionar camadas livres de texto.
- Efeitos de transição por take (fica no perfil).

---

## 5. Trilha sonora

### Por que fazer
Todos os vídeos de teste saíram com o aviso "sem trilha: coloque músicas em trilhas/". Vídeo de YouTube sem trilha soa vazio e perde retenção.

### Como está hoje
- **Mixagem:** já está pronta em `render.py`, com trilha a −20 dB, **ducking** (abaixa a música quando a voz entra, via `sidechaincompress`), fade de 1,5 s e normalização para −14 LUFS.
- **Escolha das músicas:** `banco.preparar_trilhas` copia até 3 músicas da biblioteca do canal (`estudio.trilhas`, padrão `["trilhas"]`), em rodízio por episódio. Respeita `_licenca.json` (em canal monetizado, só `uso_comercial` diferente de `false`).
- **Importação:** já existe na linha de comando, `fv acervo importar <pasta> [--origem mixkit]`, que manda os áudios para `trilhas/`. Não há tela de envio de músicas e a pasta `trilhas/` não existe.

### O que construir
1. **Bibliotecas > Trilhas, na tela:**
   - **Envio de música:** MP3, WAV, M4A ou FLAC, até 100 MB, por arrastar e soltar.
   - **Campos por música:**
     - **Origem**, com sugestões: "Mixkit", "YouTube Audio Library", "Pixabay Music", "Comprada" e "Minha".
     - **Licença e "uso comercial":** sim, não ou desconhecido.
     - **Clima:** tensa, épica, calma, alegre, misteriosa, emocional, corporativa ou documental.
     - **Energia:** 1 a 5.
   - **Ao salvar:** grava em `trilhas/<clima>/` e atualiza o `_licenca.json`. O BPM e a duração são medidos sozinhos.
   - **Lista:** player curto (prévia de 15 s), filtros por clima e um selo "OK para monetizar" ou "não usar em canal monetizado".
   - **Guia na tela** de onde baixar música livre com segurança: YouTube Audio Library, Mixkit, Pixabay Music. **Download manual, nunca automatizado**, como já combinado para o Mixkit (os termos proíbem robô).
2. **Clima por canal:** em Meus canais, um cartão "Trilha" com:
   - climas preferidos (seleção múltipla);
   - volume da trilha (−26 a −12 dB, padrão −20);
   - intensidade do ducking;
   - a opção "trocar de música a cada parágrafo longo" ou "uma música por vídeo".

   Grava em `perfis/<canal>.json` > `estudio.trilha` e `audio`.
3. **Escolha automática melhor:** em vez do rodízio cego, `preparar_trilhas` filtra pelo clima do canal e usa o tom do roteiro (o LLM já classifica o tema; acrescentar um campo `clima` no `roteiro.json`). Prefere duração ≥ vídeo e, se for menor, emenda duas músicas do mesmo clima com crossfade.
4. **Escolha por vídeo:**
   - **Na aba Mídia ou na timeline (item 4):** "Trocar música", com uma lista filtrada e prévia, e "Aplicar", que refaz só a exportação.
   - **No formulário de novo vídeo:** campo "Clima da trilha", opcional.
5. **Créditos:** músicas que exigem atribuição entram sozinhas na descrição, pois `publicacao.py` já monta os créditos de mídia; estender para as trilhas.

### Critérios de aceite
- [ ] Enviar 5 músicas pela tela, com clima e licença, cria os arquivos em `trilhas/<clima>/` e o `_licenca.json` correto.
- [ ] Um canal com clima "misteriosa" gera um vídeo cuja trilha veio só dessa pasta; o log diz qual música foi escolhida e por quê.
- [ ] Em canal monetizado, uma música marcada "uso comercial: não" nunca é escolhida (teste automatizado).
- [ ] No MP4 final, a música fica audível nas pausas e abaixa quando a voz entra; a medição dá −14 LUFS ±1.
- [ ] Trocar a música de um vídeo pronto re-exporta sem refazer narração, mídia nem takes.
- [ ] A descrição gerada inclui o crédito quando a licença pede atribuição.

### Cuidados
- Não incluir nem baixar músicas protegidas. Se a origem for desconhecida, o selo fica "não usar em canal monetizado" até o usuário confirmar.
- Content ID: mesmo músicas "livres" podem gerar reivindicação. Registrar origem e link para contestar.

---

## 6. Pequenas melhorias de qualidade

### 6.1 Aviso quando o vídeo ficar pronto
**Por quê:** produções longas levam mais de 1 hora, e o usuário sai da frente do computador.

**O quê:**
- **Notificação no navegador:** ao terminar (ok ou erro), o painel usa a Notification API, pedindo permissão na primeira produção, com "Vídeo pronto: <título>" ou "A produção parou em <etapa>". Clicar na notificação abre o acompanhamento.
- **Som curto e título da aba:** quando o painel está aberto, toca um som curto (com opção de desligar em Configurações) e a aba muda o título para "✓ Pronto — Studio OS".
- **Painel fechado:** notificação do Windows pelo próprio servidor (PowerShell `New-BurntToastNotification` se instalado, ou o `msg` nativo). Opcional e desligado por padrão.

**Aceite:**
- [ ] Com o painel em outra aba, terminar uma produção mostra a notificação em até 5 s.
- [ ] Com a permissão negada, nada quebra e fica só a mudança no título da aba.

### 6.2 Custo da IA antes de produzir
**Por quê:** a cota grátis da Cloudflare é de cerca de 170 imagens por dia e zera às 21h de Brasília. Com a mistura em 50% ou mais, um vídeo longo pode consumir a cota sem aviso.

**O quê:**
- **No cartão "Vídeo × imagens"**, no canal, no vídeo e no novo vídeo, mostrar "este vídeo deve usar ~N imagens de IA · cabem M hoje". N sai da duração-alvo, do take médio e da %. M vem de `imagens_ia.resumo_uso()`.
- **Se N > M:** aviso âmbar oferecendo "produzir mesmo assim (o banco de vídeos completa o que faltar)" ou "agendar para depois das 21h".

**Aceite:**
- [ ] A estimativa fica a ±25% do que foi realmente gerado num vídeo de teste.
- [ ] O aviso aparece quando a cota não basta.

### 6.3 Encerrar o painel antigo da porta 8765
**Por quê:** um painel antigo ainda roda a partir da pasta apagada `Videos\VIDEOS CLAUDE CODE\fluxo-video`. O atalho ou o favorito pode abrir essa versão velha, sem as melhorias e gravando em lugar errado.

**O quê:**
- O usuário fecha a janela do servidor antigo, ou um script `ferramentas/encerrar-painel-antigo.ps1` mostra o processo que escuta na porta 8765 e o caminho dele e pede confirmação antes de encerrar. Encerrar processos exige confirmação explícita.
- Conferir que `Estudio.cmd` e os atalhos apontam para a pasta nova e para a porta certa.
- **Proteção no painel:** ao subir, se a porta padrão estiver ocupada por outra pasta, mostrar "existe um painel antigo rodando em <pasta>" em vez de só "porta ocupada".

**Aceite:**
- [ ] `netstat -ano | findstr :8765` não mostra processo, ou mostra só o painel da pasta nova.
- [ ] Abrir pelo atalho cai na versão nova, com o menu "Acompanhamento" presente.

### 6.4 Prévia ao vivo mais fiel na montagem
**Por quê:** hoje a prévia do acompanhamento mostra o segmento com a data de modificação mais recente. Quando o take vem do cache, ela pode exibir um trecho antigo.

**O quê:**
- **Progresso com o arquivo:** o render emite junto do `progresso` o caminho do segmento atual (por exemplo `[progresso] 10/11 renderizando v007 | arquivo=trabalho/segmentos/horizontal/v007_x.mp4`), e a tela usa esse arquivo.
- **Durante a exportação:** mostrar o quadro já exportado, por exemplo um quadro a cada 30 s extraído do arquivo temporário, ou só a thumbnail com "exportando".

**Aceite:**
- [ ] Durante a montagem, a prévia corresponde ao take indicado no contador.

---

## Regras gerais para todas as melhorias

- **Uma story por item** em `docs/stories/`, com checklist e File List; o Change Log da 2.1 recebe uma linha por entrega.
- **Qualidade:**
  - a suíte `python -m unittest discover -s tests` passa;
  - `node --check` passa em todos os JS alterados;
  - a nova funcionalidade ganha testes, incluindo os casos de erro;
  - o teste visual no painel é feito pelo navegador, numa porta de teste (8767 ou 8769), sem derrubar o painel do usuário.
- **Chaves e segredos:** só no `.env` da pasta do projeto, nunca pelo chat, nunca no git, nunca no navegador.
- **Ações externas ou irreversíveis**, que ficam com o usuário:
  - envio ao YouTube;
  - push para o GitHub;
  - encerrar processos;
  - apagar arquivos.
- **Várias sessões de IA no mesmo projeto:** antes de editar, avisar a outra sessão quais arquivos serão mexidos, como foi feito com `painel.py`, `banco.py`, `montagem.py` e `studio-paginas.js`, e esperar a liberação.
- **Idioma e escrita:** todo o texto da interface em português do Brasil, com acentuação correta.
- **Visual:** seguir o estilo atual do Studio OS (fundo escuro, vermelho `#fa443a`, fonte Inter, cartões com borda fina) e o padrão da tela de Acompanhamento.

## Resultado final esperado (visão do conjunto)

1. **Código protegido:** o usuário trabalha sabendo que cada mudança tem histórico e volta.
2. **Produção acompanhada do início ao fim:** cronômetro, contador e prévia em todas as etapas, inclusive a exportação longa, com tempo restante, e um aviso quando acaba.
3. **Edição como num editor de vídeo:** o vídeo é revisado e corrigido numa timeline com miniaturas, voz e legenda, e só o necessário é renderizado de novo.
4. **Som de vídeo profissional:** trilha no clima do canal, voz sempre na frente e volume no padrão do YouTube.
5. **Publicação em 1 clique:** a partir da tela do vídeo, com revisão, privado ou agendado, capa, capítulos e declaração de IA, sem abrir o YouTube Studio e sem risco de duplicar.
