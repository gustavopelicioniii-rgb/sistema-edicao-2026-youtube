# fluxo-video — produção local reutilizável entre canais

Um único motor de edição (`motor/` + `motion/`) e várias configurações:

| Camada | Onde fica | O que contém |
|---|---|---|
| **Perfil do canal** | `perfis/<nome>.json` | idioma, formato, identidade visual, ritmo, legendas, áudio, templates de motion |
| **Episódio** | `episodios/<nome>/` | links, fontes, roteiro, narração, músicas, `timeline.json`, cache e exportações |
| **Motor** | `motor/*.py`, `fv.py` | baixar → analisar → montar timeline → renderizar → verificar |
| **Motion** | `motion/src/*.tsx` (Remotion) | templates genéricos: `Comparacao`, `CartaoData`, `CartaoTitulo` |

O motor não contém nomes de jogos, cores, textos nem caminhos de canal. Tudo isso vem do perfil
ou do roteiro/timeline do episódio.

## Estúdio de 1 clique

**Painel:** dê dois cliques em `Estudio.cmd` (ou rode `.\fv.ps1 painel`). Ele abre `http://127.0.0.1:8765` no
navegador com seis telas:

- **Novo vídeo:** canal, tema, duração e REC.
- **Vídeo:** as 9 etapas acendendo, o log ao vivo, a prévia do MP4, a escolha de thumbnail e título, cópia da
  descrição e das tags, e "rodar de novo".
- **Vídeos:** biblioteca dos episódios.
- **Canais:** estilo aprendido e formulário para aprender um novo.
- **Bibliotecas:** importação da Mixkit.
- **Configuração:** quais chaves existem.

As produções entram numa fila e rodam uma por vez. O painel só aceita conexões do próprio computador, e
fechar a janela do `Estudio.cmd` desliga o painel. Pela linha de comando:

```powershell
# 1) uma vez por canal: aprende o estilo de 1 a 5 vídeos de referência
.\fv.ps1 canal meu-canal --referencia https://www.youtube.com/watch?v=XXXX --idioma pt --nicho "curiosidades de engenharia"
# 2) cada vídeo: tema -> MP4 + thumbnails + título/descrição/tags prontos
.\fv.ps1 produzir --canal meu-canal --tema "Como funciona um porta-aviões" --duracao 8
```

**Revisão antes da exportação.** Na tela Nova produção, escolha **Explicador visual** para destacar medidas,
cronologias e trechos sobre empuxo ou **Documentário de arquivo** para mostrar cronologias e a origem registrada
das imagens de arquivo. Por padrão, esses estilos preparam um vídeo de até 20 segundos, títulos e capas JPEG
para aprovação. A narração e a montagem servem de base para a prévia. A exportação completa começa após
**Aprovar e exportar**. No storyboard, **Aprovar e travar** protege a cena e as duas bordas de corte.
Use **Salvar aprovações** para guardar as travas sem renderizar de novo.

Para usar a mesma etapa pela linha de comando, adicione `--estilo explicador-visual --revisar-abertura` a
`produzir`. Consulte as opções com `.\fv.ps1 abertura <episodio>`. Aprove a opção selecionada usando
`abertura <episodio> --aprovar --versao <versao> --titulo "<titulo>" --capa thumbnail_1.jpg`. Depois execute
`produzir <episodio> --de render` para exportar o pacote completo.

**Roteiro pelo GPT.** Com uma sessão da conta ChatGPT ativa no Codex, **GPT (conta ChatGPT)** aparece
selecionado em Nova produção. Confira a conexão em Configurações. O estúdio usa o login oficial e os
limites da conta. Pela linha de comando, selecione `--llm codex`. A voz **Piper** roda localmente.
Na mistura de imagens, escolha **IA** para reservar parte da produção às imagens geradas pela Cloudflare
e deixe o restante ser escolhido do acervo ou dos bancos habilitados.

**Documentário / Vox.** Selecione o estilo em Nova produção ou use `--estilo documentario-vox`.
O estúdio alterna recortes de imagem, colagens em papel e mudanças de enquadramento. O título e os capítulos
do roteiro dão os rótulos das colagens. Quando há fontes de arquivo identificadas, o corte mostra o crédito
cadastrado. Para escolher o rótulo de um trecho,
adicione `@destaque: Texto | Data ou seção | Crédito da imagem` antes do parágrafo. O render das colagens
usa o Remotion e o FFmpeg que já vêm sendo usados no estúdio.

