/* Ponte Flow: aba "Flow" do episódio (prompts, pacotes, importação e conferência) e contas do Flow em Cotas e créditos.
   O estúdio só escreve os pacotes, abre o Flow e lê a pasta vigiada: nunca lê login, senha ou cookie do Google. */
"use strict";

(() => {
  const STATUS = { preparado: "Preparado", enviado: "Enviado ao Flow", parcial: "Importado em parte", importado: "Importado" };
  const METODO = { codigo: "pelo código", ordem: "pela ordem da coleção", clip: "por semelhança", sequencia: "pela sequência", manual: "escolhido por você" };
  const num = (n) => Number(n || 0).toLocaleString("pt-BR");
  const baixa = (c) => c.fid && ["clip", "sequencia"].includes(c.metodo) && (c.confianca || 0) < 0.25;

  function htmlPreparar(r, aberto) {
    const modelos = Object.entries(r.modelos);
    const opModelo = (tipo) => modelos.filter(([, m]) => m.tipo === tipo).map(([id, m]) => `<option value="${esc(id)}" data-tipo="${tipo}">${esc(m.nome)}</option>`).join("");
    const contas = r.contas.map((c) => `<option value="${esc(c.id)}">${esc(c.nome)}</option>`).join("");
    const corpo = `<form class="form-linhas fl-preparar" data-fl-preparar>
      <div class="grade-2">
        <label>O que gerar<select name="tipo"><option value="imagem">Imagens</option><option value="video">Vídeos (Veo, 8 s)</option></select></label>
        <label>Modelo no Flow<select name="modelo">${opModelo("imagem")}${opModelo("video")}</select></label>
      </div>
      <div class="grade-2">
        <label>Cenas por parágrafo<select name="por_paragrafo"><option value="auto">Automático (pela duração)</option>${[1, 2, 3, 4, 6, 8].map((n) => `<option value="${n}">${n}</option>`).join("")}</select></label>
        <label>Itens por pacote<input type="number" name="tamanho" min="5" max="50" value="40"></label>
      </div>
      <div class="grade-2">
        <label>Conta do Flow<select name="conta"><option value="">Escolher depois</option>${contas}</select></label>
        ${r.total ? '<label class="marcar fl-refazer"><input type="checkbox" name="refazer"> Reescrever os prompts que ainda não têm arquivo</label>' : "<span></span>"}
      </div>
      ${r.contas.length ? "" : '<p class="dim">Cadastre suas contas em <a href="#/custos">Cotas e créditos</a> para ver quanto cada pacote gasta.</p>'}
      <div class="barra-acoes"><button class="os-button primary" type="submit">${r.total ? "Criar pacotes para o que falta" : "Gerar prompts e pacotes"}</button></div>
    </form>`;
    return r.total ? `<details class="os-sheet fl-novo" ${aberto ? "open" : ""}><summary>Novo pacote ou prompts refeitos</summary>${corpo}</details>`
      : `<section class="os-sheet"><h2 class="fl-h2">Preparar os pacotes</h2><p class="dim">O estúdio escreve um prompt em inglês para cada cena, com o estilo do canal, e divide em pacotes para o Agent do Flow.</p>${corpo}</section>`;
  }

  function htmlEstimativa(e) {
    if (!e || !e.gasta) return "";
    return `<span class="fl-estimativa" data-cabe="${e.cabe ? "sim" : "nao"}">${e.cabe ? "Cabe" : "Passa do limite"}: usa ${num(e.gasta)} · ${num(e.usado)} de ${num(e.limite)} ${esc(e.unidade)}</span>`;
  }

  function htmlLote(l, r, nome) {
    const contas = r.contas.map((c) => `<option value="${esc(c.id)}" ${c.id === l.conta ? "selected" : ""}>${esc(c.nome)}</option>`).join("");
    const base = `/arquivo/${encodeURIComponent(nome)}/trabalho/flow/${encodeURIComponent(l.codigo)}/`;
    const pct = l.total ? Math.round(100 * l.importados / l.total) : 0;
    return `<article class="fl-lote" data-lote="${esc(l.codigo)}" data-status="${esc(l.status)}">
      <header><b>${esc(l.codigo)}</b><span class="fl-pill">${esc(STATUS[l.status] || l.status)}</span></header>
      <p class="dim">${num(l.total)} ${l.tipo === "video" ? "vídeos" : "imagens"} · ${esc(l.modelo_nome)}</p>
      <div class="fl-barra" role="progressbar" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100" aria-label="Importados"><i style="width:${pct}%"></i></div>
      <p class="fl-sub">${num(l.importados)} de ${num(l.total)} importados</p>
      ${htmlEstimativa(l.estimativa)}
      ${l.api ? `<button class="botao" type="button" data-fl-api data-custo="${l.api.custo}" ${l.api.cabe ? "" : "disabled"} title="${esc(l.api.cabe ? `${l.api.nome} ${l.api.tamanho}, gasto do episódio US$ ${l.api.gasto_episodio.toFixed(2)} de ${l.api.teto_video.toFixed(2)}` : l.api.motivo)}">Gerar o que falta pela Gemini API · ~US$ ${l.api.custo.toFixed(2)}</button>${l.api.cabe ? "" : `<span class="fl-estimativa" data-cabe="nao">${esc(l.api.motivo)}</span>`}` : ""}
      <label class="fl-conta">Conta<select data-fl-conta><option value="">Sem conta</option>${contas}</select></label>
      <div class="barra-acoes">
        <button class="os-button primary" type="button" data-fl-copiar>Copiar instrução</button>
        <button class="botao" type="button" data-fl-abrir>Abrir o Flow</button>
      </div>
      <p class="fl-arquivos"><a href="${base}instrucao.txt" target="_blank" rel="noopener">instrução</a> · <a href="${base}prompts.txt" target="_blank" rel="noopener">TXT</a> · <a href="${base}prompts.csv" target="_blank" rel="noopener">CSV</a> <span class="dim">(extensões de lote)</span></p>
    </article>`;
  }

  function htmlCena(c, origem) {
    const mini = c.miniatura
      ? (/\.mp4$/i.test(c.miniatura) ? `<video src="${url(c.miniatura)}" muted preload="metadata"></video>` : `<img src="${url(c.miniatura)}" alt="" loading="lazy">`)
      : `<div class="fl-vazio">${c.tipo === "video" ? "vídeo" : "imagem"}<br>aguardando</div>`;
    const selo = c.fid ? `<span class="fl-metodo" data-baixa="${baixa(c) ? "sim" : "nao"}">${esc(METODO[c.metodo] || c.metodo)}${c.metodo === "clip" ? ` · ${Math.round((c.confianca || 0) * 100)}%` : ""}</span>` : "";
    let acao = "";
    if (origem && origem !== c.codigo) acao = `<button class="botao pequeno" type="button" data-fl-destino>${c.fid ? "Trocar com esta" : "Pôr aqui"}</button>`;
    else if (origem === c.codigo) acao = `<button class="botao pequeno" type="button" data-fl-cancelar-troca>Cancelar troca</button>`;
    else if (c.fid) acao = `<button class="botao pequeno" type="button" data-fl-trocar>Mudar de cena</button>`;
    return `<article class="fl-cena${origem === c.codigo ? " origem" : ""}" data-cena="${esc(c.codigo)}" data-tipo="${esc(c.tipo)}">
      <div class="fl-mini">${mini}</div>
      <div class="fl-cena-txt"><p><b>${esc(c.codigo.split("-").pop())}</b> · parágrafo ${c.paragrafo} ${selo}</p>
        <p class="fl-resumo" title="${esc(c.resumo)}">“${esc(c.resumo)}…”</p>
        <p class="fl-prompt" data-fl-prompt title="Clique para editar">${esc(c.prompt)}</p>
        <div class="barra-acoes">${acao}</div></div>
    </article>`;
  }

  async function episodio(caixa, nome) {
    const vista = { filtro: "todas", origem: null, abertoPreparar: false, timer: null };
    let r = null;

    async function carregar() {
      if (!caixa.isConnected) return clearInterval(vista.timer);
      if (caixa.contains(document.activeElement) && document.activeElement.matches("textarea,input,select")) return;
      try { r = await api(`flow/${encodeURIComponent(nome)}`); desenhar(); }
      catch (e) { caixa.innerHTML = `<p class="os-sheet faixa vermelha">${esc(e.message)}</p>`; }
    }

    function desenhar() {
      if (!r.tem_roteiro) {
        caixa.innerHTML = `<section class="os-sheet"><h2 class="fl-h2">Ponte Flow</h2><p>O episódio ainda não tem roteiro. Gere ou cole o roteiro e volte aqui para preparar os pacotes do Google Flow.</p></section>`;
        return;
      }
      const cenas = r.cenas.filter((c) => vista.filtro === "todas" || (vista.filtro === "faltam" ? !c.fid : baixa(c)));
      const semDono = r.sem_dono.length ? `<div class="faixa ambar fl-semdono"><b>${num(r.sem_dono.length)} arquivo(s) sem código</b>
          <span>Estão na pasta vigiada sem o código de um pacote (ex.: <code>${esc(r.codigo)}-L01</code>). Importe para este episódio e o estúdio encaixa pela ordem ou por semelhança.</span>
          <label>Pacote de origem<select data-fl-lote-semdono><option value="">Não sei</option>${r.lotes.map((l) => `<option>${esc(l.codigo)}</option>`).join("")}</select></label>
          <button class="botao" type="button" data-fl-importar-semdono>Importar para este episódio</button></div>` : "";
      const pendentes = r.lotes.some((l) => l.status !== "importado");
      caixa.innerHTML = `<div class="os-stack fl">
        <section class="os-sheet fl-topo">
          <div><h2 class="fl-h2">Ponte Flow <small>código ${esc(r.codigo)}</small></h2>
            <p class="dim">Você cola a instrução no Agent do Flow e baixa a coleção para a pasta vigiada. O estúdio importa sozinho e encaixa cada arquivo na cena.</p></div>
          <dl class="fl-numeros"><div><dt>Cenas</dt><dd>${num(r.total)}</dd></div><div><dt>Importadas</dt><dd>${num(r.importadas)}</dd></div><div><dt>Para conferir</dt><dd>${num(r.conferir)}</dd></div></dl>
        </section>
        ${r.lotes.length ? `<section class="os-sheet"><ol class="fl-passos">
            <li><b>Copiar instrução</b> do pacote</li>
            <li>Colar no <b>Agent</b> do Flow (deixe “Confirm before generating: Never” ligado nas configurações do Flow)</li>
            <li>Baixar a coleção para <code>${esc(r.pasta_vigiada)}</code> <button class="botao pequeno" type="button" data-fl-pasta>Abrir pasta</button></li>
            <li>O estúdio importa sozinho; depois, <b>remonte o vídeo</b></li></ol>
          ${pendentes ? "" : `<div class="barra-acoes"><button class="os-button primary" type="button" data-fl-remontar>Remontar o vídeo com o material do Flow</button></div>`}
          ${pendentes && r.importadas ? `<div class="barra-acoes"><button class="botao" type="button" data-fl-remontar>Remontar já com o que entrou</button><button class="botao" type="button" data-fl-importar>Procurar arquivos agora</button></div>` : pendentes ? `<div class="barra-acoes"><button class="botao" type="button" data-fl-importar>Procurar arquivos agora</button></div>` : ""}
        </section>` : ""}
        ${semDono}
        ${r.lotes.length ? `<div class="fl-lotes">${r.lotes.map((l) => htmlLote(l, r, nome)).join("")}</div>` : ""}
        ${htmlPreparar(r, vista.abertoPreparar)}
        ${r.total ? `<section class="os-sheet"><div class="fl-grade-topo"><h2 class="fl-h2">Conferência</h2>
            <div class="fl-filtros" role="group" aria-label="Filtrar cenas">${[["todas", "Todas"], ["faltam", "Sem arquivo"], ["conferir", "Para conferir"]].map(([id, t]) => `<button type="button" class="botao pequeno${vista.filtro === id ? " ativo" : ""}" data-fl-filtro="${id}" aria-pressed="${vista.filtro === id}">${t}</button>`).join("")}</div></div>
          ${vista.origem ? `<p class="faixa ambar">Escolha a cena de destino para o arquivo de <b>${esc(vista.origem)}</b>.</p>` : ""}
          <div class="fl-grade">${cenas.map((c) => htmlCena(c, vista.origem)).join("") || '<p class="dim">Nenhuma cena neste filtro.</p>'}</div></section>` : ""}
      </div>`;
      ligar();
    }

    async function acao(caminho, corpo, ok) {
      try {
        const res = await api(`flow/${encodeURIComponent(nome)}/${caminho}`, corpo);
        if (ok) toast(ok);
        return res;
      } catch (e) { toast(e.message, true); return null; }
    }

    function ligar() {
      const form = $("[data-fl-preparar]", caixa);
      if (form) {
        const sincronizar = () => {
          const tipo = form.elements.tipo.value;
          for (const o of form.elements.modelo.options) o.hidden = o.dataset.tipo !== tipo;
          if (form.elements.modelo.selectedOptions[0]?.hidden) form.elements.modelo.value = [...form.elements.modelo.options].find((o) => !o.hidden).value;
        };
        form.elements.tipo.addEventListener("change", sincronizar);
        sincronizar();
        form.addEventListener("submit", async (ev) => {
          ev.preventDefault();
          const d = Object.fromEntries(new FormData(form));
          d.refazer = !!form.elements.refazer?.checked;
          const botao = $("button[type=submit]", form);
          botao.disabled = true;
          const res = await acao("preparar", d);
          botao.disabled = false;
          if (res) { r = res; vista.abertoPreparar = false; desenhar(); toast(`${num(r.total)} cenas em ${num(r.lotes.length)} pacote(s)`); }
        });
        $("details.fl-novo", caixa)?.addEventListener("toggle", (ev) => { vista.abertoPreparar = ev.target.open; });
      }
      for (const card of $$("[data-lote]", caixa)) {
        const lote = card.dataset.lote;
        $("[data-fl-copiar]", card).addEventListener("click", async () => {
          const res = await acao("instrucao", { lote });
          if (!res) return;
          await copiar(res.texto, "Instrução copiada: cole no Agent do Flow");
          if (card.dataset.status === "preparado") { await acao("lote", { lote, status: "enviado" }); carregar(); }
        });
        $("[data-fl-abrir]", card).addEventListener("click", () => acao("abrir", { conta: $("[data-fl-conta]", card).value }, "Abrindo o Flow no navegador"));
        $("[data-fl-api]", card)?.addEventListener("click", async (ev) => {
          const custo = Number(ev.currentTarget.dataset.custo).toFixed(2);
          if (!confirm(`Gerar as imagens que faltam em ${lote} pela Gemini API? Custo estimado: US$ ${custo}, cobrado no seu projeto do Google Cloud.`)) return;
          if (await acao("api", { lote }, "Geração pela Gemini API na fila")) carregar();
        });
        $("[data-fl-conta]", card).addEventListener("change", async (ev) => { await acao("lote", { lote, conta: ev.target.value || null }, "Conta do pacote alterada"); carregar(); });
      }
      $("[data-fl-pasta]", caixa)?.addEventListener("click", () => acao("pasta", {}));
      $$("[data-fl-importar]", caixa).forEach((b) => b.addEventListener("click", async () => {
        if (await acao("importar", {}, "Importação na fila")) carregar();
      }));
      $("[data-fl-importar-semdono]", caixa)?.addEventListener("click", async () => {
        if (await acao("importar", { sem_dono: true, lote: $("[data-fl-lote-semdono]", caixa).value || undefined }, "Importação na fila")) carregar();
      });
      $$("[data-fl-remontar]", caixa).forEach((b) => b.addEventListener("click", async () => {
        try { await api(`episodio/${encodeURIComponent(nome)}/retomar`, { de: "analisar" }); toast("Remontagem na fila: análise, montagem e render"); }
        catch (e) { toast(e.message, true); }
      }));
      $$("[data-fl-filtro]", caixa).forEach((b) => b.addEventListener("click", () => { vista.filtro = b.dataset.flFiltro; desenhar(); }));
      for (const card of $$("[data-cena]", caixa)) {
        const codigo = card.dataset.cena;
        $("[data-fl-trocar]", card)?.addEventListener("click", () => { vista.origem = codigo; desenhar(); });
        $("[data-fl-cancelar-troca]", card)?.addEventListener("click", () => { vista.origem = null; desenhar(); });
        $("[data-fl-destino]", card)?.addEventListener("click", async () => {
          const de = vista.origem;
          vista.origem = null;
          const res = await acao("mover", { de, para: codigo }, "Arquivo trocado de cena");
          if (res) r = res;
          desenhar();
        });
        $("[data-fl-prompt]", card).addEventListener("click", (ev) => editarPrompt(ev.currentTarget, codigo));
      }
    }

    function editarPrompt(p, codigo) {
      const cena = r.cenas.find((c) => c.codigo === codigo);
      const area = document.createElement("textarea");
      area.className = "fl-editar";
      area.rows = 4;
      area.value = cena.prompt;
      area.setAttribute("aria-label", `Prompt da cena ${codigo}`);
      p.replaceWith(area);
      area.focus();
      let feito = false;
      const salvar = async () => {
        if (feito) return;
        feito = true;
        const novo = area.value.trim();
        if (novo && novo !== cena.prompt) {
          const res = await acao("prompt", { codigo, prompt: novo }, "Prompt salvo (pacote atualizado)");
          if (res) cena.prompt = res.prompt;
        }
        area.blur();
        desenhar();
      };
      area.addEventListener("blur", salvar);
      area.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" && (ev.ctrlKey || ev.metaKey)) salvar();
        if (ev.key === "Escape") { feito = true; desenhar(); }
      });
    }

    caixa.innerHTML = '<p class="os-sheet dim">Carregando a Ponte Flow…</p>';
    await carregar();
    vista.timer = setInterval(() => { if (!vista.origem && !document.hidden) carregar(); }, 8000);
  }

  // ---------------------------------------------------------------- contas e cotas (tela Cotas e créditos)
  function barra(usado, limite) {
    const pct = limite ? Math.min(100, Math.round(100 * usado / limite)) : 0;
    return `<div class="fl-barra" data-nivel="${pct >= 90 ? "alto" : pct >= 70 ? "medio" : "ok"}" role="progressbar" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100"><i style="width:${pct}%"></i></div>`;
  }

  async function contas(caixa) {
    let canais = [];
    try { canais = await carregarCanais(); } catch { /* sem canais, o cadastro segue */ }

    async function desenhar(editar = null) {
      let r;
      try { r = await api("flow-contas"); } catch (e) { caixa.innerHTML = `<p class="faixa vermelha">${esc(e.message)}</p>`; return; }
      const modelos = Object.entries(r.modelos).filter(([, m]) => m.tipo === "imagem");
      const linhas = r.contas.map((c) => `<article class="fl-conta-card" data-conta="${esc(c.id ?? "")}">
          <header><b>${esc(c.nome)}</b><span class="dim">${esc(c.plano_nome)}${c.perfil_chrome ? ` · Chrome: ${esc(c.perfil_chrome)}` : ""}</span></header>
          ${c.canais?.length ? `<p class="dim">Canais: ${c.canais.map(esc).join(", ")}</p>` : ""}
          ${modelos.map(([id, m]) => `<div class="fl-cota"><span>${esc(m.nome)} · últimas 24 h</span><b>${num(c.imagens_24h[id])} / ${num(c.imagens_limite[id])}</b>${barra(c.imagens_24h[id], c.imagens_limite[id])}</div>`).join("")}
          <div class="fl-cota"><span>Créditos de vídeo · mês (${num(c.videos_mes)} vídeos)</span><b>${num(c.creditos_mes)} / ${num(c.creditos_limite)}</b>${barra(c.creditos_mes, c.creditos_limite)}</div>
          ${c.id ? `<div class="barra-acoes"><button class="botao pequeno" type="button" data-fl-abrir-conta>Abrir o Flow</button><button class="botao pequeno" type="button" data-fl-editar>Editar</button><button class="botao pequeno perigo" type="button" data-fl-remover>Remover</button></div>` : ""}
        </article>`).join("");
      const atual = r.contas.find((c) => c.id && c.id === editar) || {};
      let g = null;
      try { g = await api("gemini"); } catch { /* sem a rota, segue só o Flow */ }
      const cardGemini = !g ? "" : g.disponivel && g.config ? `<section class="sp-card fl-contas"><h2>Gemini API (imagens pagas)</h2>
          <p class="sp-nota">${esc(g.config.nome)} ${esc(g.config.tamanho)} · ~US$ ${g.config.preco.toFixed(4)} por imagem · preços conforme ${esc(g.fonte)}</p>
          <div class="fl-contas-grade"><article class="fl-conta-card">
            <div class="fl-cota"><span>Gasto nas últimas 24 h (teto do dia)</span><b>US$ ${g.gasto.dia.toFixed(2)} / ${g.config.teto_dia.toFixed(2)}</b>${barra(g.gasto.dia, g.config.teto_dia)}</div>
            <div class="fl-cota"><span>Gasto no mês · ${num(g.gasto.imagens_mes)} imagens</span><b>US$ ${g.gasto.mes.toFixed(2)}</b></div>
            <p class="dim">Teto por episódio: US$ ${g.config.teto_video.toFixed(2)}. Ajuste GEMINI_TETO_USD_VIDEO e GEMINI_TETO_USD_DIA no .env.</p></article></div></section>`
        : `<section class="sp-card fl-contas"><h2>Gemini API (imagens pagas)</h2><p class="sp-nota">${esc(g.erro || "Desligada: falta GEMINI_API_KEY no .env do projeto. Com ela, cada pacote do Flow ganha o botão “Gerar pela API” e as thumbnails passam a usar a Gemini.")}</p></section>`;
      caixa.innerHTML = cardGemini + `<section class="sp-card fl-contas">
        <h2>Contas do Google Flow</h2>
        <p class="sp-nota">Uso anotado pelo estúdio a cada pacote importado (não há leitura da conta). Limites do plano conforme ${esc(r.fonte)}. Nada de rodízio automático entre contas.</p>
        <div class="fl-contas-grade">${linhas || '<p class="dim">Nenhuma conta cadastrada.</p>'}</div>
        <form class="form-linhas fl-conta-form" data-fl-conta-form>
          <h3>${atual.id ? `Editar ${esc(atual.nome)}` : "Cadastrar conta"}</h3>
          <input type="hidden" name="id" value="${esc(atual.id || "")}">
          <div class="grade-2">
            <label>Apelido (não use o e-mail)<input name="nome" required maxlength="60" placeholder="Ultra 1" value="${esc(atual.nome || "")}"></label>
            <label>Plano<select name="plano">${Object.entries(r.planos).map(([id, p]) => `<option value="${esc(id)}" ${id === atual.plano ? "selected" : ""}>${esc(p.nome)}</option>`).join("")}</select></label>
          </div>
          <label>Perfil do Chrome desta conta<input name="perfil_chrome" placeholder="Profile 1 (veja em chrome://version, “Caminho do perfil”)" pattern="Default|Profile \\d{1,3}" value="${esc(atual.perfil_chrome || "")}"></label>
          ${canais.length ? `<fieldset class="lp-modo"><legend>Canais que usam esta conta</legend><div class="fl-canais">${canais.map((c) => `<label class="marcar"><input type="checkbox" name="canais" value="${esc(c.nome)}" ${(atual.canais || []).includes(c.nome) ? "checked" : ""}> ${esc(c.titulo || c.nome)}</label>`).join("")}</div></fieldset>` : ""}
          <div class="barra-acoes"><button class="os-button primary" type="submit">${atual.id ? "Salvar" : "Cadastrar"}</button>${atual.id ? '<button class="botao" type="button" data-fl-cancelar>Cancelar</button>' : ""}</div>
        </form>
        ${r.recentes.length ? `<details><summary>Últimas importações</summary><table class="fl-tabela"><thead><tr><th>Quando</th><th>Conta</th><th>Episódio</th><th>Pacote</th><th>Quantidade</th></tr></thead><tbody>${r.recentes.map((u) => `<tr><td>${esc(new Date(u.quando).toLocaleString("pt-BR"))}</td><td>${esc((r.contas.find((c) => c.id === u.conta) || {}).nome || "—")}</td><td>${esc(u.episodio)}</td><td>${esc(u.lote)}</td><td>${num(u.quantidade)} ${u.tipo === "video" ? "vídeos" : "imagens"}${u.creditos ? ` · ${num(u.creditos)} créditos` : ""}</td></tr>`).join("")}</tbody></table></details>` : ""}
      </section>`;
      const form = $("[data-fl-conta-form]", caixa);
      form.addEventListener("submit", async (ev) => {
        ev.preventDefault();
        const d = Object.fromEntries(new FormData(form));
        d.canais = $$('input[name="canais"]:checked', form).map((x) => x.value);
        try { await api("flow-contas", d); toast("Conta salva"); desenhar(); } catch (e) { toast(e.message, true); }
      });
      $("[data-fl-cancelar]", caixa)?.addEventListener("click", () => desenhar());
      for (const card of $$("[data-conta]", caixa)) {
        const id = card.dataset.conta;
        $("[data-fl-editar]", card)?.addEventListener("click", () => desenhar(id));
        $("[data-fl-abrir-conta]", card)?.addEventListener("click", () => api("flow-contas", { acao: "abrir", id }).then(() => toast("Abrindo o Flow")).catch((e) => toast(e.message, true)));
        $("[data-fl-remover]", card)?.addEventListener("click", async () => {
          if (!confirm("Remover esta conta do estúdio? O histórico de uso continua anotado.")) return;
          try { await api("flow-contas", { acao: "remover", id }); toast("Conta removida"); desenhar(); } catch (e) { toast(e.message, true); }
        });
      }
    }
    await desenhar();
  }

  window.StudioFlow = { episodio, contas };
})();
