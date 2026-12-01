# Plano de estruturação do Studio OS — briefing completo

**Data:** 28/11/2026 · **Projeto:** `C:\Users\empre\Documents\sistema edicao 2026 youtube`
**Documentos relacionados:** `docs/prd/briefing-melhorias-2026-11-28.md` (6 melhorias, já em execução) e `docs/stories/2.1` a `2.7`.

Este documento é o plano mestre do que vamos construir a seguir. Ele reúne:

1. **Redesenho das telas antigas:** a parte de montar e revisar o vídeo, que ainda usa o visual da primeira versão.
2. **Diretor de edição com IA:** Claude ou ChatGPT, ligados à sua conta, decidindo a edição.
3. **Material de referência em lote:** subir centenas de imagens, vídeos e documentos de uma vez para o motor usar com base no roteiro.
4. **Habilidades de motion:** o repertório gráfico que o diretor pode usar, como no estilo documentário/Vox.
5. **Estilos de canal:** "Documentário (estilo Vox/Netflix)" e "Montagem com meu material".
6. **Imagens por IA via Cloudflare:** mantidas como estão.
7. **Abertura para novas integrações:** outras APIs e repositórios do GitHub.

Cada fase vira uma ou mais stories em `docs/stories/` (fluxo AIOS: @sm cria → @po valida → @dev implementa → @qa revisa). Nada aqui foi implementado ainda.

---

## 0. Onde estamos (estado em 28/11/2026)

### Já pronto
- **Esteira de produção:** roteiro → narração → mídia → cenas → seleção → montagem → entrega.
  - **Roteiro:** gerado por IA ou o seu.
  - **Narração:** Piper ou ElevenLabs, ou importada por você.
  - **Mídia:** Pexels, Pixabay, acervo local, suas imagens ou imagens geradas pela Cloudflare.
  - **Cenas:** PySceneDetect mais CLIP.
  - **Seleção:** regras do perfil mais CLIP.
  - **Montagem:** FFmpeg mais Remotion (3 cartões animados), com legendas, trilha com ducking e −14 LUFS.
  - **Entrega:** thumbnails, título, descrição, tags, capítulos e Shorts.
- **Painel Studio OS:** visão geral, canais (capa e avatar), calendário, radar e nichos (Garimpo), central de produção, **Acompanhamento** em tempo real, roteiros, narrações, imagens e vídeos (editor de takes, suas imagens, mistura vídeo × imagem), thumbnails, analytics, custos, automações e configurações.
- **IAs já ligadas:**
  - roteiro e textos: Claude API, Claude Code (seu plano) ou Ollama local (gemma3:4b);
  - imagens: Cloudflare Workers AI (FLUX.1 schnell, cota grátis de ~170 por dia).
- **Git:** repositório próprio do projeto criado, com o primeiro commit `de8151b`.

### Em execução em outra sessão (stories 2.2 a 2.7, a partir do briefing de melhorias)

| Story | Assunto | Arquivos já criados |
|---|---|---|
| 2.2 | Histórico local (git) | commit inicial feito |
| 2.3 | Progresso real da exportação | — |
| 2.4 | Publicação no YouTube (OAuth, upload, agendamento) | `motor/studio_integracoes.py` (base do Codex) |
| 2.5 | Editor de timeline visual | `painel/studio-edicao.js` e `.css`, botão "Editar timeline" |
| 2.6 | Biblioteca de trilhas | `painel/studio-trilhas.js` e `.css` (a tela mostra "rota não encontrada": o servidor de teste ainda não foi reiniciado com a rota nova) |
| 2.7 | Qualidade operacional (avisos, previsão de imagens) | `painel/studio-qualidade.js` e `.css` |

**Regra:** este plano **não refaz** essas stories. As fases abaixo partem delas e se encaixam nelas. A fase C, por exemplo, usa a timeline da 2.5 como tela de revisão. Antes de editar arquivos dessas stories, combinar com a sessão que as executa.

### O que ainda é "primeira versão" (o problema da fase A)
As telas geradas por `painel/app.js` com o CSS antigo (`painel/estilo.css`, 401 linhas) ainda têm o visual "estúdio de gravação" do MVP:
- título gigante em caixa alta ("O QUE VAMOS GRAVAR HOJE?");
- claquete listrada;
- rótulos em fonte monoespaçada;
- tira de 10 quadros de etapas;
- monitor "● PROGRAMA".

Isso destoa do Studio OS: Inter, cartões escuros com borda fina, vermelho `#fa443a`, títulos em caixa normal e o padrão da tela de Acompanhamento. As telas afetadas:

| Rota | Função em `app.js` | Uso |
|---|---|---|
| `#/novo` | `telaNovo` | **Montar um vídeo novo:** a tela principal da montagem |
| `#/video/<ep>` | `telaVideo` | Assistir, escolher título e thumbnail, refazer etapas |
| `#/videos` | `telaVideos` | Arquivo de episódios (hoje redireciona para a Central) |
| `#/canais` | `telaCanais` | Meus canais (parte já recebeu cartões novos) |
| `#/bibliotecas` | `telaBibliotecas` | Acervo, trilhas e efeitos |
| `#/config` | `telaConfig` | Chaves, provedores e conexões |

---

## 1. Princípios que valem para tudo

