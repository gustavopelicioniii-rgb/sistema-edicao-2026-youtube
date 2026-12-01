"use strict";
async function telaConfig(alvo) {
  const c = await carregarConfig(true);
  const linha = (nome, desc, ok, link) => `<div class="config-linha"><div><code>${nome}</code></div>
    <div>${ok ? '<span class="ok">● configurada</span>' : '<span class="nao">○ ausente</span>'} <span class="dim">— ${desc}</span>
    ${!ok && link ? ` <a href="${link}" target="_blank" rel="noopener noreferrer" class="dim">obter ↗</a>` : ""}</div></div>`;
  alvo.innerHTML = `<div class="entrada">
    <div class="cabeca"><div><h1>Configurações</h1>
      <p class="sub">As chaves ficam só no seu computador, no arquivo <span class="mono">.env</span> da pasta do projeto. O painel nunca mostra os valores, só se cada uma existe.</p></div>
      <div class="barra-acoes"><button class="botao" id="b-env" type="button">Abrir .env no Bloco de Notas</button><button class="botao" id="b-recarregar" type="button">Verificar de novo</button></div></div>
    <div class="caixa">
      ${linha("ANTHROPIC_API_KEY", "roteiro e guia de estilo com Claude pela API (paga por uso)", c.chaves.ANTHROPIC_API_KEY, "https://console.anthropic.com/")}
      <div class="config-linha"><div><code>GPT via Codex</code></div><div>${c.codex_status === "chatgpt"
        ? '<span class="ok">● conta ChatGPT conectada</span> <span class="dim">— o roteiro usa os limites da conta</span>'
        : c.codex_status === "ausente" ? '<span class="nao">○ Codex indisponível</span>'
          : '<span class="nao">○ login ChatGPT indisponível</span> <span class="dim">— entre no Codex com sua conta ChatGPT e verifique novamente</span>'}</div></div>
      <div class="config-linha"><div><code>Claude Code</code></div><div>${c.claude_code
        ? (c.claude_code_aninhado ? '<span class="nao">○ instalado, mas bloqueado</span> <span class="dim">— painel aberto de dentro do Claude Code; abra pelo Estudio.cmd</span>'
          : '<span class="ok">● pronto</span> <span class="dim">— sem chave de API, o roteiro usa o seu plano Claude (conta nos limites de uso)</span>')
        : '<span class="nao">○ não instalado</span> <span class="dim">— npm install -g @anthropic-ai/claude-code</span>'}</div></div>
      ${linha("PEXELS_API_KEY", "vídeos de banco gratuitos", c.chaves.PEXELS_API_KEY, "https://www.pexels.com/api/")}
      ${linha("PIXABAY_API_KEY", "vídeos de banco gratuitos", c.chaves.PIXABAY_API_KEY, "https://pixabay.com/api/docs/")}
      ${linha("CLOUDFLARE_ACCOUNT_ID", "imagens por IA grátis (Workers AI): ID da conta", c.chaves.CLOUDFLARE_ACCOUNT_ID, "https://dash.cloudflare.com/?to=/:account/ai/workers-ai")}
      ${linha("CLOUDFLARE_API_TOKEN", "imagens por IA grátis: token com Workers AI Read e Edit", c.chaves.CLOUDFLARE_API_TOKEN, "https://dash.cloudflare.com/?to=/:account/ai/workers-ai")}
      ${c.ia_aviso ? `<div class="config-linha"><div><code>Cloudflare</code></div><div><span class="nao" style="color:var(--rec)">● corrigir</span> <span class="dim">— ${esc(c.ia_aviso)}</span></div></div>` : ""}
      ${c.ia_imagens ? `<div class="config-linha"><div><code>Cota Cloudflare</code></div><div class="dim">${esc(c.ia_uso)}</div></div>` : ""}
      ${linha("ELEVENLABS_API_KEY", "voz ElevenLabs (opcional; a padrão é a Piper local)", c.chaves.ELEVENLABS_API_KEY, "https://elevenlabs.io/")}
      <div class="config-linha"><div><code>Ollama</code></div><div>${c.ollama ? `<span class="ok">● rodando</span> <span class="dim">— ${esc(c.ollama.join(", ") || "nenhum modelo")}</span>` : '<span class="nao">○ parado</span> <span class="dim">— abra o app Ollama para roteiro local sem chave</span>'}</div></div>
      <div class="config-linha"><div><code>Vozes Piper</code></div><div>${c.vozes_piper.length ? esc(c.vozes_piper.join(", ")) : '<span class="dim">nenhuma ainda (baixa sozinha na 1ª narração)</span>'}</div></div>
      <div class="config-linha"><div><code>Bibliotecas</code></div><div>${c.acervo_videos} vídeo(s) no acervo · ${c.trilhas} trilha(s) · <a href="#/bibliotecas">gerenciar</a></div></div>
    </div>
    <p class="dim" style="font-size:13px;margin-top:14px">Depois de salvar o .env, clique em “Verificar de novo”. Cada produção nova já usa as chaves atualizadas.</p>
  </div>`;
  $("#b-env").addEventListener("click", () => api("config/abrir-env", {}).then(() => toast("Abrindo o .env… salve e volte aqui")).catch((e) => toast(e.message, true)));
  $("#b-recarregar").addEventListener("click", async () => { await telaConfig(alvo); toast("Verificado"); });
  const preferencias = document.createElement("div");
  alvo.querySelector(".entrada")?.append(preferencias);
  window.StudioQualidade?.renderPreferencias(preferencias);
  await window.StudioExtras.config(alvo);
}

