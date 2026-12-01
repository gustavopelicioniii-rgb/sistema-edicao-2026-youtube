# Briefing de evolução do Studio OS

29 de novembro de 2026 · Edição, geração e operação de vídeos para YouTube

## Decisão proposta

A próxima versão deve reduzir o tempo que você gasta **trocando cenas, ajustando o ritmo e refazendo exportações**. Para isso, o produto precisa trabalhar por cena, com uma intenção clara para cada imagem, opções de substituição e controle de revisão antes de gastar cota ou renderizar o vídeo inteiro.

O fluxo recomendado é **roteiro e fontes → plano de cenas → mídia → prévia comparável → revisão → exportação → publicação**. O motor local continua sendo a base. Os provedores de IA entram quando ajudam a escrever, escolher, gerar ou revisar um trecho específico.

Este documento revisa as prioridades do [plano de estruturação](plano-estruturacao-studio-os.md) e complementa o [briefing anterior](briefing-melhorias-2026-11-28.md). Critérios técnicos já atendidos, pendências de validação e ideias novas aparecem com evidências separadas.

## 1. Diagnóstico do estúdio hoje

### O que já está no produto

- **Produção.** Assistente com tema ou roteiro próprio, importação de áudio, narração, busca e geração de mídia, montagem, render, thumbnails, metadados e Shorts. Trabalhos passam por fila com histórico e progresso. [Motor de produção](../../motor/estudio.py) · [Nova produção](../../painel/studio-novo.js)
- **Editor.** Timeline embutida na aba Edição e rota própria. Troca de take, ajuste de entrada e corte, encaixe na fala, rascunho, desfazer, alternativas e marcações de revisão. A prévia usa a edição do rascunho e permite escolher 30 ou 60 segundos. [Editor](../../painel/studio-edicao.js) · [Entrega de prévia e revisão](../stories/4.2.previa-revisao.story.md)
- **Mídia.** Pexels, Pixabay, acervo local, imagens do usuário, upload em lote e seleção com CLIP. O catálogo já entende nomes como `p03_02_*.jpg` e manifesto. A montagem própria restringe o material usado aos arquivos do catálogo. [Catálogo](../../motor/lote_catalogo.py) · [Montagem com lote](../../motor/lote_montagem.py)
- **Estilo.** Perfis de canal, aprendizado de referências, Documentário e Montagem com meu material. O piloto ilustrado usa referência de personagem e tem uma abertura animada em Remotion. [Perfis](../../motor/estilos_video.py) · [Piloto ilustrado](../stories/4.1.pre-historia-ilustrada.story.md)
- **Direção.** Há integração do diretor, validação, cache, tetos, justificativas e retorno ao algoritmo por trecho. O revisor opcional amostra até 12 quadros por render. O diretor registra quando gostaria de gerar uma imagem nova, e a geração desse pedido ainda depende de um fluxo próprio de aprovação. [Diretor](../../motor/diretor.py) · [Revisor](../../motor/diretor_revisao.py)
- **Entrega.** Thumbnails e títulos candidatos, capítulos, Shorts, trilhas, verificação do MP4 e integração de publicação com retomada. A operação real em conta e o desempenho editorial exigem validação separada. [Thumbnails](../../motor/thumbnail.py) · [Shorts](../../motor/shorts.py) · [Publicação](../../motor/studio_integracoes.py)

### O que os pilotos mostram