1. **A IA decide e o código executa.** A IA (Claude ou GPT) escolhe *o quê* e *por quê*: take, corte, gráfico, texto na tela. O motor local (FFmpeg, Remotion) faz os pixels. Toda decisão da IA passa por um **validador** antes de virar edição.
2. **Sempre existe plano B.** Sem IA, sem cota ou sem internet, o motor algorítmico atual (regras mais CLIP) monta o vídeo. A IA melhora; nunca é obrigatória.
3. **Local primeiro.** Material, vídeos, tokens e chaves ficam no computador: `.env` e `studio_dados/`, fora do git. Nada é enviado para fora sem o usuário saber o quê e para onde.
4. **O usuário aprova o que é externo ou irreversível:** publicar, gastar cota paga, apagar material ou encerrar processos.
5. **Custo visível antes de gastar.** Toda ação que usa IA paga ou cota mostra a estimativa antes, por exemplo "este vídeo deve usar ~N chamadas e ~M imagens de IA".
6. **Tudo editável depois.** O resultado da IA é um plano de edição legível, aberto na timeline (story 2.5), onde o usuário muda qualquer coisa e renderiza só o que mudou.
7. **Visual único:** Studio OS (Inter, fundo `#08090a`, cartões `#121316`, borda `#27292d`, vermelho `#fa443a`, verde `#50e077`), em português do Brasil com acentuação correta.

---

## 2. Arquitetura alvo

```
            ┌─────────────────────────── ENTRADAS ───────────────────────────┐
            │ tema ou SEU roteiro · SEU áudio (opcional) · MATERIAL EM LOTE    │
            │ (imagens, vídeos, documentos, referências de edição) · canal     │
            └───────────────┬─────────────────────────────────────────────────┘
                            ▼
   ┌─────────────── INGESTÃO DO MATERIAL (Fase B) ───────────────┐
   │ upload em lote → dedupe por hash → miniaturas → CLIP →        │
   │ descrição curta por IA (uma vez, em cache) → catálogo.json    │
   └───────────────┬──────────────────────────────────────────────┘
                   ▼
   ┌─── NARRAÇÃO e TRANSCRIÇÃO com tempo por palavra (já existe) ───┐
   └───────────────┬────────────────────────────────────────────────┘
                   ▼
   ┌──────────────── DIRETOR DE EDIÇÃO (Fase C) ────────────────┐
   │ Provedor: Algoritmo | Claude (plano/API) | GPT (plano/API) |  │
   │ Ollama visão.  Passes: 1 estrutura → 2 material → 3 gráficos │
   │ Entrada: roteiro + tempos + catálogo + estilo + habilidades  │
   │ Saída: PLANO DE EDIÇÃO (JSON)                                 │
   └───────────────┬──────────────────────────────────────────────┘
                   ▼
   VALIDADOR (tempos, arquivos, schema das habilidades) ──falha──► fallback algoritmo
                   ▼
   timeline.json (mesmo formato de hoje + campos novos) ◄──► EDITOR DE TIMELINE (2.5)
                   ▼
   MOTOR DE RENDER: FFmpeg (takes, movimento, LUT, grão) + Remotion (habilidades de motion, Fase D)
                   ▼
   REVISOR IA (opcional): assiste quadros + fala → lista "revisar" ──► timeline
                   ▼
   ENTREGA (thumbnails, textos, Shorts) → PUBLICAÇÃO (2.4)
```

Imagens que faltam: o diretor pode **pedir** imagens novas à Cloudflare (Fase F) com prompt próprio, dentro da cota.

---

## Fase A — Redesenho das telas antigas da montagem

### Objetivo
Trazer `#/novo`, `#/video`, `#/videos`, `#/bibliotecas`, `#/canais` e `#/config` para o design do Studio OS. De quebra, reorganizar a montagem de um vídeo como um **fluxo guiado**, que já prevê as fases B, C e E: estilo, material em lote e motor de edição.

### A.1 `#/novo` vira "Nova produção" (assistente em 3 passos)
Hoje é um formulário único com claquete. Passa a ser uma página com cabeçalho no padrão `os-internal-heading`, uma coluna principal com **3 passos** em cartões e uma coluna lateral fixa com o **resumo da produção**.

**Passo 1 — Canal e estilo**
- **Canal:** seletor em cartões, com capa, avatar e nome (dos dados de Meus canais).
- **Estilo do vídeo:** "Como o canal" (padrão), "Documentário (Vox/Netflix)" ou "Montagem com meu material" (Fase E).
- **Formato:** horizontal, vertical ou os dois.
- **Duração-alvo:** controle deslizante; fica desativado quando você traz o próprio áudio, porque a duração vira a do áudio.

**Passo 2 — Conteúdo**
Três abas:
- **"A IA escreve":** tema e vídeo de referência opcional.
- **"Meu roteiro":** colar ou enviar `.txt`/`.docx`, com contagem de parágrafos e a duração estimada.
- **"Meu roteiro + meu áudio":** além do roteiro, o envio do áudio, com uma prévia da forma de onda e a duração.

Embaixo das abas, a área **"Material para este vídeo"**: arrastar uma pasta ou um ZIP com o material em lote (Fase B), mostrando o contador "312 arquivos · 1,8 GB · enviando 45%".

**Passo 3 — Motor e acabamento**
- **Motor de edição:** Algoritmo, Claude ou GPT (Fase C), com a estimativa de chamadas e o aviso de limite do plano.
- **Mistura vídeo × imagem:** o cartão que já existe.
- **Voz:** quando não há áudio próprio.
- **Trilha:** clima (story 2.6).
- **Legendas:** estilo.
- **Parar depois de:** roteiro, montagem ou tudo.

**Coluna de resumo, fixa**
- Canal, estilo, duração e material.
- Motor e custo estimado: cota da Cloudflare e chamadas de IA (story 2.7).
- Avisos: falta chave, cota insuficiente.
- Botão principal **"Produzir"**, que leva para `#/producao/<ep>`.

**Remover:** claquete, título em caixa alta, rótulos monoespaçados e a faixa "ROTEIRO LOCAL" no formato antigo, que vira um aviso no padrão `sp-aviso`.

### A.2 `#/video/<ep>` vira "Estúdio do vídeo"
Cabeçalho igual ao do Acompanhamento: título, canal, data, ID, thumbnail principal e ações (Editar, Abrir pasta, Publicar). Abaixo, **abas** no padrão `pp-abas`:

