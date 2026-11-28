# Instalação e testes — registro de 2026-11-18

Máquina: Windows 11 Pro (10.0.26300), **sem GPU NVIDIA** (`nvidia-smi` ausente, `torch.cuda.is_available() = False`).
Transcrição e CLIP rodam na CPU (faster-whisper `small` int8, CLIP ViT-B/32).

Repetir tudo: `powershell -ExecutionPolicy Bypass -File ferramentas\instalar.ps1`

## Ferramentas

| Ferramenta | Versão | Como | Estado |
|---|---|---|---|
| Python | 3.12.10 | já instalado (Microsoft Store) | reaproveitado; venv local em `.venv/` |
| Node / npm | 25.7.0 / 11.10.1 | já instalado | reaproveitado |
| FFmpeg / ffprobe | 9.0.2 (gyan.dev full) | já instalado (winget `Gyan.FFmpeg`) | reaproveitado |
| yt-dlp | 2026.10.26 | já instalado (winget `yt-dlp.yt-dlp`) | reaproveitado |
| torch / torchvision | 2.15.0+cpu / 0.29.2+cpu | `pip --index-url https://download.pytorch.org/whl/cpu` | instalado no `.venv` |
| faster-whisper | 1.2.1 (ctranslate2 4.9.0) | pip | instalado; modelo `small` baixado no 1º uso (cache do Hugging Face) |
| PySceneDetect | 0.7.3 (opencv-python 5.1.0.95) | pip | instalado |
| CLIP (openai/CLIP) | 1.0 (git) | `pip install git+https://github.com/openai/CLIP.git` | instalado; pesos ViT-B/32 (338 MB) baixados no 1º uso |
| Remotion | 4.0.543 (`remotion`, `@remotion/cli`) | `npm install` em `motion/` | instalado local; Chrome headless baixado no 1º render |
| LosslessCut | 3.70.2 | `winget install ch.LosslessCut` | instalado |
| Detector de rosto YuNet | `face_detection_yunet_2023mar.onnx` (227 KB) | opencv_zoo (GitHub), via `instalar.ps1` ou baixado no 1º uso | em `modelos/`; usa o `cv2.FaceDetectorYN` do OpenCV já instalado |

### Estúdio de 1 clique (2026-11-27)

| Ferramenta | Versão | Como | Estado |
|---|---|---|---|
| SDK oficial da Anthropic (`anthropic`) | 2.14.0 (+ pydantic 2.14.4) | `pip install "anthropic>=2.14"` | instalado no `.venv`; testado com cliente simulado (falta `ANTHROPIC_API_KEY` para o teste real) |
| Piper TTS (`piper-tts`) | 1.8.0 (onnxruntime 1.32.0) | pip (já estava) | voz `pt_BR-faber-medium` (63 MB) baixada do rhasspy/piper-voices para `modelos/piper/` no 1º uso |
| Ollama | `gemma3:4b` já baixado | app Ollama (`ollama serve`) | usado no teste sem chave de API |
| Pexels / Pixabay | API v1 (`/v1/videos/search`) / `/api/videos/` | chaves gratuitas no `.env` | código testado com respostas simuladas; falta chave para o teste real |
| Cloudflare Workers AI (imagens) | REST `/client/v4/accounts/{id}/ai/run/@cf/black-forest-labs/flux-1-schnell` | conta grátis + `CLOUDFLARE_ACCOUNT_ID`/`CLOUDFLARE_API_TOKEN` no `.env` | **testado de verdade em 2026-11-27**: 1024×1024 em ~3 s; episódio `teste-ia` (1:54, 21 cenas só com imagens IA + fundo da 3ª thumbnail) produzido e verificado em 12 min, ~1.344 neurons. O schnell recusa `seed` (HTTP 400). Imagens às vezes trazem pseudotexto/emblemas: revisar |

