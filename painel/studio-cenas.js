/* Revisar cenas: cada cena com a frase dita e a imagem, antes de exportar. Troca por outra opção do material do
   episódio, gera por IA ou usa uma imagem sua; depois "Aprovar e exportar" segue a produção do render em diante. */
"use strict";

(() => {
  const ORIGEM = { banco: "Banco", ia: "IA", sua: "Sua imagem" };
  const hms = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

  function htmlPedido(p) {
    return `<div class="cn-meta" role="status"><b>Esperando a imagem do Meta AI</b>
      <span>Cole o prompt no Meta AI, gere e baixe a imagem. O estúdio coloca na cena sozinho.</span>
      <code>${esc(p.prompt)}</code>
      <div class="cn-acoes"><button class="botao pequeno" type="button" data-cn-meta-copiar>Copiar prompt</button>
        <a class="botao pequeno" href="${esc(p.url || "https://www.meta.ai/")}" target="_blank" rel="noopener">Abrir o Meta AI</a>
        <button class="botao pequeno" type="button" data-cn-meta-cancelar="${esc(p.id)}">Cancelar</button></div></div>`;
  }

  function htmlCena(c, aberta, alts, pedido) {
    const selos = [];
    if (c.fraca) selos.push('<span class="cn-selo" data-tom="ambar">Imagem fraca</span>');
    if (c.ia_automatica) selos.push('<span class="cn-selo" data-tom="roxo">IA automática</span>');
    if (c.manual) selos.push('<span class="cn-selo" data-tom="verde">Escolhida por você</span>');
    if (c.animacao) selos.push(`<span class="cn-selo">Animação · ${esc(c.animacao.replace(/_/g, " "))}</span>`);
    else if (c.origem) selos.push(`<span class="cn-selo">${esc(ORIGEM[c.origem] || c.origem)}${c.confianca != null ? ` · ${Math.round(c.confianca * 100)}%` : ""}</span>`);
    const img = c.quadro ? `<img src="${url(c.quadro)}" alt="" loading="lazy">` : '<span class="cn-sem">sem prévia</span>';
    const acoes = c.tipo === "clipe" ? `<div class="cn-acoes">
        <button class="botao pequeno" type="button" data-cn-alts aria-expanded="${aberta}">${aberta ? "Fechar opções" : "Outras opções"}</button>
        <button class="botao pequeno" type="button" data-cn-ia>Gerar por IA</button>
        <button class="botao pequeno" type="button" data-cn-meta title="Usa o Muse da sua conta no Meta AI: você gera e baixa, o estúdio importa">Meta AI</button>
        <label class="botao pequeno cn-arquivo">Minha imagem<input type="file" accept="image/*" data-cn-arquivo hidden></label>
      </div>` : '<p class="cn-dica">Animações se ajustam no editor da timeline.</p>';
    let lista = "";
    if (aberta) {
      lista = alts === null ? '<p class="cn-dica" aria-live="polite">Procurando no material do episódio…</p>'
        : !alts.length ? '<p class="cn-dica">Nada parecido no material baixado. Tente “Gerar por IA” ou envie uma imagem.</p>'
        : `<div class="cn-alts" role="list">${alts.map((a, k) => `<button type="button" role="listitem" class="cn-alt" data-cn-escolher="${k}" title="Usar esta (${Math.round(a.score * 100)}%)">
            ${a.quadro ? `<img src="${url(a.quadro)}" alt="Opção ${k + 1}" loading="lazy">` : `<span>${k + 1}</span>`}<small>${Math.round(a.score * 100)}%</small></button>`).join("")}</div>`;
    }
    return `<article class="cn-cena${c.fraca ? " fraca" : ""}" data-cena="${esc(c.id)}">
      <div class="cn-img">${img}<span class="cn-tempo">${hms(c.inicio)}–${hms(c.fim)}</span></div>
      <div class="cn-corpo"><p class="cn-frase">“${esc(c.frase || "(sem fala)")}”</p>
        <div class="cn-selos">${selos.join("")}</div>${acoes}${pedido ? htmlPedido(pedido) : ""}${lista}</div>
    </article>`;
  }

  async function montar(caixa, nome, opcoes = {}) {
    const vista = { filtro: "todas", aberta: null, alts: null, ocupado: false };
    let r = null;
    let pedidos = {};
    let relogio = null;

    async function carregar() {
      try {
        const [cenas, meta] = await Promise.all([api(`cenas/${encodeURIComponent(nome)}`),
          api(`meta/${encodeURIComponent(nome)}`).catch(() => ({ pendentes: [] }))]);
        r = cenas;
        pedidos = Object.fromEntries(meta.pendentes.filter((p) => p.alvo === "cena").map((p) => [p.cena, {...p, url: meta.url}]));
        desenhar();
        vigiar();
      }
      catch (e) { caixa.innerHTML = `<p class="os-sheet faixa vermelha">${esc(e.message)}</p>`; }
    }

    // enquanto houver pedido do Meta AI esperando, confere a cada 4 s se a imagem já entrou
    function vigiar() {
      clearInterval(relogio);
      if (!Object.keys(pedidos).length) return;
      relogio = setInterval(async () => {
        if (!caixa.isConnected) return clearInterval(relogio);
        const meta = await api(`meta/${encodeURIComponent(nome)}`).catch(() => null);
        if (!meta) return;
        const ainda = new Set(meta.pendentes.filter((p) => p.alvo === "cena").map((p) => p.cena));
        const chegou = Object.keys(pedidos).filter((c) => !ainda.has(c));
        if (chegou.length) {
          const ok = meta.recentes.filter((p) => chegou.includes(p.cena) && p.status === "importado").length;
          if (ok) toast(`${ok} imagem(ns) do Meta AI colocada(s) na cena`);
          await carregar();
        }
      }, 4000);
    }

    function desenhar() {
      if (r.estado === "aguardando") {
        caixa.innerHTML = `<section class="os-sheet cn-vazio"><h2>Revisar cenas</h2><p>As cenas aparecem aqui depois da montagem. Você vê a frase dita e a imagem de cada uma e troca as fracas antes de exportar.</p></section>`;
        return;
      }
      const cenas = r.cenas.filter((c) => vista.filtro === "todas" || c.fraca || c.ia_automatica);
      const pendente = r.estado !== "aprovada";
      const ia = r.ia_disponivel;
      caixa.innerHTML = `<div class="cn">
        <section class="os-sheet cn-topo">
          <div><h2>Revisar cenas</h2>
            <p class="dim">${r.cenas.length} cenas · ${r.fracas ? `<b class="cn-alerta">${r.fracas} com imagem fraca</b>` : "nenhuma com imagem fraca"}${ia ? "" : " · sem gerador de imagens configurado"}</p></div>
          <div class="cn-topo-acoes">
            <div class="fl-filtros" role="group" aria-label="Filtrar cenas">${[["todas", "Todas"], ["atencao", "Pedem atenção"]].map(([id, t]) =>
              `<button type="button" class="botao pequeno${vista.filtro === id ? " ativo" : ""}" data-cn-filtro="${id}" aria-pressed="${vista.filtro === id}">${t}</button>`).join("")}</div>
            <button class="os-button primary" type="button" data-cn-aprovar ${vista.ocupado ? "disabled" : ""}>${pendente ? "Aprovar e exportar" : "Exportar de novo"}</button>
          </div>
          ${pendente && r.ativa ? '<p class="faixa ambar cn-faixa"><b>A produção está esperando você</b><span>Confira as cenas marcadas e clique em “Aprovar e exportar”.</span></p>' : ""}
          <label class="marcar cn-ligar"><input type="checkbox" data-cn-ativa ${r.ativa ? "checked" : ""}> Parar para revisar as cenas quando a montagem for refeita</label>
        </section>
        <div class="cn-grade">${cenas.map((c) => htmlCena(c, vista.aberta === c.id, vista.aberta === c.id ? vista.alts : null, pedidos[c.id])).join("") || '<p class="dim">Nenhuma cena pede atenção.</p>'}</div>
      </div>`;
      ligar();
    }

    async function acao(caminho, corpo, ok) {
      vista.ocupado = true;
      try {
        const res = await api(`cenas/${encodeURIComponent(nome)}/${caminho}`, corpo);
        if (ok) toast(ok);
        return res;
      } catch (e) { toast(e.message, true); return null; }
      finally { vista.ocupado = false; }
    }

    function ligar() {
      $$("[data-cn-filtro]", caixa).forEach((b) => b.addEventListener("click", () => { vista.filtro = b.dataset.cnFiltro; desenhar(); }));
      $("[data-cn-ativa]", caixa)?.addEventListener("change", async (ev) => {
        const res = await acao("ativar", { ativa: ev.target.checked }, ev.target.checked ? "A produção vai parar para você revisar" : "Revisão automática desligada");
        if (res) { r = res; desenhar(); }
      });
      $("[data-cn-aprovar]", caixa)?.addEventListener("click", async (ev) => {
        ev.currentTarget.disabled = true;
        const res = await acao("aprovar", {}, "Aprovado: exportação na fila");
        if (res) { r = res; desenhar(); opcoes.aoAprovar?.(res.trabalho); }
        else ev.currentTarget.disabled = false;
      });
      for (const card of $$("[data-cena]", caixa)) {
        const id = card.dataset.cena;
        $("[data-cn-alts]", card)?.addEventListener("click", async () => {
          if (vista.aberta === id) { vista.aberta = null; desenhar(); return; }
          vista.aberta = id; vista.alts = null; desenhar();
          try { vista.alts = (await api(`cenas/${encodeURIComponent(nome)}/alternativas?id=${encodeURIComponent(id)}`)).itens; }
          catch (e) { vista.alts = []; toast(e.message, true); }
          if (vista.aberta === id) desenhar();
        });
        $$("[data-cn-escolher]", card).forEach((b) => b.addEventListener("click", async () => {
          const alt = vista.alts[Number(b.dataset.cnEscolher)];
          const res = await acao("trocar", { id, fonte: alt.fonte, entrada: alt.entrada }, "Cena trocada");
          if (res) { r = res; vista.aberta = null; desenhar(); }
        }));
        $("[data-cn-ia]", card)?.addEventListener("click", async (ev) => {
          if (!r.ia_disponivel) { toast("Configure a Cloudflare ou a Gemini API em Configurações para gerar imagens.", true); return; }
          const atual = r.cenas.find((c) => c.id === id);
          const descricao = prompt("Descreva a imagem (em inglês funciona melhor). Deixe como está para usar a busca da cena:", atual?.busca || atual?.frase || "");
          if (descricao === null) return;
          ev.currentTarget.disabled = true;
          ev.currentTarget.textContent = "Gerando…";
          const res = await acao("ia", { id, descricao }, "Imagem gerada e colocada na cena");
          if (res) r = res;
          desenhar();
        });
        $("[data-cn-meta]", card)?.addEventListener("click", async () => {
          try {  // copia antes de abrir a aba: com a aba nova em foco, o navegador não deixa copiar
            const p = await api(`meta/${encodeURIComponent(nome)}/pedir`, { alvo: "cena", cena: id });
            pedidos[id] = p;
            await copiar(p.prompt, "Prompt copiado: cole no Meta AI e baixe a imagem").catch(() => {});
            window.open(p.url, "_blank", "noopener");
            desenhar(); vigiar();
          } catch (e) { toast(e.message, true); }
        });
        $("[data-cn-meta-copiar]", card)?.addEventListener("click", () => copiar(pedidos[id].prompt, "Prompt copiado"));
        $("[data-cn-meta-cancelar]", card)?.addEventListener("click", async (ev) => {
          try { await api(`meta/${encodeURIComponent(nome)}/cancelar`, { id: ev.currentTarget.dataset.cnMetaCancelar }); }
          catch (e) { toast(e.message, true); }
          delete pedidos[id]; desenhar(); vigiar();
        });
        $("[data-cn-arquivo]", card)?.addEventListener("change", async (ev) => {
          const arquivo = ev.target.files?.[0];
          if (!arquivo) return;
          try {
            const resp = await fetch(`/api/cenas/${encodeURIComponent(nome)}/imagem`, { method: "POST", body: arquivo,
              headers: { "X-FV-Token": TOKEN, "Content-Type": arquivo.type || "image/jpeg", "X-Cena": id, "X-Nome-Arquivo": encodeURIComponent(arquivo.name) } });
            const dados = await resp.json();
            if (!resp.ok) throw new Error(dados.erro || `HTTP ${resp.status}`);
            r = dados; toast("Sua imagem entrou na cena"); desenhar();
          } catch (e) { toast(e.message, true); }
        });
      }
    }

    caixa.innerHTML = '<p class="os-sheet dim">Carregando as cenas…</p>';
    await carregar();
  }

  // Thumbnail pelo Meta AI (o Muse escreve texto legível na imagem): vira mais uma opção na aba Thumbnail
  async function thumbMeta(caixa, nome, aoChegar = () => {}) {
    let relogio = null;
    async function desenhar() {
      const meta = await api(`meta/${encodeURIComponent(nome)}`).catch(() => ({ pendentes: [] }));
      const p = meta.pendentes.find((x) => x.alvo === "thumbnail");
      caixa.innerHTML = `<div class="caixa cn-thumb"><h3>Thumbnail com o Muse (Meta AI)</h3>
        <p class="dim">O Muse escreve texto legível na imagem. O estúdio monta o prompt; você gera e baixa no Meta AI com a sua conta, e ela entra aqui como mais uma opção.</p>
        ${p ? `<div class="cn-meta" role="status"><b>Esperando a thumbnail do Meta AI</b><code>${esc(p.prompt)}</code>
            <div class="cn-acoes"><button class="botao pequeno" type="button" data-tm-copiar>Copiar prompt</button>
            <a class="botao pequeno" href="${esc(meta.url)}" target="_blank" rel="noopener">Abrir o Meta AI</a>
            <button class="botao pequeno" type="button" data-tm-cancelar>Cancelar</button></div></div>`
          : `<form class="form-linhas cn-thumb-form" data-tm-form><div class="grade-2">
              <label>Texto da thumbnail<input name="texto" maxlength="60" placeholder="o estúdio usa o texto sugerido do vídeo"></label>
              <label>O que mostrar (opcional)<input name="descricao" maxlength="200" placeholder="ex.: navio gigante ao pôr do sol"></label></div>
              <div class="barra-acoes"><button class="os-button primary" type="submit">Criar no Meta AI</button></div></form>`}
      </div>`;
      $("[data-tm-form]", caixa)?.addEventListener("submit", async (ev) => {
        ev.preventDefault();
        try {
          const dados = Object.fromEntries(new FormData(ev.target));
          const pedido = await api(`meta/${encodeURIComponent(nome)}/pedir`, { alvo: "thumbnail", ...dados });
          await copiar(pedido.prompt, "Prompt copiado: cole no Meta AI e baixe a imagem").catch(() => {});
          window.open(pedido.url, "_blank", "noopener");
          await desenhar();
        } catch (e) { toast(e.message, true); }
      });
      $("[data-tm-copiar]", caixa)?.addEventListener("click", () => copiar(p.prompt, "Prompt copiado"));
      $("[data-tm-cancelar]", caixa)?.addEventListener("click", async () => {
        await api(`meta/${encodeURIComponent(nome)}/cancelar`, { id: p.id }).catch((e) => toast(e.message, true));
        await desenhar();
      });
      clearInterval(relogio);
      if (p) relogio = setInterval(async () => {
        if (!caixa.isConnected) return clearInterval(relogio);
        const agora = await api(`meta/${encodeURIComponent(nome)}`).catch(() => null);
        if (agora && !agora.pendentes.some((x) => x.id === p.id)) {
          clearInterval(relogio);
          if (agora.recentes.some((x) => x.id === p.id && x.status === "importado")) { toast("Thumbnail do Meta AI adicionada"); aoChegar(); }
          await desenhar();
        }
      }, 4000);
    }
    await desenhar();
  }

  window.StudioCenas = { montar, thumbMeta };
})();