| Aba | Conteúdo |
|---|---|
| **Assistir** | Player grande e o resumo: duração, % de imagens × vídeo, takes para revisar e avisos de publicação |
| **Edição** | A timeline da story 2.5, embutida, com o mesmo componente da rota própria |
| **Thumbnails** | As 3 opções em grade, escolher a principal e gerar outra |
| **Textos** | Escolha do título (com nota), descrição, tags e capítulos, com "copiar" |
| **Publicação** | A story 2.4: revisão e envio, privado ou agendado |
| **Etapas** | Os 7 passos do Acompanhamento em modo "concluído", com tempos, e o "Refazer a partir de…" |
| **Arquivos** | Os arquivos de saída, com tamanho e link |

**Remover:** a tira de 10 quadros monoespaçados e o rótulo "● PROGRAMA".

### A.3 `#/videos`, `#/bibliotecas`, `#/canais`, `#/config`
- **`#/videos`:** grade de cartões no padrão da Central de produção (capa, título, canal, status, duração), com filtros por canal e status. Ou redirecionar de vez para a Central, retirando a função antiga.
- **`#/bibliotecas`:** três abas no padrão novo:
  - **Acervo:** vídeos locais e a busca por CLIP;
  - **Trilhas:** o componente da story 2.6;
  - **Efeitos e texturas:** grão, papel, vinhetas e LUTs (Fase D).

  Os títulos "MATERIAL / BIBLIOTECAS" em caixa alta saem.
- **`#/canais`:** terminar a migração. O cartão de estilo aprendido sai do visual antigo; capa e avatar, mistura e dados já estão no novo. Entra o cartão "Motor de edição do canal" (Fase C) e o "Estilo do canal" (Fase E).
- **`#/config`:** grupos em cartões:
  - Provedores de IA;
  - Motor de edição;
  - Imagens (Cloudflare);
  - Voz;
  - Bancos de vídeo;
  - YouTube;
  - Garimpo;
  - Sistema.

  Cada provedor mostra o selo "pronto" ou "corrigir" e um botão "Testar".

### A.4 Como fazer (técnico)
1. **Componentes compartilhados:** criar `painel/studio-ui.js` com cartão, cabeçalho de página, abas, assistente de passos, zona de envio (dropzone), selo de status e campo com ajuda. O CSS vai em `studio.css`, com os tokens do Studio OS.
2. **Migração tela a tela:** cada tela sai de `app.js` para um arquivo próprio (`studio-novo.js`, `studio-video.js` etc.), registrada em `TELAS` como as outras. As rotas e os IDs de API **não mudam**.
3. **Desligar o CSS antigo:** quando nenhuma tela usar mais as classes de `estilo.css` (`entrada`, `caixa`, `claquete`, `tira`, `monitor`, `botao-rec`), remover o `<link>` de `estilo.css`. O `app-classico.js` fica só como referência e depois é apagado (com confirmação).
4. **Comportamento preservado:** produzir, retomar, escolher título e thumbnail, copiar textos, abrir pasta e cancelar continuam funcionando igual. São testados no navegador antes e depois.

### A.5 Critérios de aceite
- [ ] Nenhuma tela usa classes de `estilo.css`, e o arquivo não é mais carregado.
- [ ] O "Nova produção" cria um vídeo em cada um dos 3 modos de conteúdo (A IA escreve, Meu roteiro, Meu roteiro + meu áudio) e cai no Acompanhamento.
- [ ] O "Estúdio do vídeo" mostra as 7 abas, e todas as ações antigas funcionam.
- [ ] Em 1366×768 e 1920×1080 não há rolagem horizontal; no celular (375 px) as colunas empilham.
- [ ] Uso só pelo teclado e leitor de tela funcionam: rótulos, foco visível e `aria-live` no progresso.
- [ ] Suíte do motor verde e `node --check` em todos os JS.

**Esforço:** ~2 dias · **Story sugerida:** 3.1 Redesenho das telas de montagem · **Depende de:** 2.5 e 2.6 (componentes embutidos).

---

## Fase B — Material de referência em lote

### Objetivo
Permitir subir **centenas de arquivos de uma vez** (por exemplo, 300 imagens geradas por você para um vídeo) e fazer o motor descobrir, **com base no roteiro**, onde cada um entra, com as habilidades de motion certas.

### B.1 O que pode ser enviado
| Tipo | Formatos | Uso pelo motor |
|---|---|---|
| Imagens | JPG, PNG, WebP, HEIC, até 25 MB cada | Takes com movimento, fundos de gráficos, parallax |
| Vídeos | MP4, MOV, MKV, WebM, até 2 GB cada | Takes, como o banco de vídeos |
| Documentos | PDF e imagens de recortes de jornal | Habilidade "citação ou documento grifado" (Fase D) |
| Áudio | WAV, MP3, M4A | Narração própria (já existe) e efeitos sonoros |
| **Referências de edição** | Vídeos ou links de exemplo, prints de estilo | **Não entram no vídeo.** Ensinam o estilo: ritmo, paleta, grafismos (Fase E, ligada ao "Aprender um estilo") |
| Manifesto (opcional) | `manifesto.csv` ou `.json` | Diz explicitamente onde cada arquivo entra |
| ZIP | `.zip` com qualquer um dos tipos acima | Descompactado no servidor |

**Limites do lote:** até 1.000 arquivos ou 10 GB por envio. Acima disso, pedir para dividir.

### B.2 Como o envio funciona
1. **Interface:** uma zona de arrastar e soltar que aceita **pasta inteira** (`webkitdirectory`), vários arquivos ou um ZIP. Ela fica em três lugares:
   - no passo 2 do Nova produção;
   - na aba Imagens e vídeos do episódio;
   - na biblioteca do canal, para material reutilizável.