| Teste do estúdio | Resultado | Mídia usada |
|---|---|---|
| `fv canal estudio-teste` | OK. Referência "Why Was BIGFOOT Banned From Monster Jam?" (Motor Facts, 3,7 min): 53 planos, mediana 3,0 s, 14,8 cortes/min, fala 184,7 ppm (faster-whisper; a legenda do YouTube veio incompleta), paleta e movimento medidos, guia de estilo pelo `gemma3:4b` | **real, YouTube** (só medida, nada entra no vídeo) |
| `fv produzir teste-estudio` (alvo 1,5 min) | OK. Roteiro 196 s (Ollama, 5 parágrafos, 327 palavras); narração 18 s (Piper calibrada a 185 ppm → 113 s); mídia 280 s (21 clipes do acervo por CLIP); análise 306 s; montagem 13 s; render 339 s; thumbnail 33 s; publicação 2 s; verificação 36 s. Saída: MP4 1:54, 1920×1080 H.264/AAC, 3 thumbnails, `PUBLICAR.md` com 5 capítulos | **teste**: acervo = trechos do YouTube já baixados no episódio `monster-truck-top5` (não publicar); trilha sintética do `piloto-doc` |
| Painel (`fv painel`) | OK. 6 telas sem erro no console; escolher título/thumbnail grava `publicacao.json` e `PUBLICAR.md`; "rodar de novo" passa pela fila, com log ao vivo; a escolha se mantém ao refazer a publicação | — |
| Testes unitários | 58/58 OK (`test_motor` + `test_estudio`) | — |
| Sem teste real | Claude (SDK testado com cliente simulado), Pexels, Pixabay, ElevenLabs: faltam as chaves | — |

Achados do teste com o `gemma3:4b`: o roteiro errou um fato (monster trucks "no século XIX"). O modelo também copiou o
exemplo do prompt no texto da thumbnail e pôs um emoji na narração; os dois já são corrigidos na validação. Para roteiro
publicável, use Claude.

### Problema encontrado e corrigido
- faster-whisper 1.2.1 + PyAV 19.0.2: `open() got an unexpected keyword argument 'metadata_errors'`.
  Correção no motor: o áudio é decodificado pelo FFmpeg do sistema e entregue como array ao
  faster-whisper (não depende mais da versão do PyAV).

## Testes — instalação × funcionamento

| Teste | Resultado | Mídia usada |
|---|---|---|
| Download com yt-dlp | OK — `fv baixar teste-download --limite 1`: 1 vídeo em ~19 s (78 MB, 793,8 s, 1920×1080 **AV1** 30 fps + AAC 44,1 kHz), mesclado em `fontes/baixados/9o9u_R0DIlM.mp4` + `.info.json`; decodificação completa sem erros; OpenCV lê AV1 (PySceneDetect/CLIP ok); 2ª execução pulou pelo `trabalho/baixados.txt` | **real — YouTube** (link fornecido pelo usuário em 2026-11-18, episódio `episodios/teste-download`) |
| Transcrição (faster-whisper, CPU) | OK — 212 palavras pt-BR em ~35 s (78 s de áudio); 46 palavras en | **real**: trecho da narração de `gta6-guia` (TTS pt-BR já existente); **teste**: TTS en (voz Zira) |
| Detecção de cortes (PySceneDetect) | OK — t1: 51 planos, t2: 83, lt: 48. Amostra sintética: 6 + 4 detectados para 4 + 4 reais (2 falsos cortes em padrão animado) | **real**: trailers oficiais já no projeto (`gta6-remotion/public/assets/trailers`); **teste**: vídeos sintéticos |
| Busca CLIP por descrição | OK — ex.: "a beach with palm trees" → t1 10,9–17,3 s (score 0,267), conferido visualmente como praia aérea | **real**: trailers |
| Remotion (motion) | OK — `Comparacao`, `CartaoTitulo`, `CartaoData` renderizados e visíveis nas folhas de quadros | — |
| LosslessCut abre um clipe | OK — janela "amostra_sintetica_a.mp4 - LosslessCut 3.70.2", segmento de 24000 ms | teste (vídeo sintético) |
| Trocar 1 take e reexportar | OK — `fv trocar piloto-games v005 --candidato 1` → só `v005` recodificado, reexportação em ~70 s | real |
| Vertical (Shorts) | OK — piloto doc 1080×1920, 23,57 s | teste |
| Corte sincronizado + `rosto_falante` (1 pessoa) | OK — `recortar` 0–40 s → 9 planos; 7 enquadrados no rosto (cx≈0,47–0,58), 2 de gráfico sem rosto → fundo desfocado; plano de grade com rosto em miniatura → fundo desfocado (após `rosto_min_largura`). MP4 1080×1920 40,3 s verificado | **real — YouTube** (`episodios/corte-teste-yt`, fonte = download do teste acima). Apresentador de bandana: boca coberta, quadro segue o único rosto |
| `rosto_falante` com troca entre 2 rostos | OK no gabarito — trecho contínuo de 12 s: r1 0–4,0 s, r2 4,0–8,5 s, r1 8,5–12 s (gabarito 0–4 / 4–8 / 8–12); MP4 1080×1920 12,3 s verificado | **amostra montada** (`ferramentas/gerar_amostra_conversa.py`: mesma pessoa duplicada, um lado congelado). **Pendente: podcast real com 2+ pessoas falando** |
| `fv pesquisar` (YouTube por visualizações, sem baixar) | OK — "monster truck", "monster truck crushing cars", "monster jam freestyle": 15–25 resultados cada, ~10 s | **real — YouTube** |
| `fv ler` (metadados, capítulos, heatmap, legendas) | OK nos 5 vídeos do episódio `monster-truck-top5`; correção: curinga `pt.*` gerava HTTP 429 → idiomas exatos e falha de legenda não interrompe | **real — YouTube** |
| `baixar` só trechos (`URL \| a-b, c-d`) | OK — 28 trechos de 5 vídeos (de 1:37 a 1:00:05) em 20 min, cortes exatos; vídeo de 2014 só existe em 360p | **real — YouTube** |
| Episódio completo `monster-truck-top5` (10 min) | ver tabela de pilotos abaixo | **real — YouTube** + narração provisória (voz Daniel do Windows) |
| Testes unitários | 21/21 OK (+ trechos de links, picos do heatmap, legenda VTT); antes 18/18 OK (inclui decisão de falante, histerese, rosto pequeno, expressão do crop); antes 13/13 OK (`python -m unittest discover tests`); `tsc --noEmit` OK | — |