| Etapa | O que faz | Arquivos |
|---|---|---|
| `canal` | mede ritmo de cortes, paleta, movimento de câmera, velocidade da fala e duração; com LLM, escreve o guia de estilo do roteiro (padrões, nunca o conteúdo) | `perfis/<canal>.json`, `perfis/estilos/<canal>.md` |
| `roteiro` | roteiro original + `@busca` por parágrafo, 5 títulos, descrição, tags, texto da thumbnail, capítulos | `roteiro.json`, `roteiro.txt` |
| `narracao` | voz local Piper (ajustada ao ritmo do canal), voz do Windows ou ElevenLabs; tempo exato de cada parágrafo | `narracao.wav`, `trabalho/narracao.json` |
| `midia` | vídeos de banco por parágrafo (Pexels, Pixabay, acervo local por CLIP) + trilha da biblioteca | `fontes/px_*.mp4`, `fontes/pb_*.mp4`, `trabalho/midia.json` |
| `analisar` → `timeline` → `render` | o fluxo de sempre (CLIP escolhe o trecho dentro do material de cada parágrafo) | `timeline.json`, `saida/*.mp4` |
| `thumbnail` | 3 variantes 1280×720 com os melhores quadros (CLIP + nitidez + rosto) e texto em destaque | `saida/thumbnail_*.jpg`, `saida/thumbnails.jpg` |
| `publicacao` | título, descrição com capítulos válidos, tags ≤ 500 caracteres, créditos do banco de vídeos | `saida/publicacao.json`, `saida/PUBLICAR.md` |
| `verificar` | ffprobe + decodificação + folha de quadros | `saida/*_verificacao.json` |
| `shorts` | 2 Shorts verticais (método yt-shorts): trechos de parágrafos inteiros, 20 a 58 s, ranqueados pela nota do gancho, com texto na tela nos 3 primeiros segundos | `saida/short_*.mp4` + seção no `PUBLICAR.md` |

Do [youtube-agent-skill](https://github.com/jakeschincariol/youtube-agent-skill) (MIT, créditos em
`motor/dados/`), adaptado para pt-BR: o roteiro pede 3 ganchos alternativos com as 21 fórmulas, e o estúdio dá
nota a eles e ao original e fica com o melhor (`fv gancho "texto"` testa um gancho); a publicação confere cada
título junto com a thumbnail (cortes de 60/40 caracteres, palavras vagas, repetição) e põe o mais bem avaliado
primeiro; a etapa `shorts` recorta os Shorts. As outras habilidades do projeto (SEO, retenção, plano, comentários)
seguem disponíveis como skills do Claude.

**Seu roteiro:** no painel, cole o texto pronto no campo "Seu roteiro" (parágrafos separados por linha em branco), ou use `.v.ps1 produzir --canal P --roteiro-arquivo meu_roteiro.txt`. O texto não é alterado: o LLM (Ollama, padrão do `_base.json`) só escolhe as buscas de imagem e os capítulos e escreve título, descrição, tags e texto da thumbnail. O texto fica em `roteiro_usuario.txt` no episódio.

**Suas imagens:** na aba "Imagens e vídeos" do episódio, o cartão "Suas imagens" recebe imagens feitas por você (JPG, PNG ou WEBP, até 25 MB cada). Cada uma vira um take com movimento suave (`fontes/us_<id>.mp4`; o original fica em `fontes/imagens/`) e vai para o início dos `@fontes` do parágrafo escolhido. Em "Automático", o CLIP compara a imagem com a `@busca` de cada parágrafo e escolhe o mais parecido. Na montagem, cada imagem sua ocupa um take do parágrafo antes do banco de vídeos (não é gasta como fundo de cartão de título) e continua no lugar quando a mídia é buscada de novo. Depois de enviar, clique em "Remontar" (roda de novo a partir da Análise). Para tirar uma imagem, use "Remover".

Retomar ou refazer: `.\fv.ps1 produzir <episodio>` só refaz o que mudou (editou um parágrafo do `roteiro.txt`?
a voz e a montagem são refeitas; a mídia dos outros parágrafos fica). `--de midia`, `--ate render` e
`--refazer roteiro` controlam as etapas; o andamento fica em `trabalho/producao.json`. Cada etapa também
roda sozinha: `roteiro`, `narrar`, `midia`, `thumbnail`, `publicacao`.

**Chaves** (arquivo `fluxo-video/.env`, fora do git — veja `.env.exemplo`):