2. **Envio em pedaços (chunked):** arquivos grandes vão em partes de 8 MB, com **retomada** se a conexão cair, e até 4 arquivos em paralelo.
   - **Rotas:** `POST /api/lote` (cria o lote), `PUT /api/lote/<id>/arquivo` (parte do arquivo) e `POST /api/lote/<id>/concluir`.
   - **Barra:** "enviados 212 de 312 · 1,1 de 1,8 GB".
3. **Processamento em fila**, como tarefa do painel e visível no Acompanhamento como a etapa "Preparando material", com contador "x de y":
   - **Deduplicação por hash:** o mesmo arquivo enviado duas vezes não duplica.
   - **Normalização:** imagem convertida para JPG em resolução de trabalho, original guardado; vídeo convertido para H.264 1080p.
   - **Miniatura** de cada arquivo.
   - **Vetor do CLIP:** para buscar por semelhança com o texto do roteiro.
   - **Descrição curta por IA, uma vez só, guardada em cache:** "porto à noite, navio cargueiro iluminado, plano aberto". Essa descrição é o que permite ao diretor (Fase C) raciocinar sobre 300 imagens sem olhar todas a cada vídeo. Provedor configurável: Claude ou GPT com visão (lotes de ~20 imagens por chamada), ou local e grátis com Ollama mais um modelo de visão (por exemplo `gemma3:4b`, que aceita imagem, ou `llava`).
   - **Classificação de tipo visual:** foto, ilustração, mapa, documento, gráfico, retrato ou logo. Ajuda a escolher a habilidade de motion.
   - **Saída:** `episodios/<ep>/trabalho/catalogo.json`, com uma linha por arquivo: id, caminho, tipo, dimensões, duração, hash, descrição, tags, tipo visual e o parágrafo sugerido.
4. **Onde fica:** `episodios/<ep>/material/` para o material do vídeo, ou `bibliotecas/<canal>/material/` para o reutilizável. Fora do git.

### B.3 Como o motor decide onde cada arquivo entra (em ordem de prioridade)
1. **Nome do arquivo:** `p03_*.jpg` vai para o parágrafo 3; `p03_02_*.jpg` vai para o parágrafo 3, na 2ª posição; `001.jpg`, `002.jpg`… seguem em sequência, distribuídos na ordem dos parágrafos, proporcional ao tempo de fala de cada um.
2. **Manifesto**, se enviado. Colunas: `arquivo, paragrafo, ordem, momento (texto ou tempo), uso (take|fundo|documento|mapa|retrato), observacao`.
3. **Diretor de edição IA (Fase C):** lê o roteiro com os tempos e o catálogo com as descrições e monta o encaixe com justificativa. É o caminho principal para "subo 300 imagens e ele descobre".
4. **CLIP:** semelhança imagem × texto do parágrafo. É o plano B quando não há IA.

Se uma imagem não tiver uso, ela fica no catálogo como "não usada", visível na timeline para arrastar. Se faltar material num trecho, o motor completa com banco ou Cloudflare, conforme a mistura do canal. Se a mistura for "só as minhas", ele **avisa** em vez de completar.

### B.4 Tela do catálogo
Na aba Imagens e vídeos:
- **Grade virtualizada** de miniaturas (rápida com 1.000 itens).
- **Filtros:** tipo, usado ou não usado, parágrafo.
- **Busca por texto:** usa CLIP mais as descrições.
- **Seleção múltipla** para "mandar para o parágrafo N" ou "não usar".
- **Clique** abre o detalhe: descrição, onde está sendo usado e a troca.

### B.5 Critérios de aceite
- [ ] Enviar uma pasta com 300 imagens (cerca de 1 GB) termina sem travar o navegador. Derrubar a conexão no meio e reconectar continua de onde parou.
- [ ] O processamento mostra "x de y" no Acompanhamento. Reenviar as mesmas 300 imagens não duplica nada e não gasta IA de novo (cache por hash).
- [ ] Com nomes `p01_…`–`p12_…`, 100% das imagens caem no parágrafo do nome.
- [ ] Sem nomes nem manifesto, com o diretor IA ligado, pelo menos 85% dos encaixes ficam no parágrafo certo, conferido à mão numa amostra de 50.
- [ ] Um vídeo montado só com o material enviado (mistura "só as minhas") não usa nenhum banco nem IA de imagem.
- [ ] Testes: dedupe, retomada do envio, ordem por nome, leitura do manifesto e catálogo.

**Esforço:** ~2–3 dias · **Story sugerida:** 3.2 Material em lote e catálogo · **Depende de:** nada; a descrição por IA usa a Fase C.1, provedores.

---

## Fase C — Diretor de edição com IA (Claude ou GPT na sua conta)

### C.1 Provedores e conta
Um módulo novo, `motor/diretor/`, com uma interface única e vários provedores:

| Provedor | Como conecta | Situação hoje | Observação |
|---|---|---|---|
| **Algoritmo** | Regras do perfil mais CLIP | **Existe** | Grátis, sempre disponível, é o fallback |
| **Claude, seu plano** | Claude Code CLI instalado, sem chave; o login é o do próprio Claude Code | **Já usado no roteiro** (`roteirista._claude_code`) | Conta nos limites do plano. Uso pessoal. Cuidado: não rodar dentro de outra sessão do Claude Code |
| **Claude API** | `ANTHROPIC_API_KEY` no `.env` | **Já usado no roteiro** | Paga por uso; o mais estável |
| **ChatGPT, seu plano** | Codex CLI com login da conta ChatGPT | **Não instalado neste computador** | Precisa instalar e **validar** o modo não interativo e as regras de uso antes de liberar |
| **OpenAI API** | `OPENAI_API_KEY` no `.env` | Não existe | Paga por uso |
| **Ollama com visão** | Local | `gemma3:4b` instalado | Grátis e mais fraco; bom para descrever o catálogo |

