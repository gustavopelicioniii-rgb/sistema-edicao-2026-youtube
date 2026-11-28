# Estilo medido — estudio-teste

Gerado por `fv canal` em 2026-11-27.

## Referências

- [Why Was BIGFOOT Banned From Monster Jam? The Real Story 🤯](https://www.youtube.com/watch?v=jW7NHKzDSj4) — Motor Facts, 93775 views, 4 min; analisados 220.5 s, 53 planos, fala 184.7 ppm (faster-whisper), gancho com corte a cada 1.37 s

## Medidas e o que virou perfil

| Medida | Valor | No perfil |
|---|---|---|
| Duração dos planos (mediana / p15 / p85) | 3.0 / 1.27 / 7.01 s | take 3.0 s (mín 1.27, máx 7.01) |
| Cortes por minuto | 14.8 | variação [1.0, 0.55, 1.7, 0.82, 1.4, 0.55, 1.8, 1.09] |
| Saturação média (0–255) | 73.2 | estilo `sobrio` |
| Paleta dominante | #5c5662, #8d756d, #373236, #c29e95, #7884c5, #ded6e1 | acento #7884c5, fundo #373236 |
| Movimento de câmera (amostras) | {'zoom_out': 8, 'zoom_in': 5, 'deriva': 11, 'estatico': 16} | movimentos ['zoom_in', 'deriva_esq', 'zoom_out', 'nenhum', 'deriva_dir', 'nenhum'] |
| Fala (palavras/min) | [184.7] | 185 ppm |
| Duração dos vídeos | [3.7] min | alvo 4 min |

## Heurísticas (confira)

- Transição `fade` só quando a mediana dos planos passa de 5 s; caso contrário, corte seco.
- Legenda palavra a palavra, em maiúsculas, quando o corte é rápido (mediana < 2,3 s).
- O movimento é estimado pelo fluxo óptico; movimento do próprio assunto pode parecer câmera.

## Guia de estilo do roteiro (LLM)

- **nicho**: Curiosidades sobre veículos gigantes e motores
- **publico**: Entusiastas de veículos pesados, fãs de motor esportivo, público interessado em histórias de negócios e competição no mundo do automobilismo.
- **tom**: Conversacional, entusiasta, com pitadas de drama e narrativa. O apresentador se aproxima do público como um amigo que compartilha uma história interessante.
- **gancho**: Começar com uma pergunta intrigante ou uma afirmação chocante sobre um nome conhecido (como Bigfoot) para imediatamente capturar a atenção do espectador e gerar curiosidade. Usar emojis impactantes para enfatizar pontos-chave.
- **estrutura**: Introdução (gancho e contexto), desenvolvimento da narrativa cronológica (com foco na história da disputa), análise das implicações (por que isso aconteceu, o que mudou), e conclusão (reflexão, pergunta para o público). Estrutura modular com transições suaves entre os tópicos.
- **linguagem**: Informal, acessível e sem jargões excessivos. Uso de analogias e exemplos simples para explicar conceitos técnicos. Adaptação da linguagem para o público, evitando termos muito específicos que possam confundir.
- **recursos**: Utilização de linguagem figurativa (metáforas, comparações) para tornar a história mais vívida e envolvente. Criação de suspense através da apresentação de conflitos e desafios.  Uso de perguntas retóricas para estimular o pensamento do espectador e incentivá-lo a interagir.
- **cta**: Incentivar comentários, perguntas e sugestões de temas. Promover o canal através de um pedido de inscrição e ativação do sino de notificações.  Conectar o vídeo com outros conteúdos do canal.
- **evitar**: Excesso de informações técnicas que possam sobrecarregar o espectador.  Uso de linguagem condescendente ou arrogante.  Falta de clareza na apresentação da história.  Falta de um apelo à ação claro e direto.

### Ideias de temas
- A História da Construção dos Maquinhos de Combate
- Os Motores Mais Poderosos de Veículos Gigantes: Uma Comparação
- As Regras Secretas das Competições de Monstros Caminhões
- A Evolução dos Monstros Caminhões: Da Era Independente à Monster Jam
- O Impacto da Tecnologia nos Monstros Caminhões Modernos
- Os Maior Estruturas de Veículos Gigantes do Mundo
- As Curiosidades dos Veículos Gigantes em Diferentes Países
- Como os Monstros Caminhões São Projetados e Construídos