| Chave | Para quê | Sem ela |
|---|---|---|
| `ANTHROPIC_API_KEY` | roteiro e guia de estilo com Claude pela API (`estudio.llm.modelo`, padrão `claude-opus-5-5`; paga por uso) | usa o **Claude Code instalado, no seu plano Pro/Max** (`claude -p`; conta nos limites do plano, uso pessoal); sem ele, o Ollama local (`gemma3:4b`); sem Ollama, grava o pedido em `trabalho/pedido_roteiro.md` (modo manual) |
| `PEXELS_API_KEY`, `PIXABAY_API_KEY` | vídeos de banco (gratuitos, uso comercial) | usa só o acervo local (`fluxo-video/acervo/`) |
| `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN` | imagens por IA grátis (Workers AI, FLUX.1 schnell, Apache 2.0): provedor `ia`, último da lista, só completa as cenas que o banco não cobriu (imagem vira clipe com movimento); e fundo da 3ª thumbnail | sem imagens por IA |
| `ELEVENLABS_API_KEY` | voz ElevenLabs (`estudio.voz.provedor = "elevenlabs"` + `elevenlabs_voz`) | voz Piper local |

**Imagens por IA (Cloudflare):** a cota grátis é de 10.000 neurons por dia, que zera às 00:00 UTC (21h em Brasília).
O FLUX.1 schnell gasta cerca de 58 neurons por imagem 1024×1024 com 4 passos, ou seja, umas 170 imagens por dia.
O `fv` anota o consumo em `imagens_ia_cache/uso.json` e para antes de estourar (`estudio.midia.ia.limite_diario_neurons`).
Imagens repetidas saem do cache, sem gastar cota. Para um canal só de imagens por IA, use
`"provedores": ["ia"]` no perfil e um `estudio.midia.ia.estilo` próprio (ex.: "oil painting, dramatic light").
Quando o vídeo usa imagem de IA, a descrição ganha uma linha avisando, e o `PUBLICAR.md` lembra de marcar
"conteúdo alterado ou sintético" se as cenas parecerem reais.

Bibliotecas locais: `acervo/` (vídeos; indexados uma vez com CLIP em `acervo_indice/`), `trilhas/`
(músicas; 3 por vídeo, em rodízio) e `efeitos/` (sons curtos, guardados para uso futuro). Ajustes do estúdio
ficam em `estudio` no perfil (`perfis/_base.json` mostra todos).

**Garimpo (Radar de tendências e Explorar nichos):** no `.env`, `GARIMPO_PANEL_URL=http://127.0.0.1:5177` e `GARIMPO_PASTA=<pasta do Minerador>`. Ao abrir, o painel sobe o Garimpo sozinho (`npm run serve`, janela minimizada "Garimpo", sem coleta automática) se ele estiver fora do ar. Use "Sincronizar Garimpo" no Radar para trazer dados novos.

### Bancos sem API (ex.: Mixkit)

A Mixkit não tem API e os termos dela proíbem robôs, scripts de download em massa e raspagem da biblioteca.
O caminho permitido é o uso normal: você escolhe e baixa os itens no site e o `fv` organiza o resto.

```powershell
.\fv.ps1 acervo importar $env:USERPROFILE\Downloads --origem mixkit            # só arquivos mixkit-*
.\fv.ps1 acervo importar $env:USERPROFILE\Downloads --origem mixkit --restrito # itens com "Restricted License"
.\fv.ps1 acervo indexar                                                        # prepara a busca por CLIP
.\fv.ps1 acervo listar
```

Vídeos vão para `acervo/mixkit/`, músicas para `trilhas/mixkit/` e sons curtos para `efeitos/mixkit/`, cada pasta
com um `_licenca.json` (origem, licença, uso comercial). O nome descritivo dos arquivos da Mixkit reforça a busca
por CLIP. Itens restritos vão para `acervo/mixkit-restrito/` com `"uso_comercial": false` e ficam fora de canais
com `estudio.monetizado = true` (o padrão). A origem entra nos créditos da descrição. Não redistribua os arquivos
(nem dentro de um produto vendido): cada usuário baixa os seus. O mesmo comando serve para outros bancos ou
para vídeos seus (`--origem proprio --todos`, apontando para uma pasta só com esses arquivos).

## Comandos (PowerShell, dentro de `fluxo-video`)

