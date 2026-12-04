/* Revisar cenas: cada cena com a frase dita e a imagem, antes de exportar. Troca por outra opção do material do
   episódio, gera por IA ou usa uma imagem sua; depois "Aprovar e exportar" segue a produção do render em diante. */
"use strict";

(() => {
  const ORIGEM = { banco: "Banco", ia: "IA", sua: "Sua imagem" };
  const hms = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

  function htmlCena(c, aberta, alts) {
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
        <div class="cn-selos">${selos.join("")}</div>${acoes}${lista}</div>
    </article>`;
  }

  async function montar(caixa, nome, opcoes = {}) {
    const vista = { filtro: "todas", aberta: null, alts: null, ocupado: false };
    let r = null;

    async function carregar() {
      try { r = await api(`cenas/${encodeURIComponent(nome)}`); desenhar(); }
      catch (e) { caixa.innerHTML = `<p class="os-sheet faixa vermelha">${esc(e.message)}</p>`; }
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
        <div class="cn-grade">${cenas.map((c) => htmlCena(c, vista.aberta === c.id, vista.aberta === c.id ? vista.alts : null)).join("") || '<p class="dim">Nenhuma cena pede atenção.</p>'}</div>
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

  window.StudioCenas = { montar };
})();