**Na Configuração**, cartão "Motor de edição":
- **Provedor padrão:** cada um com um selo de status e o botão "Testar", que manda um pedido mínimo e mostra o tempo de resposta.
- **Teto por vídeo:** número máximo de chamadas e de imagens enviadas à IA.
- **Modo econômico:** só texto, usando as descrições do catálogo.
- **Revisão pós-render:** ligada ou desligada.

Também dá para **escolher por canal**, em Meus canais, e **por vídeo**, no passo 3 do Nova produção.

**Segurança:** o sistema nunca pede nem guarda senha de Claude ou ChatGPT. O login é feito pelas próprias ferramentas oficiais (Claude Code ou Codex CLI), e as chaves de API ficam só no `.env`.

### C.2 O que o diretor recebe
1. **Roteiro:** parágrafos, cada um com o texto e a busca.
2. **Transcrição com tempo por palavra:** da narração gerada ou do seu áudio, via faster-whisper. Ela define onde os cortes podem cair.
3. **Catálogo de material** (Fase B), mais os candidatos do banco e do acervo, cada um com a descrição. Miniaturas só dos finalistas.
4. **Estilo do canal:** ritmo (take médio, mínimo e máximo), paleta, movimentos, legenda, guia de estilo e o "estilo do vídeo" (Fase E).
5. **Catálogo de habilidades de motion** (Fase D): nome, quando usar, parâmetros (schema) e limites, por exemplo "no máximo 1 mapa por minuto".
6. **Regras fixas:**
   - não mudar a narração;
   - cobrir 100% do tempo;
   - não repetir o mesmo take a menos de 30 s;
   - respeitar a mistura vídeo × imagem;
   - não inventar arquivo.

### C.3 Como ele trabalha (em passes, para caber no contexto e economizar)
1. **Passe 1, estrutura** (só texto, uma chamada por bloco de ~5 parágrafos): para cada frase ou trecho, decide o **tipo de visual** (take ilustrativo, texto na tela, mapa, documento, linha do tempo, gráfico, retrato com legenda, comparação), o ritmo (corte rápido ou plano longo), as palavras-chave para destacar e o clima da trilha.
2. **Passe 2, material** (com visão, em lotes): para cada trecho, recebe os 3 a 6 candidatos pré-filtrados pelo CLIP e pelas descrições, **vê as miniaturas** e escolhe o take e o pedaço do clipe. Também pode pedir uma **imagem nova à Cloudflare** com prompt, quando nada servir e a mistura permitir.
3. **Passe 3, gráficos e acabamento:** preenche os parâmetros das habilidades (texto da legenda de nome, pontos do mapa, números do gráfico, trecho grifado do documento) e as transições.
4. **Validação:** o código confere tudo (C.5). O que falhar volta **uma vez** à IA com o erro; se falhar de novo, aquele trecho usa o algoritmo.
5. **Passe 4, revisor (opcional, depois do render):** a IA recebe ~1 quadro a cada 3 s mais a fala correspondente e aponta problemas: imagem que não combina, texto cortado, repetição, trecho sem ritmo. Os problemas viram itens "revisar" na timeline, com sugestão.

**Cache:** cada passe é guardado por hash da entrada (`trabalho/diretor/`). Refazer depois de mudar um parágrafo só chama a IA para aquele bloco.

**Estimativa antes de rodar:** "~14 chamadas de texto + ~40 com imagens · cabe no seu limite atual?". Para o plano Claude, avisar que o limite é de 5 horas e mostrar a hora de reinício se a chamada for recusada.

### C.4 O que o diretor devolve: o Plano de Edição
JSON com schema validado (anexo 1). Resumo:
```json
{
  "versao": 1, "provedor": "claude-code", "estilo": "documentario-vox",
  "clima_trilha": "misteriosa",
  "segmentos": [
    {"inicio": 12.40, "fim": 15.10, "tipo": "take", "fonte": "mat_0042", "entrada": 3.2,
     "movimento": "zoom_in", "texto_na_tela": null, "transicao": "corte",
     "motivo": "a frase cita o porto de Roterdã; a imagem mostra o porto à noite"},
    {"inicio": 15.10, "fim": 19.00, "tipo": "motion", "habilidade": "mapa_rota",
     "props": {"de": "Xangai", "para": "Roterdã", "estilo": "papel"}, "fundo": "mat_0107",
     "motivo": "explica a rota; mapa dá contexto geográfico"}
  ],
  "destaques": [{"palavra": "800 mil", "tempo": 16.2, "habilidade": "numero_grande"}],
  "pedidos_imagem_ia": [{"para": 22.0, "prompt": "...", "motivo": "nenhum material mostra o casco por dentro"}]
}
```
O motor converte o plano para o `timeline.json` de hoje, estendido com `habilidade`, `props`, `texto_na_tela`, `transicao` e `motivo`. Assim, **o editor de timeline (2.5) mostra o "porquê" de cada escolha**, e o usuário pode trocar.

### C.5 Validador (código, não IA)
- **Tempos:** sem buraco, sem sobreposição, cobrindo da narração até o respiro final; cortes caem a no máximo 0,15 s de um limite de palavra.
- **Material:** toda `fonte` existe no catálogo ou em `fontes.json`; `entrada + duração ≤ duração do clipe`.
- **Habilidades:** existem e os `props` respeitam o schema; textos cabem (limite de caracteres por habilidade).
- **Regras de estilo:** take entre o mínimo e o máximo do perfil (com tolerância); repetição do mesmo take; mistura dentro de ±10%.
- **Pedidos de imagem IA:** cabem na cota do dia, senão são trocados por material existente.