```powershell
.\fv.ps1 ambiente                                   # versões de tudo
.\fv.ps1 novo meu-episodio --perfil games-comparacao
.\fv.ps1 baixar meu-episodio --limite 1             # testa 1 link antes de baixar a lista toda
.\fv.ps1 baixar meu-episodio                        # baixa o resto (pula o que já baixou)
.\fv.ps1 analisar meu-episodio                      # cortes + CLIP + transcrição (cache)
.\fv.ps1 timeline meu-episodio                      # gera timeline.json (não sobrescreve sem --forcar)
.\fv.ps1 render meu-episodio                        # MP4 a partir da timeline
.\fv.ps1 verificar meu-episodio                     # ffprobe + decodificação + folha de quadros
```

Planejar a partir do YouTube **sem baixar vídeo** (pesquisa e leitura):

```powershell
.\fv.ps1 pesquisar "monster truck crushing cars" --top 20    # ordenado por visualizações
.\fv.ps1 ler meu-episodio                                     # para cada link: transcrição, capítulos e "mais repetidos"
#   resultado em episodios\meu-episodio\trabalho\leitura\<id>.leitura.md
```

Depois, em `links.txt`, marque só os trechos que interessam — o YouTube envia apenas esses pedaços:

```
https://www.youtube.com/watch?v=XXXX | 0:00-0:36, 2:20-2:44
https://www.youtube.com/watch?v=YYYY | 35:33-35:57            # 20 s de um vídeo de 1 h
https://www.youtube.com/watch?v=ZZZZ                          # sem "|": vídeo inteiro
```

`.\fv.ps1 baixar meu-episodio [--margem 1]` grava um arquivo por trecho (`<id>_<inicio>-<fim>.mp4`).

Som original dos clipes: com `audio.audio_das_fontes_db` no perfil (ex.: `-12`), o som de cada take entra
alinhado ao vídeo, com ducking sob a narração. Na timeline fica em `audio_fontes.volume_db`; um clipe
específico pode ter `"audio_db": -40` (quase mudo) ou outro valor.

Narração provisória a partir do roteiro (voz do Windows, só para marcar o tempo):
`powershell -ExecutionPolicy Bypass -File ferramentas\tts_provisorio.ps1 -Episodio episodios\meu-episodio -Voz Daniel`.
Para publicar, troque `narracao.wav` pela definitiva e rode `analisar`, `timeline --forcar` e `render`.

Cortes verticais de conversa (podcast, entrevista, vídeo falado):

```powershell
.\fv.ps1 novo corte01 --perfil cortes-conversa
#   coloque o vídeo em fontes\ (ou links.txt + baixar, ou fontes.txt)
.\fv.ps1 recortar corte01 --fonte <id> --de 754 --ate 812   # trecho vira o episódio; áudio da própria fonte
.\fv.ps1 analisar corte01
.\fv.ps1 timeline corte01
.\fv.ps1 enquadrar corte01        # opcional: grava o enquadramento na timeline para revisar/editar
.\fv.ps1 render corte01           # perfil cortes-conversa já é vertical + rosto_falante
```

Atalhos úteis:

```powershell
.\fv.ps1 buscar meu-episodio "car driving at night on a bridge" --top 8   # triagem CLIP
.\fv.ps1 trocar meu-episodio v012 --candidato 1                            # usa o 1º candidato listado
.\fv.ps1 trocar meu-episodio v012 --fonte t2 --entrada 52.3                # take exato
.\fv.ps1 render meu-episodio --formato vertical                            # Shorts 1080×1920
.\fv.ps1 render meu-episodio --ate 90                                      # prévia dos 90 s iniciais
.\fv.ps1 tudo meu-episodio                                                 # analisar+timeline+render+verificar
```

Se `.\fv.ps1` for bloqueado pela política de execução, rode
`.\.venv\Scripts\python.exe fv.py <comando> ...` (mesmos argumentos).

## Onde colocar os materiais

```
episodios/<nome>/
├── episodio.json      perfil usado, título, ajustes do perfil só para este episódio, faixas a excluir
├── links.txt          um link do YouTube por linha (opcional)
├── fontes.txt         vídeos locais referenciados sem cópia:  t1=D:/videos/trailer1.mp4
├── fontes/            vídeos locais copiados (opcional); fontes/baixados/ = saída do yt-dlp
├── roteiro.txt        texto da narração, parágrafos separados por linha em branco + diretivas @
├── narracao.wav       narração final (a duração dela define a duração do vídeo)
├── musicas/           trilhas, usadas em ordem alfabética até cobrir a duração
├── timeline.json      gerado, editável
├── trabalho/          cache (planos, embeddings, transcrição, segmentos). Pode apagar.
└── saida/             <episodio>_<perfil>_<formato>.mp4 + _verificacao.json + _quadros.jpg
```