- **Navio.** O vídeo final tem **31,275 s em 1080p**, 7 trechos de clipe, 3 cartões de título e 5 fontes distintas nos clipes. Os cartões ocupam cerca de 9 s. A prévia de 30 s foi gerada pela fila e servida via HTTP. Uma varredura do MP4 encontrou três pausas internas de cerca de 0,92–0,94 s e uma cauda de cerca de 1,51 s, usando −45 dB por pelo menos 0,7 s. São pontos para escutar. Pausas podem ser escolhas narrativas. O episódio está sem trilha na timeline. [Timeline](../../episodios/teste-roteiro-usuario/timeline.json) · [Verificação de exportação](../../episodios/teste-roteiro-usuario/saida/teste-roteiro-usuario_estudio-teste_horizontal_verificacao.json)
- **Pré-história ilustrada.** Há um MP4 de **5 minutos em 1080p**, com 99 clipes e 99 IDs de fonte distintos na timeline. O corte completo está sem trilha e com legendas desativadas nessa timeline. A abertura animada de 30 s existe como exportação separada. O próximo passo é transformar a linguagem dessa abertura em um modo reutilizável dentro do fluxo normal. [Evidência e arquivos](../stories/4.1.pre-historia-ilustrada.story.md)
- **Material próprio.** Três imagens em partes foram recebidas, catalogadas e encaixadas nos parágrafos corretos num MP4 de 17,372 s. Os oito trechos saíram marcados para revisão. Vale testar se o sistema está confundindo baixa confiança semântica com uma atribuição deliberada por nome ou manifesto. O cenário com 300 arquivos e o cenário com 60 imagens e áudio próprio seguem como aceites em aberto. [Story do lote](../stories/3.2.material-em-lote.story.md) · [Story dos estilos](../stories/3.6-estilos.md)
- **Painel e IA externa.** A abertura funciona pelo motor e pela fila local. A inspeção visual da aba Edição ficou em aberto na última entrega. A escolha entre algoritmo e diretor precisa de comparação com as mesmas entradas e execução efetiva com o provedor selecionado. [Story da prévia](../stories/4.2.previa-revisao.story.md) · [Aceite do diretor](plano-estruturacao-studio-os.md#c6-critérios-de-aceite)

Os números acima descrevem os arquivos locais inspecionados. A aprovação técnica do MP4 cobre, entre outros itens, decodificação, áudio, vídeo e resolução. A aprovação editorial requer conferir fala, imagens, texto e ritmo. [Verificador atual](../../motor/verificar.py)

## 2. O que melhorar primeiro

### P0 · Cena como unidade de trabalho

**01. Roteiro visual e storyboard — prioridade máxima.** Dividir o roteiro em trechos de fala com função editorial, por exemplo gancho, explicação, evidência, comparação ou transição. Mostrar uma ficha por trecho com intervalo, narração, visual atual, função, motivo, plano alternativo e dependências. Permitir aprovar e travar cena, fonte, texto ou faixa de tempo. Unir o quadro de cenas à timeline existente usando o mesmo ID de trecho.

**Aceite:** clicar em uma ficha posiciona o editor e toca o trecho. Trocar o visual de uma cena mantém o texto, a faixa de áudio e as cenas travadas. Um erro local mostra o motivo e preserva o resto do episódio.

**02. Busca visual com intenção e alternativas.** Trocar a busca genérica por parágrafo por buscas ligadas à frase e à função da cena. Exibir alternativas de acervo, banco e geração, com miniatura, intervalo, contexto, orientação e origem. Separar sinais como relevância, qualidade, repetição e licença. Permitir dizer “não usar esta fonte neste episódio” ou “prefiro esta cena para esta frase”. Preservar a atribuição explícita por nome ou manifesto e explicar conflitos.

**Aceite:** no piloto do navio, uma frase física apresenta pelo menos um visual explicativo quando houver recurso compatível. Cada opção disponível permite pré-visualizar o trecho real e substituir em um clique. Se o acervo não cobre a cena, o painel mostra a lacuna e a alternativa disponível. A lista distingue “atribuição manual” de “sugestão de baixa confiança”.

**03. Prévia por intervalo e comparação A/B.** Generalizar a prévia atual para início e fim selecionados, com opção de voltar alguns segundos para ouvir o corte. Permitir comparar edição atual versus rascunho, e algoritmo versus diretor, com o mesmo áudio e trecho. Identificar versão, horário, formato e alterações usadas. Sinalizar prévia desatualizada depois de editar.

**Aceite:** gerar apenas 10–20 s de um trecho no meio do vídeo, com legenda e áudio no tempo certo. Reabrir a versão aprovada pelo painel após recarregar a página. Confirmar que arquivos finais, narração e publicação continuam associados à versão correta.

**04. Revisão acionável com níveis de gravidade.** Combinar defeitos detectáveis localmente com sugestões editoriais. A fila já aponta repetição, fonte ausente, lacuna e avisos. Acrescentar silêncio prolongado, clipe congelado, áudio estourado, fonte curta, legendas ilegíveis, textos cortados, faixas sobrepostas e ausência de crédito quando exigido. Mostrar contexto antes e depois. Ações por item: ir ao trecho, ver alternativas, marcar intencional, corrigir e conferir.

**Aceite:** um vídeo de teste com silêncio, quadro preto, sobreposição e fonte ausente indica os intervalos esperados. Pausas intencionais podem ser justificadas. Defeitos que impedem a exportação aparecem separados de sugestões de estilo. O revisor de IA só é chamado quando a revisão visual fizer diferença.

**05. Edição de precisão e reexportação incremental.** Além da troca atual, permitir dividir take na palavra, unir vizinhos, trocar duas cenas, travar trecho, desfazer em grupo e comparar versões salvas. Dar dois controles explícitos para mover corte: manter duração global e redistribuir duração entre vizinhos. Separar etapas que precisam ser refeitas ao mudar take, voz, texto ou trilha. Exibir o que será reutilizado antes de enfileirar.

**Aceite:** trocar um take em um vídeo de cinco minutos reaproveita todos os segmentos compatíveis. Ajuste de música refaz a mixagem e a exportação, com reaproveitamento de imagem quando possível. Dividir e desfazer recupera a timeline anterior sem lacunas ou atraso de narração.

**06. Cenas explicativas reutilizáveis.** Começar pelo diagrama de empuxo, pela comparação peso × água deslocada e pelo corte esquemático do casco. Transformar os exemplos em componentes parametrizados de diagrama, comparação e anotação. Expandir para mapa com rotas, linha do tempo e gráficos de barras ou linhas. Cada componente precisa de dados estruturados, duração, limites de texto e fonte editorial. Incluir prévia antes de aplicar à timeline.

**Aceite:** o navio explica a relação entre as forças com setas e rótulos sincronizados. O diagrama cabe em 16:9 e 9:16. Textos e valores podem ser editados sem reescrever a composição. Gráficos de dados guardam título, unidade e referência.

## 3. Acabamento e geração

### P1 · Fechamento de qualidade após o primeiro piloto

**07. Direção visual por canal.** Criar perfis concretos de documentário ilustrado, documentário com arquivo, explicador técnico e montagem com meu material. Cada perfil define proporção de mídia, ritmo por capítulo, quando usar cartões, movimento de câmera, tipografia, zonas seguras, trilha e transições. Aprender parâmetros a partir de várias referências e permitir ajuste manual.

**08. Gancho e ritmo adaptativos.** Montar o início por intenção da fala e por promessa do título. Permitir que o gancho fixe um ritmo distinto do resto do episódio. Substituir cartões genéricos por sobreposições quando o plano precisa continuar. Mostrar a distribuição de duração dos takes e alertar quando blocos de abertura ou fechamento ficaram lentos para o perfil escolhido.

**09. Geração de imagem por cena e continuidade de personagem.** Criar ficha reutilizável de personagem, cenário e identidade visual. Armazenar prompts, referências, modelo, cota e variantes por cena. Aprovar três quadros-chave antes de gerar o lote. Seguir com paleta, figurino e enquadramento coerentes no episódio inteiro. Oferecer reprocessamento pontual e opção local quando disponível.

**10. Catálogo em escala.** Validar upload, normalização e deduplicação com 300 arquivos. Exibir progresso por etapa, erros por arquivo, índice de duplicados e retomada após interrupção. Criar filtros por tipo, origem, parágrafo, licença e uso. Permitir reatribuir vários arquivos a um parágrafo e exportar o manifesto. Manter uma biblioteca reaproveitável por canal e distinguir referências de estilo dos arquivos que podem entrar no vídeo.

**11. Roteiro com conferência de fatos.** Para documentários, manter afirmações específicas com fonte, data e status de revisão. Distinguir fato, hipótese e dramatização no roteiro. Exibir o que precisa de confirmação antes da narração, preservar a redação do usuário e manter alternativas de gancho editáveis. Atualizar voz e cenas somente nos parágrafos alterados quando o alinhamento permitir.

**12. Controle de narração.** Adicionar dicionário de pronúncia por canal, pausas por frase, amostra de voz e regravação de trecho. A importação de voz precisa mostrar forma de onda e discrepâncias entre fala e texto. Guardar voz, configuração e referência usada em cada revisão. Clonagem de voz, quando adotada, requer autorização da pessoa e gestão das referências.

**13. Trilha e efeitos por capítulo.** Expandir a biblioteca atual com audição no contexto da fala, busca por duração e clima, pontos de entrada, fade, ducking e volumes por faixa. Permitir efeitos discretos ligados a marcadores editoriais. Medir LUFS e pico verdadeiro no arquivo exportado e mostrar alertas por faixa.

**14. Legendas e acessibilidade.** Selecionar onde a legenda aparece por trecho, corrigir só palavras problemáticas e oferecer saída com e sem legenda queimada, mais SRT/VTT. Testar vertical em áreas sobrepostas pela interface do destino. Oferecer capítulo, contraste e tamanho configuráveis por perfil.

**15. Acabamento de takes.** Criar correção de cor por canal, LUT opcional, grão, vinheta e composição com área de leitura protegida. Ajustar zoom e recorte olhando o sujeito. Entram depois o parallax com separação de planos e transições gráficas. Usar a abertura ilustrada como teste de movimento por cena e de reaproveitamento.

**Aceite do conjunto:** produzir um explicador de 4–6 minutos e um ilustrado de cerca de cinco minutos com os mesmos estilos reaproveitados em novos roteiros. Uma revisão registra coerência de personagem, sincronia, ritmo, ausência de corte de textos, mixagem e rastreabilidade das mídias.

## 4. Operação, desempenho e entrega

### P1 · Confiabilidade que libera volume

**16. Recovery da fila e orçamento por episódio.** Estado durável por etapa, tentativas e ações de continuar, pausar e cancelar onde for seguro. Restaurar a fila após fechar o painel. Reservar teto de texto, imagens e vídeo por episódio. Mostrar estimativa e uso real por operação, tentativa e reaproveitamento de cache. Separar chamadas locais, cotas e custo cobrado quando o provedor fornece esse dado.

**17. Previews leves e exportação previsível.** Gerar arquivos menores para edição e usar as origens no render final. Medir etapas que dominam tempo e memória, priorizar cache local e testar aceleração de hardware com fallback. Oferecer qualidade de prévia e saída, verificação de espaço antes de exportar, limpeza seletiva de arquivos recriáveis e preservação dos originais. Cada versão do vídeo recebe nome e identificação próprios.

**18. Verificação da entrega.** Registrar a versão final que passou nos testes de mídia, áudio, legenda e dimensões. Validar todos os formatos solicitados antes de declarar pronto. Exibir quais arquivos precisam ser revistos e fornecer um pacote local com vídeo, legenda, thumbnail, metadados e créditos. Incluir opção de levar a timeline, cortes e referências para outro editor num formato de intercâmbio.

**19. Revisão de cena e aprovações.** Criar rascunho, em revisão, aprovado e publicado por versão. Notas com timecode, autor e resolução. Na publicação, escolher explicitamente arquivo, thumbnail, canal, visibilidade, agendamento e declaração de conteúdo sintético quando aplicável. Preservar o recibo, evitar duplicar envio e manter exportação manual pronta.

**Aceite do conjunto:** interromper produção e envio local em pontos diferentes, restaurar e conferir que trabalhos não foram duplicados. Demonstrar qual versão e quais arquivos foram aprovados. A publicação real tem um aceite próprio e usa autorização explícita.

### P2 · Crescimento após a edição principal estar validada

**20. Shorts e reaproveitamento editorial.** O corte automático já existe. Acrescentar revisão de início e final, recorte vertical com área segura, gancho escrito para a versão curta, legendas, título próprio e recorte alternativo quando uma cena horizontal não funcionar. Permitir escolher trechos antes de exportar.

**21. Título e thumbnail como um conjunto.** Exibir várias combinações lado a lado e uma simulação de leitura no tamanho do feed. Permitir mover texto, reformular o recorte de imagem e guardar versões. Vincular a promessa do título ao que os primeiros segundos entregam e registrar a combinação escolhida.

**22. Calendário, filas por canal e aprovação em lote.** Agendar produções com regras explícitas de prioridade, orçamento e horários. Aprovar um conjunto de roteiros ou cortes mantendo pendências de cada episódio separadas. Usar o Garimpo para sugerir temas e referências com dados datados, deixando a decisão editorial registrada. Abrir caminhos da biblioteca do canal direto para a Nova produção.

**23. Retenção como aprendizado.** Importar dados próprios após a publicação e marcar onde houve queda ou pico sobre a timeline. Comparar vídeos semelhantes e registrar hipóteses para o próximo episódio. Vincular a versão publicada e o pacote escolhido aos dados de desempenho. O usuário aprova alterações no perfil que afetarão produções futuras.

**24. Expansões opcionais.** Avaliar dublagem em outros idiomas, geração de pequenos trechos de vídeo quando o acervo não cobre a cena, exportações para redes adicionais e novas integrações de voz e acervo. Cada provedor novo passa por teste pequeno com custo, direitos de uso, qualidade, estabilidade e plano B medidos. Colaboração remota e armazenamento compartilhado entram quando houver demanda comprovada de equipe.

## 5. Princípios de implementação

- **Separar plano editorial de resultado.** O plano diz o que a cena deve comunicar. O editor guarda o que foi aprovado. A saída é um artefato versionado. Uma alteração de normalização, template ou provedor deve ter rastreio nas três partes.
- **Dar previsibilidade à IA.** Usar saídas estruturadas, candidatos permitidos, modelos identificados, tetos independentes para texto e imagem e fallback por trecho. Manter o diretor editável e justificar cada escolha. Aprovar por episódio quais dados podem sair do computador, para qual provedor e com qual limite. Usar APIs e ferramentas oficiais nas integrações de conta.
- **Guardar a procedência.** Para cada mídia, registrar origem, licença, identificação, URL quando aplicável, data e uso no vídeo. Para conteúdo gerado, guardar modelo e referências autorizadas. Usar material próprio ou autorizado para copiar elementos de marca e reaproveitar trechos. Similaridade de estilo deve resultar em um perfil original do canal.
- **Proteger estado e segredos.** Arquivos de trabalho, credenciais e histórico ficam locais. Restringir o acesso a arquivos às áreas autorizadas do episódio e acervo. Acrescentar confirmação para publicação, gastos pagos e exclusão. Fazer backup restaurável de configuração, timelines e manifestos e testar a restauração.
- **Reaproveitar o que existe.** Continuar com o motor de montagem, a timeline, FFmpeg, Remotion e a fila atuais. Evoluir contratos e componentes em histórias pequenas. Cobrir importações antigas e manter abertura de projetos já salvos. Validar no terminal antes de integrar a interface.
- **Conferir o resultado real.** Usar testes de motor, testes do painel e arquivos exportados. Abrir prévia em desktop e celular, testar teclado, conferir primeiros e últimos segundos, formatos e áudio. Execuções com provedores externos e dados do canal ficam registradas como aceites independentes.

## 6. Plano de execução

### Entrega 1 · Aprovar a abertura antes de produzir tudo

Trabalhar os itens **01–06** numa primeira fatia. Entregar ficha de cena, prévia por intervalo, comparação A/B, alertas acionáveis e o primeiro diagrama do navio. Começar pelos primeiros 30 s usando a narração atual. Manter a versão original para comparação e medir tempo de revisão.

**Resultado demonstrável:** duas aberturas com o mesmo áudio e duração. A revisada usa imagem que explica o empuxo, troca os cartões excessivos por sobreposições onde fizer sentido e trata pausas de acordo com a intenção. O editor aponta onde a cena mudou e permite voltar à versão anterior.

### Entrega 2 · Produzir um episódio de 4–6 minutos repetível

Concluir os itens **07–15** de maior impacto para os dois estilos iniciais. Fazer dois testes de biblioteca. Um com 60 imagens nomeadas e áudio próprio para conferir o encaixe. Outro com 300 arquivos, interrupção e reenvio para medir retomada e deduplicação. Comparar algoritmo e diretor usando mídia e roteiro iguais. Usar provedor real apenas com autorização e teto definidos.

**Resultado demonstrável:** duas produções longas com processo repetível, biblioteca reutilizável, voz alinhada e aprovação por cena. Registrar custo e tempo por modo, inclusive quando o algoritmo resolver o episódio sozinho.

### Entrega 3 · Tornar a produção confiável em volume

Completar os itens **16–19**. Validar retomada, cache, verificação e entrega em mais de um formato. Testar publicação com conta autorizada e fluxo de aprovação. Depois ampliar Shorts, calendário e análise de audiência com os itens **20–24**.

O tamanho das entregas precisa ser estimado por story. Integrações de conta, testes editoriais e exportações longas devem ter agenda e orçamento próprios. Mapas complexos, vídeo generativo e colaboração remota podem avançar em paralelo quando houver um piloto que dependa deles.

## 7. Como medir o ganho

Usar o mesmo roteiro, narração e material nas comparações. Registrar o formato, a versão do motor, se o cache estava aquecido e o provedor escolhido. As metas abaixo são propostas para validar no piloto.

- **Tempo até primeira prévia utilizável.** Medir do clique até a reprodução. Meta inicial de reduzir em 30% o tempo mediano em comparação com o fluxo atual, usando o mesmo computador e trecho.
- **Tempo até aprovação e minutos de trabalho ativo.** Medir quanto levou entre abrir e aprovar o vídeo, separando espera de render do tempo gasto pelo editor. Meta inicial de reduzir em 30% o trabalho ativo.
- **Taxa de troca de cenas.** Contar cenas substituídas, ajustadas ou aceitas, com o motivo. Meta inicial de pelo menos 80% aceitas sem troca em dois pilotos longos. Reportar também quantas cenas foram revisadas.
- **Qualidade editorial.** Avaliar de 1 a 5 clareza, relação fala–imagem, ritmo, som e coerência visual. Comparar versões sem indicar qual foi feita pelo diretor. Meta proposta de preferência pela versão revisada em pelo menos dois de três vídeos.
- **Precisão e recuperação em lote.** Meta de 100% de acerto para atribuições explícitas válidas, retomada desde o último pedaço confirmado e nenhum item duplicado no reenvio idêntico. Para encaixe sem nome ou manifesto, revisar uma amostra manual com critérios documentados.
- **Custo e reaproveitamento.** Contar chamadas, imagens, minutos renderizados, reutilização de segmentos e custo efetivo quando disponível. Meta de respeitar o teto em todos os testes. Registrar o custo nos modos 100% local, híbrido e com mídia gerada.
- **Exportação.** Conferir áudio e vídeo decodificáveis, duração, resolução, quadro inicial, quadro final, legendas e correspondência dos arquivos com a versão aprovada. Metas de volume apoiadas em execuções registradas.

## 8. Primeira story sugerida

**Prévia de qualquer trecho e storyboard da abertura do navio.**

- Como editor, quero clicar em uma cena, ver o segmento de fala, comparar opções e renderizar só aquele intervalo para escolher qual comunica melhor.
- Aceite 1. Uma seleção de 10–20 s reaproveita o áudio e leva as legendas e a trilha no tempo correto.
- Aceite 2. Algoritmo e rascunho aparecem lado a lado ou alternam no mesmo timecode, com a mesma narração.
- Aceite 3. Uma cena substituída mantém a aprovação e as fontes das demais.
- Aceite 4. O diagrama de empuxo entra como elemento de cena editável e funciona na horizontal e na vertical.
- Aceite 5. O piloto registra tempo de revisão, cenas trocadas, segmentos reaproveitados e decisões editoriais.
- Referências de implementação. [Editor](../../motor/edicao.py), [render parcial](../../motor/render.py), [painel de edição](../../painel/studio-edicao.js) e [componentes de motion](../../motion/src/Root.tsx).