### C.6 Critérios de aceite
- [ ] Com o provedor "Algoritmo", o resultado é idêntico ao de hoje (nenhuma regressão).
- [ ] Com Claude (seu plano ou API), um vídeo de 5 a 8 minutos sai com plano válido na primeira ou segunda tentativa. Todo segmento tem `motivo`, e a timeline mostra esses motivos.
- [ ] **Comparação cega:** em 3 vídeos, o usuário prefere a edição do diretor IA à do algoritmo em pelo menos 2.
- [ ] Desligar a internet no meio do Passe 2 conclui o vídeo com o algoritmo nos trechos que faltaram, com aviso.
- [ ] Mudar um parágrafo do roteiro e refazer chama a IA só para o bloco afetado (o log mostra o cache usado).
- [ ] O teto por vídeo é respeitado: ao atingir o limite, o resto vai pelo algoritmo, com aviso.
- [ ] Testes: validador (com planos inválidos de propósito), conversão plano → timeline, cache por hash e provedores simulados (mock), sem chamar a IA de verdade nos testes.

**Esforço:** núcleo e Claude, ~4–5 dias. GPT via Codex: +1 dia, depois da validação. Revisor: +1 dia.
**Stories sugeridas:** 3.3 Diretor de edição (núcleo, validador, plano), 3.4 Provedores de conta (Claude Code, Codex, APIs, Ollama visão), 3.7 Revisor IA pós-render.

---

## Fase D — Habilidades de motion (o repertório do diretor)

### Objetivo
Dar ao diretor um **cardápio de recursos gráficos** que ele sabe usar e o motor sabe renderizar. É o que faz o estilo documentário/Vox.

### D.1 Catálogo inicial
| Habilidade | O que faz | Parâmetros principais | Existe? |
|---|---|---|---|
| `movimento` | Zoom ou deriva em take ou imagem (Ken Burns) | tipo, intensidade | **Sim** (`efeitos`) |
| `cartao_titulo` / `cartao_data` | Cartão de título ou de data | texto, apoio | **Sim** (Remotion) |
| `comparacao` | Duas imagens lado a lado com rótulos | esquerda, direita, rótulos | **Sim** (Remotion) |
| `texto_cinetico` | Palavra ou frase-chave animada sobre o take, no tempo da fala | texto, posição, ênfase | Não |
| `numero_grande` | Número que conta até o valor ("800 mil") | valor, unidade, legenda | Não |
| `legenda_nome` | Legenda de nome e cargo na parte de baixo (lower third) | nome, descrição | Não |
| `citacao_documento` | Recorte de jornal ou documento com trecho grifado e zoom | imagem do documento, trecho, cor | Não |
| `mapa` | Mapa com zoom em local, rota ou destaque de país | lugares, rota, estilo (papel ou escuro) | Não |
| `linha_do_tempo` | Linha do tempo com marcos | marcos [ano, texto] | Não |
| `grafico` | Barras, linha ou pizza animados | dados, título, fonte | Não |
| `parallax_foto` | Foto com profundidade 2.5D (recorte do primeiro plano) | imagem, intensidade | Não |
| `marcacao` | Seta, círculo ou destaque desenhado sobre a imagem | imagem, alvo (caixa), tipo | Não |
| `tela_dividida` | 2 a 4 imagens ao mesmo tempo | imagens | Não |
| `transicoes` | Corte, fusão, whip, flash | tipo, duração | Parcial (flash) |
| `textura` | Grão, papel, vinheta, poeira de filme | tipo, intensidade | Não |
| `cor` | Correção de cor do canal (LUT 3D) | arquivo .cube | Não |

### D.2 Como construir
- **Onde:** no `motion/` (Remotion), que já está integrado ao render. Cada habilidade é um componente com:
  - **schema dos `props`**, para o validador da Fase C;
  - **ficha para o diretor:** quando usar, quando evitar, limites e duração mínima e máxima;
  - **render de teste** numa página "Habilidades" em Bibliotecas, onde se vê a prévia com dados de exemplo.
- **Fonte dos desenhos:** o HyperFrames (instalado aqui, com ~450 blocos editáveis de mapas, gráficos, tipografia animada e texturas) entra como **ponto de partida** para desenhar os componentes, e eles são portados para o Remotion. Não se mistura dois motores de render no mesmo vídeo. A avaliação "Remotion vs. HyperFrames como motor de motion" fica registrada na story; a recomendação é manter o Remotion, que já renderiza no pipeline.
- **Mapas:** dados de fronteiras livres (Natural Earth, domínio público) e desenho local. Nada de mapa de serviço pago ou com termos restritivos.
- **Parallax:** recorte do primeiro plano com um modelo local de segmentação ou profundidade (avaliar licenças; Apache ou MIT).
- **Texturas e LUTs:** só material de licença livre, registrado em `_licenca.json`, como as trilhas.
- **Visual configurável por canal:** fonte, cores, estilo de mapa (papel ou escuro) e intensidade de textura vêm do perfil. Assim, o mesmo repertório fica com a cara de cada canal.

### D.3 Critérios de aceite
- [ ] Cada habilidade nova tem prévia na página Habilidades, schema validado e um teste de render curto (2 s) no CI local.
- [ ] O diretor (Fase C) usa pelo menos 6 habilidades diferentes num vídeo documental de 8 minutos, sem erro de render.
- [ ] Textos longos demais são recusados pelo validador, em vez de saírem cortados na tela.

**Esforço:** ~1 a 1,5 dia por grupo (texto e número; legenda e citação; mapa; linha do tempo e gráfico; parallax e marcação; texturas e LUT). Total ~6–8 dias, em entregas parciais.
**Story sugerida:** 3.5 Habilidades de motion (uma subtarefa por grupo).

---

## Fase E — Estilos de canal