Os arquivos originais nunca são modificados: trailers em `fontes.txt` são só lidos, downloads vão para
`fontes/baixados/`, e todo recorte é gravado em `trabalho/`.

### Diretivas do roteiro

Linhas que começam com `@` valem para o parágrafo seguinte; `//` é comentário.

```
@busca: police car with flashing lights at night          (CLIP escolhe os takes desse parágrafo)
@fontes: t1, t2                                           (restringe as fontes desse parágrafo)
@fontes: jly7yoocwjy*                                     (curinga: todos os trechos baixados daquele vídeo)
@comparar: Rótulo A | Rótulo B ; esquerda=t1@11.3 ; direita=lt@75 ; titulo=... ; duracao=5.5
@data: July 20, 1969 | The lunar module lands ; sobrescrito=Four days later ; fundo=t1@3
@titulo: Antes de abrir o jogo ; sobrescrito=Capítulo 1 ; duracao=3
```

Os rótulos da comparação vêm do roteiro (ou de `motion.comparacao.rotulos_padrao` no perfil).
Se `esquerda`/`direita` não forem informados, o motor escolhe um plano e marca o item com
`"revisar": true` — ele nunca afirma qual jogo, lugar ou data aparece na imagem.

## A timeline

`timeline.json` tem a duração, a narração, as trilhas (arquivo, início, volume, ducking, fade), os
efeitos e a lista `video` com cada item:

```json
{ "id": "v017", "tipo": "clipe", "inicio": 39.12, "fim": 41.32, "fonte": "t2", "entrada": 96.133,
  "selecao": "clip", "busca": "a man and a woman standing together", "confianca": 0.2634,
  "revisar": false, "candidatos": [{ "fonte": "lt", "entrada": 66.9, "score": 0.26 }] }
```

- `selecao: "clip"` = escolhido pela busca CLIP; `"sequencial"` = sem busca, por ordem/variedade
  (conteúdo não verificado); `"manual"` = você trocou.
- `revisar: true` = score abaixo de `selecao.clip_limiar` do perfil, ou lado de comparação automático.
  A lista `para_revisar` resume os ids.
- O render usa `entrada + (fim − inicio)`; `saida` é só informativa.
- Para trocar um take: edite `fonte`/`entrada` (ou use `fv trocar`) e rode `render`. Os segmentos têm
  cache por hash — só o item alterado é recodificado; nada é baixado nem analisado de novo.
- `timeline` não sobrescreve suas edições: use `--forcar` (a anterior vai para `trabalho/timeline.anterior.json`).

## Criar um perfil novo (sem tocar no motor)

1. Copie `perfis/documentario-en.json` para `perfis/<novo>.json`.
2. Altere só o que muda — o resto herda de `perfis/_base.json`:
   - `idioma` (`pt`, `en`, `es`…): transcrição e legendas;
   - `formato`: `horizontal` (1920×1080) ou `vertical` (1080×1920);
   - `identidade`: cores, fontes do sistema, `estilo` (`neon` = entradas rápidas e caixas sólidas, `sobrio` = fades e linhas finas);
   - `ritmo`: `take_medio_s`, `take_min_s`, `take_max_s`, `transicao` (`corte`/`fade`), `respiro_final_s`;
   - `legendas`: `modo` (`palavra` destaca a palavra falada, `bloco` mostra a frase), fonte, tamanho, cores, contorno, margem, maiúsculas;
   - `audio`: `trilha_db`, `ducking`, `ducking_intensidade`, `fade_trilha_s`, `loudness_lufs`;
   - `motion`: template e duração padrão de `comparacao`, `data` e `titulo`;
   - `selecao`: `clip_limiar`, `luminancia_minima`, `cena_limiar` (PySceneDetect), `plano_max_s` (planos mais
     longos — plano contínuo ou fusões que o detector não vê — são divididos, cada pedaço com CLIP próprio);
   - `whisper.modelo`: `small` (padrão na CPU), `medium`/`large-v3` se houver GPU.
3. `.\fv.ps1 novo ep01 --perfil <novo>`.

Um episódio pode ajustar o perfil só para ele em `episodio.json → sobrescrever_perfil`.

## Exemplo: episódio completo de 10 a 15 minutos

