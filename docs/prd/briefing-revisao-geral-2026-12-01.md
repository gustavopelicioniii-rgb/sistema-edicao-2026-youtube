# Briefing de revisão geral do Studio OS

**Data:** 01/12/2026 · **Projeto:** `C:\Users\empre\Documents\sistema edicao 2026 youtube`
**Referência analisada:** [Faceless Studio](https://studiofaceless.com.br)
**Base:** auditoria do painel rodando em `localhost:8765`, do código (`motor/`, `painel/`), das stories 1.1 a 4.8 e dos briefings anteriores (`briefing-melhorias-2026-11-28.md`, `plano-estruturacao-studio-os.md`, `briefing-evolucao-edicao-geracao-2026-11-29.md`).

> **Só planejamento.** Nada foi alterado, removido ou instalado. Cada item vira uma story antes de ser executado.

---

## 0. Resumo executivo

1. **O motor está maduro; a interface está fragmentada.** O sistema já faz mais que o Faceless Studio em edição: timeline editável, diretor de IA, revisão por cena, publicação no YouTube, material em lote e 3 provedores de roteiro. O gargalo é a navegação. O mesmo episódio é trabalhado em 6 telas diferentes (Roteiros, Narrações, Imagens e vídeos, Thumbnail, página do vídeo e Acompanhamento), cada uma com sua própria lista de episódios.
2. **Remover:** Calendário editorial, Radar de tendências e Explorar nichos, como você pediu. Também a subida automática do Garimpo ao abrir o painel, o passo "Pesquisa de tendências" das Automações e o código legado da primeira versão. Isso tira 3 itens do menu, um processo Node em segundo plano e cerca de 1.300 linhas que hoje só pesam.
3. **Reorganizar a produção em 3 lugares:**
   - **Nova produção:** uma ou várias de uma vez.
   - **Central:** fila, andamento e lote.
   - **Episódio:** um espaço só, com abas na ordem do trabalho (Roteiro → Narração → Cenas → Edição → Thumbnail → Publicação).

   As telas soltas de Roteiros, Narrações, Imagens e vídeos e Thumbnail viram abas do episódio.
4. **Google Flow: dá para aproveitar suas contas Ultra sem fazer prompt por prompt.**
   - **Caminho recomendado ("Ponte Flow"):** o sistema escreve todos os prompts das cenas no estilo do canal e monta **uma única instrução** para o **Agent oficial do Flow**, que gera em lote dentro do próprio Flow. Depois o sistema **importa sozinho** o que você baixar (pasta vigiada), encaixa cada arquivo na cena certa e mostra para conferir.
   - **Esforço seu:** colar 1 instrução e clicar em "baixar coleção" por lote, cerca de 2 minutos para 300 imagens.
   - **Automação total do site do Flow por robô ou extensão:** é tecnicamente possível (já existem extensões fazendo isso), mas fica numa **zona cinzenta dos termos do Google**, com relatos de bloqueio por "atividade incomum". Fica como opção sua, desligada por padrão, e nunca como rotação de contas para fugir de limite.
   - **Alternativa 100% automática e dentro das regras:** a API oficial (Gemini API e Vertex). O plano Ultra inclui créditos mensais de Google Cloud que podem pagar a geração de imagens pela API.
5. **Cota não é o problema.** Uma conta Ultra gera até **1.000 imagens por dia** (Nano Banana 2.1) e **2.000 vídeos de 8 s por mês** (Veo 3.1 Lite, plano de US$ 100). Um vídeo com 300 imagens usa cerca de 30% do limite diário de **uma** conta. Ter várias contas ajuda a separar canais, não a ganhar escala.
6. **Aplicativo de desktop:** ainda não vale um instalador completo. Vale agora um **"modo aplicativo"** de meio dia: janela própria, ícone no menu Iniciar, ícone na bandeja com a fila e avisos nativos. O instalador completo só vale depois que a interface estabilizar (fases 1 a 3) e se você for instalar em outro computador (seção 9).

---

## 1. Raio-X: o que o sistema já tem

**Legenda:**
- ✅ **pronto:** usado em episódios reais.
- 🟡 **funcional com ressalvas:** funciona, com aceite parcial ou um bug conhecido.
- 🟠 **parcial:** parte construída.
- ⚪ **só no papel:** existe em story ou plano.

| Área | Estado | O que existe | Evidência e ressalva |
|---|---|---|---|
| **Esteira de produção** | ✅ | 10 etapas: roteiro, narração, mídia, análise, timeline, render, thumbnail, publicação, verificação, Shorts. Cache por etapa, retomada e fila com histórico em SQLite | 22 episódios na pasta. **Suíte com 210 testes verde** hoje |
| **Roteiro** | ✅ | Claude API, Claude Code (plano), **Codex/ChatGPT (plano, validado na 4.5)** e Ollama local. "Seu roteiro" colado. Gancho com nota | O editor mostra diretivas técnicas cruas (`// fv midia`, `@fontes: pb_…`) |
| **Narração** | ✅ | Piper local (pt-BR), ElevenLabs (sem chave no `.env`), voz do Windows e **importação do seu áudio** (até 500 MB) | Sem regravar um parágrafo isolado pela tela |
| **Mídia** | ✅ | Pexels, Pixabay, acervo local, suas imagens, **lote com catálogo** (`p03_02_*.jpg`, manifesto), Cloudflare FLUX (cerca de 170 por dia), mistura vídeo × imagem | Prévias de vídeo aparecem pretas na lista. O aceite de 300 arquivos segue aberto (story 3.2) |
| **Seleção e edição** | 🟡 | Regras + CLIP. **Diretor de IA** com validador, cache, tetos e fallback. Timeline editável (troca, corte, encaixe na fala, rascunho, desfazer). Prévia de 20, 30 ou 60 s. Travar e aprovar cena | Stories 3.3 e 3.4 constam "em execução"; falta a comparação algoritmo × diretor com as mesmas entradas |
| **Motion e estilos** | 🟡 | 11 habilidades (cartão de título e data, comparação, colagem editorial, texto cinético, legenda de nome, número grande, citação de documento, linha do tempo, contraste e diagrama de empuxo). Estilos: Documentário/Vox, Explicador visual, Documentário de arquivo, Montagem com meu material, Pré-história ilustrada | O Faceless anuncia 18 animações. Faltam mapa, gráfico de barras, tela dividida e cartão de pessoa com foto (story 3.5 com 5 itens abertos) |
| **Render** | ✅ | FFmpeg + Remotion. Progresso real da exportação, com tempo restante (2.3). Legendas, trilha com ducking, −14 LUFS | Usa só a CPU (`libx264`). A placa **AMD Radeon integrada tem `h264_amf`**, que pode acelerar a exportação (seção 6) |
| **Trilhas** | ✅ | Biblioteca com clima, licença e uso comercial (2.6) | A biblioteca ainda está vazia de músicas reais |
| **Thumbnail** | 🟡 | 3 variações (uma com fundo de IA), títulos com nota, edição de texto | O episódio inspecionado aparece "Sem variações". Não usa rosto ou personagem do canal nem modelos de imagem melhores |
| **Publicação YouTube** | 🟠 | OAuth, upload retomável, agendamento, capa e trava anti-duplicação (2.4) | **Falta a credencial do Google no `.env`**: nunca rodou de ponta a ponta |
| **Acompanhamento** | ✅ | Etapas ao vivo, cronômetro, contador "x de y", prévia ao vivo, parar | — |
| **Avisos** | ✅ | Aviso de vídeo pronto e previsão de cota (2.7) | — |
| **Analytics** | ⚪ | Tela pronta | Depende do OAuth do YouTube; hoje mostra "Conectar canal" |
| **Custos e créditos** | 🟠 | Mostra a cota da Cloudflare | Não registra créditos do Flow, do ElevenLabs nem os limites do Claude ou do ChatGPT |
| **Automações** | 🟠 | Editor de fluxo (gatilho, etapas, aprovações) | Começa por "Pesquisa de tendências", que sai com a remoção do Radar |
| **Pesquisa (Calendário, Radar, Nichos)** | 🟡 | Integração com o Garimpo, que sobe `npm run serve` do Minerador ao abrir o painel | **Vai sair** (seção 3) |
| **Git** | 🟡 | Repositório próprio, 8 commits | **30 arquivos alterados sem commit (+2.162/−983 linhas)**. Fazer commit antes de qualquer remoção |

**Conclusão do raio-X:** a base técnica está à frente da referência em edição e controle. O que falta é **foco** (menos telas, um lugar por episódio), **escala** (várias produções e muitas imagens sem trabalho manual) e **acabamento** (thumbnail, mais animações, legendas com estilos, publicação ligada).

---

## 2. Comparação com o Faceless Studio

O que eles anunciam (site, termos e privacidade, lidos em 01/12/2026) contra o que temos:

| Recurso | Faceless Studio | Studio OS hoje | Ação proposta |
|---|---|---|---|
| Entrada | Cola o roteiro ou "a resposta inteira do Claude ou ChatGPT"; título, descrição e tags vêm junto | Roteiro por IA ou colado. Título, descrição e tags gerados à parte | **Importar a resposta inteira do chat**: reconhecer título, descrição, tags e capítulos e separar o texto falado (fase 2) |
| Escreve roteiro | Não anuncia | Sim, com 4 provedores | Manter (vantagem nossa) |
| Voz | 140+ idiomas, ElevenLabs v4 e a sua narração | Piper, ElevenLabs (sem chave), Windows e a sua | Ligar o ElevenLabs e ter uma voz por canal com prévia (fase 2) |
| Cenas | Bancos com licença (Pexels, Pixabay, Unsplash, Wikimedia, Internet Archive), conferidos antes de usar | Pexels, Pixabay, acervo, suas imagens, IA | **Adicionar Wikimedia Commons e Internet Archive**, essenciais para documentário e história, com licença por item (fase 4) |
| Trocar cena | "Com um clique" | Sim (editor de takes e timeline) | Já temos; simplificar o clique na aba Cenas |
| Animações | 18 tipos (números, mapas, linha do tempo, citações, cartão com foto real, barras, comparação, apresentador dividido) | 11 habilidades | Completar mapa, barras e linha, tela dividida, cartão de pessoa, seta e círculo (fase 4) |
| Legenda | 3 estilos, sincronizada | 1 modo ("bloco") configurável | **3 estilos com prévia:** bloco, palavra destacada (karaokê) e minimalista (fase 2) |
| Apresentador (avatar) | Sim (HeyGen, usa créditos) | Não | Opcional, depois; só se algum canal precisar |
| Thumbnail | "Sai por IA" | 3 variações locais | **Thumbnail com IA de imagem** (Nano Banana pelo Flow ou pela API) mais o texto do canal (fase 3) |
| Fila | "Trabalha à noite" e continua se fechar | Fila com retomada; um vídeo por vez | **Produção em lote** (vários roteiros de uma vez) e janela de horário (fase 2) |
| Edição manual | Não anuncia | Timeline completa, travas, prévia por trecho, diretor de IA | Vantagem nossa: manter |
| Publicação | Exporta MP4 + textos; upload manual | Upload, agendamento e capa prontos, sem credencial | **Ligar o OAuth** (fase 3) |
| "Testar meu PC" | Estima o tempo de um vídeo sem gastar créditos | Não | **Diagnóstico de máquina** com tempo estimado e acelerador AMF (fase 5) |
| Créditos | Tudo incluso em reais; custo mostrado antes | Cotas por provedor; previsão só da Cloudflare | **Painel "Cotas e créditos"** com Cloudflare, Flow por conta, ElevenLabs e limites dos planos (fase 3) |
| Entrega | Instalador Windows 10/11 64 bits (mín. 4 núcleos, 8 GB, 20 GB) | Servidor local + navegador | Seção 9 |
| Créditos das imagens | Arquivo de créditos por vídeo | Créditos em `midia.json` e na descrição | Exportar `CREDITOS.txt` junto com o MP4 (fase 2) |

**Leitura:** o Faceless é um produto **fechado e simples**: cola roteiro, sai vídeo, sem edição. O nosso é um **estúdio controlável**. Vale copiar a *simplicidade de entrada* (colar a resposta do chat, um clique para produzir, fila em lote, legenda com estilos, créditos visíveis) sem perder o controle fino que já temos.

---

## 3. O que remover

### 3.1 Remoções pedidas
| Item | Onde vive hoje | Dependências encontradas | Como remover |
|---|---|---|---|
| **Calendário editorial** | Menu `calendario`; `painel/studio-paginas.js` (função `calendario`); recurso `ideias` e calendário em `motor/studio_os.py` | A Central (`studio-home.js` l. 159 e 170) abre ideias no calendário; o Nova produção aceita `ideia` (`painel.py`, `_produzir`) | Tirar do menu e das rotas. A coluna "Ideias" da Central passa a abrir o Nova produção. O parâmetro `ideia` continua aceito, para não quebrar episódios antigos |
| **Radar de tendências** | Menu `tendencias`; `studio-paginas.js` (`tendencias` → `pesquisa`) | `motor/studio_integracoes.py` (28 referências ao Garimpo), `studio_servicos.py` | Tirar do menu e das rotas |
| **Explorar nichos** | Menu `nichos`; `studio-paginas.js` (`nichos` → `pesquisa`) | Mesmas do Radar | Tirar do menu e das rotas |

### 3.2 Remoções que eu recomendo junto
| Item | Por quê |
|---|---|
| **Subida automática do Garimpo** (`painel.garantir_garimpo()` em `servir()`) | Sobe um servidor Node do Minerador a cada abertura do painel. Sem o Radar, é só peso e lentidão na abertura |
| **Variáveis `GARIMPO_PANEL_URL`/`GARIMPO_PASTA`** e o bloco Garimpo da Configuração | Sem uso depois da remoção |
| **Passo "Pesquisa de tendências" das Automações** | Depende do Radar. O fluxo passa a começar em "Roteiro" |
| **Legado da 1ª versão:** `painel/app-classico.js`, `painel/classico.html`, `painel/estilo.css` (se nenhuma tela usar mais as classes antigas) | Cerca de 1.100 linhas que confundem as sessões de IA e a manutenção |
| **Imagens de demonstração** (`painel/demo-*.jpg`, modo `#/visao/demo`) | Só existem para o modo demo da Visão geral |
| **Telas soltas de Roteiros, Narrações, Imagens e vídeos e Thumbnail** | **Não apagar o conteúdo**: ele vira as abas do Espaço do episódio (seção 4.2). Só as entradas de menu somem |

### 3.3 O que **não** remover
- **Integração do Garimpo no código do motor** (`studio_integracoes._garimpo*`): pode ficar inerte, atrás de uma opção desligada, para o dia em que você quiser "importar uma pauta" da extensão. Custo zero se desligada. Se preferir limpeza total, sai junto, com os testes correspondentes.
- **Perfis de canal antigos** (`compilacao-acao`, `cortes-conversa`, `games-comparacao`, `documentario-en`): são canais seus; ficam.
- **Analytics:** fica, mas **escondido** até o OAuth do YouTube estar ligado.

### 3.4 Como executar com segurança
1. **Commit** do trabalho pendente: 30 arquivos alterados.
2. **Remover por etapas:** primeiro menu e rotas, com uma opção para religar; testar uma semana; depois apagar o código, os testes e as variáveis.
3. Rodar a suíte inteira e abrir cada tela restante no navegador.

**Aceite:** o menu não mostra os 3 itens; abrir o painel não inicia nenhum processo Node; Automações não oferece "Pesquisa de tendências"; nenhuma rota restante dá erro; a suíte fica verde.

**Esforço:** cerca de meio dia (story 5.1).

---

## 4. Produção: o que melhorar, tela por tela

### 4.1 Novo menu proposto
```
Visão geral
Meus canais
PRODUÇÃO
  + Nova produção        (uma ou várias)
  Central                (kanban + fila + andamento + lote)
  Episódios              (lista → Espaço do episódio com abas)
BIBLIOTECAS
  Acervo e material      (inclui "Pacotes do Flow")
  Trilhas
  Habilidades de motion
RESULTADOS
  Cotas e créditos
  Analytics              (aparece quando o YouTube estiver conectado)
SISTEMA
  Automações
  Configurações
```
Isso **reduz de 17 para 12 entradas** e acaba com as 5 listas de episódios repetidas.

### 4.2 Espaço do episódio (substitui 6 telas)
Rota `#/video/<ep>`, que já existe com abas. Passa a ser o **único lugar de trabalho do episódio**, com as abas na ordem do fluxo e um selo de status em cada uma:

| Aba | Hoje em | O que muda |
|---|---|---|
| **Visão** | página do vídeo + Acompanhamento | Player, andamento ao vivo (o mesmo componente do Acompanhamento), próximos passos e avisos |
| **Roteiro** | Roteiros | Editor **por parágrafo ou cena**, sem diretivas técnicas à vista (`@fontes`, `// fv midia` ficam num "modo avançado"). Campos: texto falado, função (gancho, explicação, evidência…), busca visual, observação. Versões e "aprovar roteiro". **Importar resposta do Claude ou ChatGPT** |
| **Narração** | Narrações | Voz por parágrafo com ▶ ouvir, **regravar só este parágrafo**, velocidade, trocar voz, importar áudio, aviso de silêncio longo |
| **Cenas** | Imagens e vídeos + storyboard | **Storyboard em grade**: uma ficha por cena com miniatura real (o quadro do clipe, não o vídeo preto), trecho da fala, origem e licença, alternativas e 1 clique para trocar. Botões: "Gerar no Flow", "Gerar na Cloudflare", "Enviar minhas". Filtro "precisa revisar" |
| **Edição** | Timeline (2.5) | Mantém. Liga com a aba Cenas pelo mesmo ID de trecho |
| **Thumbnail** | Thumbnail Studio | Fase 3: variações com IA, rosto ou personagem do canal, prévia nos tamanhos do YouTube |
| **Publicação** | aba atual | Títulos, descrição, tags, capítulos, `CREDITOS.txt`, upload e agendamento |
| **Arquivos** | aba atual | Mantém |

**Aceite:** do clique em "Produzir" até o upload, o usuário nunca sai do Espaço do episódio. Cada aba mostra quantas pendências tem; não existe outra lista de episódios além da página Episódios e da Central.

**Esforço:** cerca de 3 a 4 dias (story 5.2), reaproveitando os componentes que já existem.

### 4.3 Central de produção (absorve o Acompanhamento e a Fila)
- **Kanban** (já existe), **lista** e **"Agora"**, que é o Acompanhamento atual: o que está rodando, a fila e os recentes.
- **Ações em massa:** selecionar vários episódios para retomar, mover de etapa, exportar ou excluir.
- **Produção em lote:** colar ou enviar uma planilha com tema ou roteiro por linha, canal, estilo, duração e mistura, e criar N produções de uma vez.
- **Janela de horário:** "rodar entre 23h e 7h"; a fila espera fora da janela, como a "fila que trabalha à noite" do Faceless.
- **Prioridade na fila:** arrastar para cima ou para baixo.

**Aceite:** criar 10 produções a partir de um CSV de 10 linhas; elas rodam em sequência, uma falha não para as outras e o resumo final lista ok e erro de cada uma.

**Esforço:** cerca de 2 dias (story 5.3).

### 4.4 Nova produção
Já está em 3 passos. Melhorias:
- **Aba "Colar do chat":** cola a resposta inteira do Claude ou ChatGPT. O sistema separa título(s), descrição, tags, capítulos e o texto narrado, e mostra a separação para conferir.
- **Material no passo 2:** aceitar também um **pacote do Flow** (seção 5) e a pasta vigiada.
- **Custo e cota antes de produzir:** Cloudflare, Flow (por conta), ElevenLabs e chamadas de IA.
- **Botão "Várias produções"**, que leva ao lote da Central.

### 4.5 Narração
- **Configurar o ElevenLabs** (chave no `.env`; hoje vazia) com uma voz por canal e prévia de 10 s.
- **Regravar um parágrafo** sem refazer o resto (o cache por parágrafo já existe no motor; falta a tela).
- **Alinhamento do seu áudio** com o roteiro, com marcação visual de onde cada parágrafo começa.
- **Limpeza de silêncio:** encurtar pausas acima de X s (configurável), já detectadas pelo verificador.

### 4.6 Cenas e mídia
- **Miniaturas reais** em vez de `<video>` preto: usar os quadros que a análise já salva em `trabalho/analise/quadros/`.
- **Novas fontes de documentário:** Wikimedia Commons e Internet Archive, com licença e autor por item e filtro de uso comercial.
- **Bíblia visual do canal:** estilo, paleta, personagem e enquadramento, usados pela Cloudflare e pelos prompts do Flow, para as imagens do canal ficarem consistentes.
- **`CREDITOS.txt`** exportado ao lado do MP4.

### 4.7 Thumbnail
- **Gerar o fundo com IA de imagem melhor** (Nano Banana pelo Flow ou pela API), com o **personagem ou rosto de referência do canal**.
- **Modelos de layout por canal:** posição do texto, cores, contorno, área segura.
- **Prévia nos tamanhos reais** (celular, computador, TV) e checagem de legibilidade.
- **Teste A/B** com o recurso "Testar e comparar" do YouTube Studio, manual. O sistema guarda as 3 versões prontas.

### 4.8 Legendas
- **3 estilos com prévia:** bloco (atual), **palavra destacada** (karaokê, padrão Shorts) e minimalista (documentário).
- Estilo por canal e por vídeo.

### 4.9 Cotas e créditos (substitui "Custos e créditos")
Uma linha por serviço: Cloudflare (já existe), **cada conta do Flow** (créditos de vídeo do mês, imagens usadas hoje, renovação), ElevenLabs (caracteres), Claude e ChatGPT pelo plano (último aviso de limite e hora de reinício) e Google Cloud (créditos do Ultra, se ligados). Os números do Flow são **anotados pelo sistema** a cada pacote importado; não há leitura automática da conta.

---

## 5. Google Flow: pesquisa e proposta

### 5.1 O que a pesquisa mostrou
- **Não existe API oficial do Flow.** As fontes oficiais não citam nenhuma, e terceiros confirmam: "there is no official Google API for Flow". O Flow mudou para `flow.google.com`.
- **Existe geração em lote oficial dentro do Flow, pelo Agent.**
  - A ajuda oficial descreve "Batch generate: Ask the Agent to create multiple variations of an asset at once". O Agent aceita mídia de referência (personagem, estilo) e salva tudo automaticamente no projeto aberto.
  - Há a opção **"Confirm before generating: Never"**, para ele gerar sem pedir aprovação a cada item.
  - As consultas ao Agent não gastam créditos; a mídia gerada gasta.
  - [Ajuda do Agent](https://support.google.com/flow/answer/17093911?hl=en)
- **Baixar em quantidade:** não há "selecionar vários e baixar". Há **baixar coleção** (ícone de download na coleção) e **"Download project"**. [Projetos e assets](https://support.google.com/flow/answer/16935308?hl=en)
- **Limites por conta Ultra** ([Créditos do Flow](https://support.google.com/flow/answer/16526234)):
  - **Créditos de vídeo:** 10.000 por mês no Ultra de US$ 100 e 25.000 no de US$ 200. Não acumulam.
  - **Vídeo Veo 3.1 Lite** (4, 6 ou 8 s, 720p): **5 créditos** no Ultra, ou seja, cerca de **2.000 clipes por mês** (US$ 100) ou 5.000 (US$ 200). Na prioridade baixa ("Lower Priority") é 0 crédito para o Ultra 20x.
  - **Imagens não usam créditos mensais; têm limite diário:** Nano Banana Pro, 500 por dia no Ultra; Nano Banana 2.1 + 2 Lite, 1.000 por dia. O limite reinicia 24 h após a primeira geração.
  - **Upscale:** 2K até 200 por dia; 4K só no Ultra, 200 por dia.
  - **Aposentadoria:** **em 05/12/2026 saem do Flow o Veo 3.1 Fast, o Veo 3.1 Quality e o Omni Flash 1.1.** Daqui a 4 dias: o plano não deve depender desses modelos.
  - **Restrições:** não gera pessoas proeminentes; vídeos têm marca SynthID invisível, que não pode ser removida; prompts em inglês funcionam melhor. [Onde usar e restrições](https://support.google.com/flow/answer/16353544?hl=en)
- **Extensões de terceiros que automatizam o Flow** (lote de prompts, cliques e download automático): Google Flow Batch Prompts & Bulk Download, Veo Automation, Flow AutoKuak, Auto Flow, Go AutoFlow, Agentflow, e projetos abertos no GitHub ([exemplo](https://github.com/Shivanshu85/Google-Flow-Automation)). Há também "APIs" não oficiais que usam o seu login (ex.: useapi.net) e servidores MCP para o Agent do Flow.
  - Uma delas avisa que "Flow ignores scripted clicks" e por isso usa permissão de depurador do Chrome para dar cliques "reais". Isso tem cara de **contornar uma proteção**.
  - [Lista na Chrome Web Store](https://chromewebstore.google.com/detail/google-flow-batch-prompts/fcflodlgakjmiglpkoojjgigckpfehan) · [Veo Automation](https://veoautomation.com/)
- **Regras do Google:**
  - Os [Termos de Serviço](https://policies.google.com/terms) proíbem "bypassing our systems or protective measures", acesso automatizado que viole instruções para robôs, e "creating fake accounts".
  - A [política de IA generativa](https://policies.google.com/terms/generative-ai/use-policy) proíbe "circumvention of abuse protections".
  - Os [termos do Google One](https://one.google.com/terms-of-service) dizem que créditos de IA "may not sell or transfer".
  - A ajuda de imagens avisa: "we may implement further limits on suspicious activity or very rapid generations".
  - **Não há regra que cite o Flow, extensões ou várias contas pelo nome.** É **zona cinzenta**, não permissão.
  - Há relatos de assinantes Ultra bloqueados com "We noticed some unusual activity" e "Come back tomorrow" ([fórum](https://discuss.ai.google.dev/t/flow-we-detected-unusual-activity/171191)), com causa não confirmada.
- **API oficial como alternativa:**
  - O **Veo 3.1 (inclusive Lite)** e o **Nano Banana** estão na Gemini API e na Vertex AI, cobrados por uso.
  - Valores de terceiros, não oficiais: Veo 3.1 Lite em torno de US$ 0,05 por segundo com áudio; Nano Banana Pro em torno de US$ 0,13 por imagem 1K–2K; Nano Banana 2.1 mais barato. Conferir em [ai.google.dev/pricing](https://ai.google.dev/pricing).
  - **Assinantes AI Pro e Ultra recebem créditos mensais de Google Cloud** (US$ 10 a US$ 100 por mês conforme o plano), que precisam ser **ativados no Google Developer Program** e podem pagar a Gemini API ([blog do Google](https://blog.google/innovation-and-ai/technology/developers-tools/google-cloud-credits-gdp-ai-studio/)). Uma fonte diz que esses créditos não cobrem o Veo pela API: confirmar antes.

### 5.2 Quatro caminhos possíveis
| Caminho | Como funciona | Trabalho manual | Risco para a conta | Custo extra | Recomendação |
|---|---|---|---|---|---|
| **A. Ponte Flow com o Agent oficial + importação automática** | O sistema escreve os prompts e uma instrução única; você cola no Agent do Flow (geração em lote oficial), baixa a coleção, e o sistema importa sozinho da pasta | ~2 min por lote (colar e baixar) | **Baixo**: uso normal do produto | Zero (usa o Ultra) | ✅ **Fazer primeiro** |
| **B. Compatível com extensões de lote** | O sistema exporta TXT/CSV no formato que essas extensões aceitam (um prompt por linha, numerado) e importa a pasta de download delas | Abrir a extensão e iniciar | **Médio**: automação de terceiros, sua escolha | Algumas são pagas | 🟡 Oferecer o formato; você decide usar ou não |
| **C. Robô próprio dentro do Flow** | Extensão ou automação do Studio OS que digita, clica e baixa sozinha | Nenhum | **Médio a alto**: cliques "reais" para contornar o bloqueio de script, risco de bloqueio, quebra a cada mudança do Flow | Zero | 🔴 Não recomendo construir; no máximo um experimento seu, com uma conta só, ritmo humano e desligado por padrão |
| **D. API oficial (Gemini/Vertex)** | O sistema chama a API e recebe as imagens e vídeos direto, 100% automático | Nenhum | **Nenhum** | Por uso (créditos do Ultra podem cobrir parte das imagens) | ✅ **Fazer em seguida** para imagens; vídeo só se o custo por segundo fizer sentido |

**Várias contas Ultra:** usar contas que você paga não é "conta falsa". Mas **trocar de conta automaticamente quando uma bate o limite**, para multiplicar a cota, encosta em "contornar sistemas" e "transferir créditos". Proposta:
- cada conta ligada a um **grupo de canais**, cada uma no seu **perfil do Chrome**;
- o sistema só **anota** qual conta gerou cada pacote e os créditos gastos;
- **nada de rodízio automático.**

Lembrando: pelas cotas, uma conta já cobre cerca de 3 vídeos de 300 imagens por dia.

### 5.3 Desenho da "Ponte Flow" (caminho A, com B e D acoplados)

**1. Cenas → prompts (no sistema, automático)**
- Para cada cena do storyboard (aba Cenas), o sistema decide se a cena **precisa** de imagem ou vídeo gerado. Ele respeita a mistura do canal e prefere o banco quando há um bom candidato.
- Escreve o prompt **em inglês**, com:
  - **bíblia visual do canal:** estilo, paleta, época, iluminação, lente, "no text, no watermark";
  - **referências:** personagem e objetos fixos, citados com `@` no Flow;
  - **formato:** 16:9 ou 9:16;
  - **o que a frase da narração precisa mostrar.**
- Feito pelo provedor de roteiro já configurado (Claude, Codex ou Ollama), com cache, revisão em tabela e edição antes de enviar.
- Cada prompt ganha um **código** (`EP12-C034`) que acompanha o arquivo até a timeline.

**2. Pacotes por lote (no sistema)**
- Divide em lotes de 20 a 50 itens (tamanho configurável) e separa imagens de vídeos.
- Para cada lote gera:
  - **(i) uma instrução pronta para o Agent:** "Crie uma imagem para cada item abaixo, na ordem, 16:9, usando @Personagem e @Estilo como referência, e salve tudo numa coleção chamada EP12-L03. Item 1 (EP12-C034): …";
  - **(ii) um TXT/CSV** de um prompt por linha, compatível com as extensões do caminho B;
  - **(iii) as imagens de referência** do canal numa pasta, para arrastar.
- Na tela, cada lote mostra:
  - **botão "Copiar instrução"**;
  - **botão "Abrir o Flow"**, no perfil do Chrome da conta escolhida;
  - **estimativa de uso**: imagens do dia, créditos de vídeo, qual conta;
  - **status**: preparado, enviado, importado, encaixado.

**3. Geração (no Flow, por você, uma vez por lote)**
- Colar a instrução no Agent, com "Confirm before generating: Never" ligado uma vez nas configurações do Flow, e esperar.
- Baixar a coleção (ou "Download project").

**4. Importação automática (no sistema)**
- **Pasta vigiada:** por padrão `Downloads\StudioOS-Flow`, configurável por conta ou perfil do Chrome. Ao aparecer um ZIP ou arquivos novos, o sistema:
  - descompacta, deduplica por hash e registra o arquivo no catálogo do episódio (story 3.2, que já existe);
  - **encaixa cada arquivo no prompt**, nesta ordem: código no nome do arquivo (se a extensão numerou), depois a ordem da coleção, depois a **semelhança imagem × prompt pelo CLIP**, que já usamos;
  - mostra uma **grade de conferência** (prompt × imagem, com a confiança), onde você confirma ou troca;
  - com os vídeos do Veo (720p, 4 a 8 s): normaliza para 1080p (upscale local ou o upscale do Flow, que gasta cota) e marca como "IA". O **selo de conteúdo sintético** da publicação é ligado sozinho.
- Atualiza **Cotas e créditos** daquela conta.

**5. Montagem**
- As cenas recebem as mídias pelo código. A mistura e o diretor de edição usam esse material como "material próprio", com prioridade.

**6. Caminho D (API), plugado na mesma esteira**
- Um adaptador `gemini_api` no mesmo registro de provedores de imagem (ao lado da Cloudflare), com a chave do Google Cloud no `.env`.
- O botão vira **"Gerar automaticamente pela API"**, com custo mostrado antes e teto por vídeo.
- Útil para completar o que faltou à noite, sem você por perto.

**Aceite da Ponte Flow:**
- [ ] Um episódio de 8 min com 120 cenas gera 120 prompts revisáveis em menos de 3 min e 3 pacotes de 40.
- [ ] Depois de baixar as 3 coleções, as 120 imagens entram sozinhas e **ao menos 95% caem na cena certa** sem intervenção (conferido na grade).
- [ ] Reimportar o mesmo ZIP não duplica nada.
- [ ] A tela de cotas mostra o uso por conta.
- [ ] Nenhum login, senha ou cookie do Google é lido ou guardado pelo sistema.

**Esforço:** prompts e pacotes, cerca de 2 dias; pasta vigiada e encaixe, cerca de 2 dias; adaptador da API, cerca de 1 dia (stories 5.4, 5.5 e 5.6).

---

## 6. Eficiência técnica

| Melhoria | Por quê | Como | Esforço |
|---|---|---|---|
| **Exportação acelerada por hardware** | O render usa só `libx264` na CPU (Ryzen 7 5825U, 8 núcleos). A Radeon integrada tem o codificador **`h264_amf`**, que o FFmpeg já reconhece | Opção "Acelerar exportação (AMD)" com comparação automática de tempo e qualidade (tamanho, VMAF ou inspeção) num vídeo de teste; fallback para CPU | ~0,5 dia |
| **Diagnóstico "Testar meu PC"** | Saber o tempo previsto antes de enfileirar 10 vídeos | Render de 10 s de amostra, mede o tempo, estima por minuto de vídeo e mostra na Nova produção | ~0,5 dia |
| **Miniaturas no lugar de vídeos** | Listas com dezenas de `<video>` ficam pretas e pesadas | Usar `trabalho/analise/quadros/` | ~0,5 dia |
| **Abertura mais leve do painel** | Hoje o Garimpo sobe junto | Sai com a seção 3 | — |
| **Disciplina de commits** | 30 arquivos sem commit é risco real | Commit por story; a Central avisa quando há trabalho sem commit (opcional) | contínuo |
| **Limpeza de episódios de teste** | 22 episódios, vários de piloto | Ação "Arquivar" (move para `episodios/_arquivo`), não apagar | ~0,5 dia |

---

## 7. Roteiro de execução

| Fase | Stories | Resultado | Esforço |
|---|---|---|---|
| **0. Segurança** | Commit do trabalho atual | Ponto de restauração | minutos |
| **1. Enxugar** | 5.1 Remover Calendário, Radar, Nichos, Garimpo automático e legado | Menu menor, painel abre mais rápido | ~0,5 dia |
| **2. Um lugar por episódio** | 5.2 Espaço do episódio · 5.3 Central com lote e janela de horário · Nova produção "Colar do chat" · legendas com 3 estilos · `CREDITOS.txt` · ElevenLabs | Produzir vários vídeos sem pular de tela | ~5 a 6 dias |
| **3. Flow e escala de imagens** | 5.4 Prompts e pacotes · 5.5 Pasta vigiada e encaixe · 5.6 Adaptador Gemini API · Cotas e créditos · Thumbnail com IA · OAuth do YouTube ligado | 300 imagens por vídeo com ~2 min de trabalho seu; publicação direta | ~6 a 7 dias |
| **4. Acabamento de documentário** | Habilidades que faltam (mapa, barras, tela dividida, cartão de pessoa, seta e círculo) · Wikimedia e Internet Archive | Paridade com as 18 animações da referência, com fontes de arquivo | ~5 a 7 dias |
| **5. Desempenho** | Exportação AMF · Testar meu PC · miniaturas · arquivar episódios | Render mais rápido e previsível | ~2 dias |
| **6. Desktop** | Modo aplicativo → (depois) instalador | Seção 9 | 0,5 dia → 3 a 5 dias |

**Marco de valor:** ao fim da fase 3, você cola um roteiro (ou 10), clica em Produzir, cola as instruções do Flow quando o sistema pedir, e recebe os vídeos prontos para publicar.

---

## 8. Decisões que dependem de você
1. **Limpeza do Garimpo:** remoção total do código ou deixá-lo inerte atrás de uma opção desligada?
2. **Flow:**
   - **Caminho A:** confirma o uso, com 1 instrução por lote e baixar a coleção?
   - **Caminho B:** quer suporte ao formato de alguma extensão de lote específica?
   - **Caminho C:** confirma que fica fora? É o que eu recomendo.
3. **Contas:** quantas contas Ultra, e qual grupo de canais em cada uma? O sistema só anota; não troca de conta sozinho.
4. **API Gemini:** ativar os créditos mensais de Google Cloud das contas Ultra no Google Developer Program e usar a API para completar imagens automaticamente?
5. **ElevenLabs:** vai usar? Se sim, com qual voz por canal?
6. **YouTube:** criar a credencial OAuth no Google Cloud para ligar publicação e Analytics?
7. **Episódios de teste:** pode arquivar os pilotos?

---

## 9. Quando vale criar um aplicativo de desktop (uso pessoal)

**Como é hoje:** um servidor Python local (`Estudio.cmd`, `fv painel`) mais o painel no navegador. Tudo já roda no seu computador. "Virar desktop" não muda o motor; muda **como você abre e convive** com o sistema.

| Nível | O que é | Ganho | Custo | Quando |
|---|---|---|---|---|
| **1. Modo aplicativo** | O `Estudio.cmd` abre o painel numa **janela própria** (Edge/Chrome `--app`, sem abas e barra de endereço); ícone no menu Iniciar e na área de trabalho; **ícone na bandeja** com o status da fila, "abrir painel" e "parar"; opção de iniciar com o Windows; avisos nativos do Windows | Parece um programa; não se perde entre abas; a fila noturna fica visível | **~0,5 dia** | **Já vale**, logo depois da fase 1 |
| **2. Janela nativa** | O painel dentro de uma janela nativa do Python (pywebview, usando o WebView2 que já vem no Windows) com menus próprios, arrastar pastas para dentro e abrir arquivos no Explorer | Arrastar ZIPs do Flow para a janela; integração com a pasta vigiada; uma só coisa para abrir e fechar | ~1 a 2 dias | Depois da **fase 3** (Ponte Flow), quando arrastar e soltar pastas virar rotina |
| **3. Instalador completo** | Um `.exe` que instala tudo: Python, FFmpeg, Node e Remotion, modelos (Piper, CLIP, Whisper), atalhos e atualização | Reinstalar em outro PC ou depois de formatar com um clique | ~3 a 5 dias + manutenção a cada mudança de dependência (instalador de vários GB) | **Só se** for usar em outro computador, formatar com frequência ou dar para outra pessoa usar. Para uso pessoal numa máquina, o custo não se paga |

**Sinais de que chegou a hora do nível 2 ou 3:** você abre o sistema todo dia; esquece o servidor ligado ou desligado; quer arrastar pastas do Flow direto; ou vai trocar de computador.

**O que não justifica um desktop:** "automatizar o Flow por dentro de uma janela própria". Isso tem o mesmo problema de termos do caminho C.

**Recomendação:** nível 1 junto da fase 1; nível 2 ao fim da fase 3; nível 3 só por necessidade concreta.

---

## 10. Fontes consultadas (01/12/2026)
**Referência analisada**
- Faceless Studio: [início](https://studiofaceless.com.br) · [termos](https://studiofaceless.com.br/termos) · [privacidade](https://studiofaceless.com.br/privacidade) · [créditos](https://studiofaceless.com.br/creditos)

**Google Flow (ajuda oficial)**
- [Agent](https://support.google.com/flow/answer/17093911?hl=en) · [Créditos](https://support.google.com/flow/answer/16526234) · [Projetos e download](https://support.google.com/flow/answer/16935308?hl=en) · [Edição e Scenebuilder](https://support.google.com/flow/answer/16935718?hl=en) · [Imagens](https://support.google.com/flow/answer/16729550?hl=en) · [Vídeos](https://support.google.com/flow/answer/16353334?hl=en) · [Modelos](https://support.google.com/flow/answer/16352836?hl=en) · [Restrições](https://support.google.com/flow/answer/16353544?hl=en)

**Termos do Google**
- [Termos de Serviço](https://policies.google.com/terms) · [Política de uso de IA generativa](https://policies.google.com/terms/generative-ai/use-policy) · [Termos do Google One](https://one.google.com/terms-of-service)

**API e créditos de desenvolvedor**
- [Créditos de Google Cloud para AI Pro/Ultra](https://blog.google/innovation-and-ai/technology/developers-tools/google-cloud-credits-gdp-ai-studio/) · [Preços da Gemini API](https://ai.google.dev/pricing) · [Veo 3.1 Lite na Vertex](https://cloud.google.com/blog/products/ai-machine-learning/veo-3-1-lite-and-a-new-veo-upscaling-capability-on-vertex-ai)

**Extensões e automação (terceiros, não verificadas)**
- [Batch Prompts & Bulk Download](https://chromewebstore.google.com/detail/google-flow-batch-prompts/fcflodlgakjmiglpkoojjgigckpfehan) · [Veo Automation](https://veoautomation.com/) · [Flow AutoKuak](https://chromewebstore.google.com/detail/flow-autokuak-%E2%80%94-bulk-prom/caghnhmmakaeolgnlbiplnbcomngnhki) · [Projeto aberto no GitHub](https://github.com/Shivanshu85/Google-Flow-Automation) · [useapi.net (não oficial)](https://useapi.net/docs/api-google-flow-v1)

**Relatos de bloqueio (fórum, causa não confirmada)**
- ["Unusual activity"](https://discuss.ai.google.dev/t/flow-we-detected-unusual-activity/171191) · ["Come back tomorrow"](https://discuss.ai.google.dev/t/google-ai-ultra-20x-account-locked-out-with-come-back-tomorrow-error-in-google-flow/188404)

**Preços de terceiros (conferir no site oficial antes de decidir)**
- [Flow e Veo, wavespeed.ai](https://wavespeed.ai/blog/cost-and-billing/google-flow-pricing-2026/) · [Nano Banana, magichour.ai](https://magichour.ai/blog/nano-banana-pro-pricing)

> Este documento não é aconselhamento jurídico. Os termos do Google não tratam o Flow, as extensões ou as várias contas pelo nome. Releia as páginas oficiais antes de adotar os caminhos B ou C.