### E.1 "Documentário (estilo Vox/Netflix)"
- **Motor:** diretor IA (Claude) ligado, com todas as habilidades da Fase D liberadas.
- **Ritmo:** aprendido de 3 a 5 vídeos de referência que você escolher ("Aprender um estilo", já existe), mais as referências de edição enviadas pela Fase B.
- **Visual:** paleta do canal, LUT de cor, grão leve, textura de papel nos gráficos e tipografia própria.
- **Mistura:** vídeo de banco, suas imagens, documentos e imagens IA, com o diretor decidindo.
- **Trilha:** clima documental, misterioso ou tenso (story 2.6), com ducking.
- **Legendas:** discretas, ou desligadas quando houver texto cinético.
- **Cuidado:** o estilo é *inspirado* no formato. Não usar marca, vinhetas, músicas nem gráficos de Vox, Netflix ou de terceiros.

### E.2 "Montagem com meu material"
- **Entradas:** seu roteiro, seu áudio e o seu lote de imagens ou vídeos. Nenhum banco e nenhuma IA de imagem, salvo se você permitir.
- **Encaixe:**
  - por nome ou manifesto quando houver (B.3);
  - senão, diretor IA em **modo econômico** (só descrições);
  - ou algoritmo, que é a opção grátis.
- **Sincronia:** o faster-whisper alinha o seu áudio ao roteiro, e as imagens entram no tempo exato da fala.
- **Acabamento:** movimento suave em todas as imagens, transição curta, legenda no estilo do canal, trilha opcional, grão opcional e a correção de cor do canal.
- **Objetivo:** subir o material e receber o vídeo final sem precisar editar.

### E.3 Como fica no sistema
- Em `perfis/<canal>.json`, um bloco `estilo_video` com: `motor`, `habilidades` permitidas e limites por minuto, `textura`, `lut`, `tipografia`, `legenda`, `mistura`, `trilha`.
- **"Predefinições de estilo"** em Meus canais: aplicar "Documentário" ou "Montagem com meu material" a um canal preenche esse bloco, e cada campo continua editável.
- No Nova produção, o passo 1 deixa trocar o estilo **só para aquele vídeo** (via `sobrescrever_perfil`, como a mistura já faz).

### E.4 Critérios de aceite
- [ ] Criar um canal novo e aplicar cada predefinição gera um vídeo de teste sem ajuste manual.
- [ ] No estilo "Montagem com meu material", com 60 imagens nomeadas `p01_…` e áudio próprio, o vídeo sai com todas as imagens no parágrafo certo e sem nenhum material externo.

**Esforço:** ~1–2 dias, depois das fases B, C e D · **Story sugerida:** 3.6 Predefinições de estilo.

---

## Fase F — Imagens por IA (Cloudflare, mantida)
- **Continua como está:** FLUX.1 schnell na Cloudflare Workers AI, cota grátis diária (~170 imagens; zera às 21h de Brasília), cache por prompt, trava de gravação do uso (corrigida em 28/11) e o selo de conteúdo sintético na publicação.
- **Novo:** o diretor (Fase C) pode **pedir** imagens com prompt próprio e motivo. Os pedidos passam pela cota antes de rodar (C.5) e aparecem na timeline com o selo "IA".
- **Estilo da imagem por canal** (`estudio.midia.ia.estilo`): a predefinição Documentário sugere "fotografia documental, luz natural"; a Montagem não gera nada por padrão.
- **Fora do escopo por enquanto:** outros geradores de imagem e de vídeo. Ficam para a Fase G.

---

## Fase G — Abertura para novas integrações

### G.1 Adaptadores
Cada categoria tem uma interface pequena e um registro de provedores, como o `banco.provedores()` já faz para mídia:

| Categoria | Interface | Provedores hoje | Futuro possível |
|---|---|---|---|
| Texto (roteiro, textos) | `chamar_llm(sistema, pedido, esquema)` | Claude, Claude Code, Ollama | OpenAI, Codex, Gemini |
| Diretor de edição | `dirigir(pacote) → plano` | — (Fase C) | Os mesmos de texto, com visão |
| Imagem | `gerar_imagem(prompt, tamanho)` | Cloudflare | Outras APIs de imagem |
| Vídeo gerado | `gerar_clipe(prompt, duracao)` | — | APIs de vídeo por IA |
| Voz | `narrar(texto) → wav` | Piper, ElevenLabs, Windows | Outras vozes |
| Banco de mídia | `buscar(consulta, n)` | Pexels, Pixabay, acervo | Outros bancos |
| Publicação | `publicar(pacote)` | YouTube (2.4) | TikTok, Reels |

**Adicionar uma API nova** = um arquivo de adaptador, uma linha no registro, as chaves no `.env`, o cartão "Testar" na Configuração e os testes com mock.

### G.2 Repositórios do GitHub
- **Como entram:**
  - como dependência (pip/npm) chamada pelo motor;
  - como componentes copiados e adaptados (templates de motion);
  - ou como referência reimplementada.

  Não existe "treinar a IA" com um repositório: ele vira código do sistema.
- **Antes de entrar:**
  - **licença:** MIT, Apache ou BSD liberam; GPL pede análise; não comercial ou sem licença ficam **fora**;
  - **manutenção** e compatibilidade com Windows;
  - **o que acrescenta** e qual é o tamanho.
- **Registro:** em `docs/terceiros.md`, com nome, versão, licença, para que serve e onde é usado.

---

## Roteiro de execução (ordem e dependências)