## Pilotos verificados (ffprobe + decodificação completa sem erros)

| Piloto | Arquivo | Duração | Vídeo | Áudio |
|---|---|---|---|---|
| Games (`games-comparacao`) | `episodios/piloto-games/saida/piloto-games_games-comparacao_horizontal.mp4` | 79,07 s | 1920×1080 H.264 High, 30 fps | AAC 48 kHz estéreo |
| Documentário (`documentario-en`) | `episodios/piloto-doc/saida/piloto-doc_documentario-en_horizontal.mp4` | 23,57 s | 1920×1080 H.264 High, 30 fps | AAC 48 kHz estéreo |
| Top 5 monster truck (`compilacao-acao`) | `episodios/monster-truck-top5/saida/monster-truck-top5_compilacao-acao_horizontal.mp4` | 10:17 (616,98 s) | 1920×1080 H.264 | AAC — narração provisória + som original dos clipes (−27 dB nas pausas, abaixo da voz) |
| Documentário vertical | `episodios/piloto-doc/saida/piloto-doc_documentario-en_vertical.mp4` | 23,57 s | 1080×1920 H.264 | AAC |

Relatórios: `*_verificacao.json`; folhas de quadros (motion visível): `*_quadros.jpg`, na mesma pasta.

Nível de áudio do piloto games (volumedetect): fala ≈ −16,8 dB média; pausa de 0,5 s ≈ −35,6 dB
(trilha abaixo da voz, com ducking).

### Origem da mídia dos pilotos
- **Games — real (local, não YouTube)**: trailers oficiais t1/t2/lt que já estavam no projeto; narração = primeiros
  78,45 s de `gta6-guia/assets/audio/vo.wav` (narração TTS já existente); trilha = `gta6-guia/assets/audio/music.wav`
  (Flow Music, já usada no projeto). Originais não alterados (cópias/recortes no episódio).
- **Documentário — amostras de teste**: vídeos e pad sintéticos (`ferramentas/gerar_amostras.py`, marcados
  "SYNTHETIC TEST FOOTAGE") e narração TTS en (`ferramentas/tts_teste.ps1`). O texto cita fatos do Apollo 11,
  mas as imagens não são de arquivo histórico.