```powershell
.\fv.ps1 novo gta6-ep07 --perfil games-comparacao --titulo "Ep. 7"
# coloque: episodios\gta6-ep07\links.txt (os 20 links), roteiro.txt, narracao.wav, musicas\*.wav
.\fv.ps1 baixar gta6-ep07 --limite 1        # confirme que 1 download funciona
.\fv.ps1 baixar gta6-ep07                   # restante (pula o já baixado)
.\fv.ps1 analisar gta6-ep07                 # 20 vídeos de ~3 min: ~10–20 min na CPU (cache depois)
.\fv.ps1 timeline gta6-ep07
#   revise timeline.json: itens em "para_revisar", rótulos, volumes
#   (opcional) prévia rápida antes de exportar tudo:
.\fv.ps1 render gta6-ep07 --ate 90
.\fv.ps1 render gta6-ep07
.\fv.ps1 verificar gta6-ep07
```

Para o documentário em inglês, troque só o perfil: `--perfil documentario-en`.

### Shorts (vertical)

Mesma timeline, outro formato de saída:

```powershell
.\fv.ps1 render gta6-ep07 --formato vertical --ate 59
.\fv.ps1 verificar gta6-ep07 --formato vertical
```

O enquadramento vertical segue `vertical.enquadramento` do perfil (`fundo_desfocado` ou `corte_central`);
a comparação vira tela empilhada e as legendas sobem para a área segura. Para um canal só de Shorts,
crie um perfil com `"formato": "vertical"` e ritmo mais curto.

## Enquadramento que segue quem fala (`rosto_falante`)

No vertical, `vertical.enquadramento: "rosto_falante"` (ou `render --formato vertical --enquadramento rosto_falante`)
corta o quadro 16:9 em 9:16 centralizado no rosto de quem está falando:

1. o YuNet (OpenCV, local, `modelos/`) detecta rostos ~10×/s e agrupa em `r1, r2…` (da esquerda para a direita);
2. quem fala = rosto cuja região da boca mais se mexe (descontado o movimento da cabeça); o áudio da própria
   fonte só segura o plano em silêncio;
3. a troca exige `min_troca_s` de vantagem (evita pisca-pisca), mas o corte volta para o início da fala;
4. sem rosto, ou só rostos pequenos (`rosto_min_largura` — miniaturas, picture-in-picture), usa `sem_rosto`
   (`fundo_desfocado` por padrão); vários rostos sem falante claro que cabem no quadro → centraliza o grupo.

Ajustes em `vertical.rosto` do perfil: `min_troca_s`, `margem_troca`, `min_plano_s`, `transicao`
(`corte` ou `suave` com `transicao_s`), `sem_rosto`, `rosto_min_largura`, `limiar_deteccao`.

Revisão: `fv enquadrar <ep>` grava em cada clipe `enquadramento.trechos` (`inicio`, `fim`, `cx` 0–1, `rosto`,
`motivo`). Edite `cx` e marque `"origem": "manual"` — manuais nunca são recalculados; automáticos são refeitos
sozinhos se o take mudar. Limitações: boca coberta (máscara, microfone na frente) vira "maior rosto/único rosto";
duas pessoas falando juntas ficam no falante atual.

## Revisão manual (LosslessCut)

O LosslessCut não participa da renderização. Use para conferir um take ou exportar um trecho sem
reencodar e depois copie os tempos para `timeline.json`:

```powershell
& "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\ch.LosslessCut_Microsoft.Winget.Source_8wekyb3d8bbwe\LosslessCut.exe" "caminho\do\clipe.mp4"
```

## Instalação

```powershell
powershell -ExecutionPolicy Bypass -File ferramentas\instalar.ps1
```

Ver `INSTALACAO.md` para as versões validadas e o que foi testado.

## Ferramentas de teste

- `ferramentas/gerar_amostras.py <episodio>` — vídeo e trilha **sintéticos**, marcados "SYNTHETIC TEST FOOTAGE".
- `ferramentas/tts_teste.ps1` — narração **sintética** com voz do Windows (só para teste).
- `ferramentas/gerar_amostra_conversa.py` — **amostra montada** de 2 rostos (mesma pessoa lado a lado,
  um lado congelado por vez) com gabarito conhecido, para testar o `rosto_falante`.

## Histórico e restauração

Execute estes comandos na pasta do Studio OS:

- git log --oneline mostra os pontos de restauração.
- git diff mostra as alterações locais antes de salvar uma nova versão.
- git restore <arquivo> recupera a última versão daquele arquivo e descarta as alterações locais dele.

O histórico cobre código e documentação. Credenciais, banco local, mídias e resultados ficam nas pastas de trabalho.