| Ordem | Story | Fase | Esforço | Depende de |
|---|---|---|---|---|
| — | 2.2–2.7 | Briefing de melhorias | **Em execução (outra sessão)** | — |
| 1 | **3.1** Redesenho das telas de montagem | A | ~2 dias | 2.5, 2.6 (componentes embutidos) |
| 2 | **3.2** Material em lote e catálogo | B | ~2–3 dias | — (descrições por IA usam 3.4) |
| 3 | **3.4** Provedores de conta (Claude Code, Codex, APIs, Ollama visão) | C.1 | ~1–2 dias | — |
| 4 | **3.3** Diretor de edição (núcleo, passes, validador, plano → timeline) | C | ~4–5 dias | 3.2, 3.4, 2.5 |
| 5 | **3.5** Habilidades de motion (em grupos) | D | ~6–8 dias (parcial) | o núcleo da 3.3 para usar; dá para começar em paralelo |
| 6 | **3.6** Predefinições de estilo (Documentário, Montagem) | E | ~1–2 dias | 3.2, 3.3, parte da 3.5 |
| 7 | **3.7** Revisor IA pós-render | C.3 passe 4 | ~1 dia | 3.3 |

**Primeira entrega útil (marco 1):** 3.1 + 3.2 + "Montagem com meu material" usando o algoritmo. Você já consegue subir 300 imagens, roteiro e áudio e receber o vídeo, com as telas no design novo.
**Marco 2:** 3.4 + 3.3 com Claude. O diretor IA edita os vídeos.
**Marco 3:** 3.5 + 3.6. O estilo documentário completo.

---

## Decisões que dependem do usuário
1. **ChatGPT pelo plano:** instalar o Codex CLI e testar se ele roda de forma não interativa e dentro das regras da OpenAI para uso pessoal. Até lá, GPT só via API.
2. **Limites do plano Claude:** o diretor consome bastante, principalmente no Passe 2 com imagens. Decidir se os vídeos longos vão pela API (previsível, pago) ou pelo plano (com risco de bater o limite de 5 horas).
3. **Teto de gasto por vídeo:** chamadas e imagens de IA, para o caso de API paga.
4. **Referências de estilo do canal documentário:** quais 3 a 5 vídeos usar para aprender o ritmo.
5. **Destino final do `app-classico.js` e do `estilo.css`:** apagar depois da Fase A (precisa de confirmação).

## Regras gerais (valem para todas as stories)
- **Uma story por item,** com checklist e File List, e uma linha no Change Log ao entregar.
- **Qualidade:**
  - `python -m unittest discover -s tests` verde;
  - `node --check` em todo JS alterado;
  - testes novos para a funcionalidade e para os erros;
  - teste visual no navegador numa porta de teste (8767 ou 8769), sem derrubar o painel do usuário.
- **Chaves:** só no `.env`, nunca no chat, no git ou no navegador. Login de Claude ou ChatGPT só pelas ferramentas oficiais.
- **Várias sessões de IA:** avisar quais arquivos serão editados e esperar a liberação. Commits atômicos com ID da story; push só com o @devops e o OK do usuário.
- **Ações externas ou irreversíveis** (publicar, gastar cota paga, apagar, encerrar processo) só com confirmação.

## Resultado final esperado
1. **Uma interface só:** toda a montagem do vídeo no design do Studio OS. Nova produção guiada em 3 passos, Estúdio do vídeo com abas, nada do visual antigo.
2. **Material em escala:** subir 300+ imagens de uma vez, com o sistema catalogando, descrevendo e sabendo onde cada uma entra.
3. **Edição com critério:** um diretor de IA (Claude ou GPT, na sua conta ou por API) decide takes, cortes, textos na tela, mapas e gráficos, explica cada escolha e entrega tudo editável na timeline, com o algoritmo como rede de segurança.
4. **Dois estilos prontos:** documentário no estilo Vox/Netflix e montagem rápida com o seu material, aplicáveis a qualquer canal.
5. **Imagens IA pela Cloudflare** completando o que faltar, dentro da cota grátis.
6. **Base aberta:** novas APIs e repositórios entram como adaptadores, sem reescrever o sistema.

---

## Anexo 1 — Schema do Plano de Edição (resumo)
```json
{
  "versao": 1,
  "provedor": "algoritmo | claude-code | claude | codex | openai | ollama",
  "estilo": "string",
  "clima_trilha": "string|null",
  "segmentos": [{
    "inicio": "number (s)", "fim": "number (s)",
    "tipo": "take | imagem | motion",
    "fonte": "id do catálogo ou de fontes.json (take/imagem; fundo do motion)",
    "entrada": "number (s, para vídeo)",
    "movimento": "nenhum | zoom_in | zoom_out | punch | deriva_esq | deriva_dir",
    "habilidade": "id da habilidade (tipo motion)",
    "props": "objeto validado pelo schema da habilidade",
    "texto_na_tela": "{texto, posicao, enfase} | null",
    "transicao": "corte | fusao | whip | flash",
    "motivo": "string curta (obrigatória)"
  }],
  "destaques": [{"palavra": "string", "tempo": "number", "habilidade": "string"}],
  "pedidos_imagem_ia": [{"para": "number (s)", "prompt": "string", "motivo": "string"}]
}
```

## Anexo 2 — Linha do `catalogo.json`
```json
{"id": "mat_0042", "arquivo": "material/p03_porto_noite.jpg", "tipo": "imagem",
 "largura": 3840, "altura": 2160, "duracao": null, "hash": "sha1…",
 "descricao": "porto à noite, navio cargueiro iluminado, plano aberto",
 "tags": ["porto", "navio", "noite"], "tipo_visual": "foto",
 "paragrafo_sugerido": 3, "origem_encaixe": "nome", "usado_em": ["v014"], "licenca": "própria"}
```

## Anexo 3 — Manifesto opcional do lote (`manifesto.csv`)
```
arquivo,paragrafo,ordem,momento,uso,observacao
p01_capa.jpg,1,1,,take,abre o vídeo
mapa_rota.png,4,,"rota de Xangai a Roterdã",mapa,
jornal_1912.jpg,6,,12.5,documento,grifar "inafundável"
```
