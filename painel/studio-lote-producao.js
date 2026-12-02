/* Produção em lote (#/lote-producao): vários temas ou roteiros de uma vez, agora ou a partir de um horário. */
"use strict";

(() => {
  const h = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const SEPARADOR = /^\s*-{3,}\s*$/m;

  // "tema" ou "canal | tema" por linha; roteiros separados por uma linha com ---
  function lerItens(texto, modo, canais) {
    const nomes = new Set(canais.map((c) => c.nome));
    if (modo === "roteiros") {
      return texto.split(SEPARADOR).map((bloco) => bloco.trim()).filter(Boolean).map((bloco) => {
        const [primeira, ...resto] = bloco.split("\n");
        const m = primeira.match(/^\s*canal\s*:\s*([\w-]+)\s*$/i);
        return m && nomes.has(m[1]) ? { canal: m[1], roteiro: resto.join("\n").trim() } : { roteiro: bloco };
      });
    }
    return texto.split("\n").map((l) => l.trim()).filter(Boolean).map((linha) => {
      const partes = linha.split("|").map((x) => x.trim());
      return partes.length > 1 && nomes.has(partes[0]) ? { canal: partes[0], tema: partes.slice(1).join(" | ") } : { tema: linha };
    });
  }

  function paragrafos(t) { return (t || "").split(/\n\s*\n/).filter((b) => b.trim()).length; }

  async function lote(alvo) {
    const [canais, estilos] = await Promise.all([carregarCanais(), StudioUI.estilos().catch(() => [["canal", "Como o canal"]])]);
    const campos = StudioUI.campos(estilos, {});
    alvo.innerHTML = `<div class="os-stack lp">
      <div class="os-internal-heading"><div><h1>Produção em lote</h1>
        <p>Cole vários temas ou roteiros. Cada um vira uma produção na fila, uma depois da outra; se uma falhar, as outras continuam.</p></div>
        <a class="os-button" href="#/videos">Central de produção</a></div>
      <form class="os-sheet form-linhas lp-form" data-lp>
        <div class="grade-2">
          <label>Canal padrão<select name="canal" required>${canais.map((c) => `<option value="${h(c.nome)}">${h(c.titulo || c.nome)}</option>`).join("")}</select></label>
          <label>Duração de cada vídeo (min)<input type="number" name="duracao" min="1" max="60" step="0.5" placeholder="a do canal"></label>
        </div>
        <div class="grade-2">${campos.estilo}</div>
        <div class="grade-2">
          <label>Legendas<select name="legenda">${StudioUI.opcoes([["canal","Como o canal"],["bloco","Em blocos"],["palavra","Palavra destacada"],["discreta","Discretas"],["desligada","Desligadas"]], "canal")}</select></label>
          <label>Vídeo × imagens<select name="imagens_pct"><option value="">Como o canal</option><option value="auto">Automático</option><option value="0">Só vídeo</option><option value="25">25% imagens</option><option value="50">50% imagens</option><option value="75">75% imagens</option><option value="100">Só imagens</option></select></label>
        </div>
        <fieldset class="lp-modo"><legend>O que você vai colar</legend>
          <label class="marcar"><input type="radio" name="modo" value="temas" checked> Temas, um por linha (a IA escreve o roteiro)</label>
          <label class="marcar"><input type="radio" name="modo" value="roteiros"> Roteiros prontos, separados por uma linha com <code>---</code></label>
        </fieldset>
        <label>Lista<textarea name="lista" rows="10" required placeholder="Por que os navios de aço flutuam&#10;estudio-teste | Como os egípcios moviam blocos de pedra&#10;..."></textarea></label>
        <p class="dim lp-dica">Para mudar o canal de um item: <code>canal | tema</code> (temas) ou uma primeira linha <code>canal: nome-do-canal</code> (roteiros).</p>
        <fieldset class="lp-modo"><legend>Quando rodar</legend>
          <label class="marcar"><input type="radio" name="quando" value="agora" checked> Agora (entra na fila)</label>
          <label class="marcar"><input type="radio" name="quando" value="hora"> A partir de <input type="time" name="iniciar_as" value="23:00"> (ex.: à noite, com o computador livre)</label>
        </fieldset>
        <div class="lp-previa" data-lp-previa aria-live="polite"></div>
        <div class="barra-acoes"><button class="os-button primary" type="submit">Criar produções</button></div>
      </form>
      <div data-lp-resultado aria-live="polite"></div>
    </div>`;
    const form = $("[data-lp]", alvo);
    StudioUI.ligarGaleria(form);
    StudioUI.capaCanal(form, form.elements.canal.value);
    form.elements.canal.addEventListener("change", () => StudioUI.capaCanal(form, form.elements.canal.value));
    const previa = $("[data-lp-previa]", alvo);
    const resultado = $("[data-lp-resultado]", alvo);
    const itensAtuais = () => lerItens(form.elements.lista.value, form.elements.modo.value, canais);

    function desenharPrevia() {
      const itens = itensAtuais();
      const padrao = form.elements.canal.value;
      if (!itens.length) { previa.innerHTML = ""; return; }
      const linhas = itens.slice(0, 50).map((it, i) => {
        const titulo = it.tema || (it.roteiro || "").split(/\s+/).slice(0, 12).join(" ");
        const aviso = it.roteiro && paragrafos(it.roteiro) < 3 ? ' <b class="lp-erro">precisa de 3 parágrafos</b>' : "";
        return `<li><span>${i + 1}.</span> ${h(titulo)} <small class="dim">· ${h(it.canal || padrao)}</small>${aviso}</li>`;
      }).join("");
      previa.innerHTML = `<p><b>${itens.length} produção(ões)</b>${itens.length > 50 ? " · o limite é 50 por vez" : ""}</p><ol class="lp-lista">${linhas}</ol>`;
    }
    form.addEventListener("input", desenharPrevia);
    form.addEventListener("change", desenharPrevia);

    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const itens = itensAtuais();
      if (!itens.length) return toast("Cole ao menos um tema ou roteiro", true);
      const v = Object.fromEntries(new FormData(form));
      const comum = { canal: v.canal, estilo: v.estilo, formato: v.formato, legenda: v.legenda };
      if (v.duracao) comum.duracao = Number(v.duracao);
      if (v.imagens_pct) comum.imagens_pct = v.imagens_pct;
      if (v.quando === "hora") comum.iniciar_as = v.iniciar_as;
      const botao = $("button[type=submit]", form);
      botao.disabled = true;
      try {
        const r = await api("produzir-lote", { itens, comum });
        resultado.innerHTML = `<section class="os-sheet"><h2>Resultado</h2>
          ${r.criados.length ? `<p>${r.criados.length} produção(ões) criada(s)${comum.iniciar_as ? ` · começam às ${h(comum.iniciar_as)}` : ""}:</p>
            <ul class="lp-lista">${r.criados.map((c) => `<li><a href="#/producao/${encodeURIComponent(c.episodio)}">${h(c.titulo || c.episodio)}</a></li>`).join("")}</ul>` : ""}
          ${r.erros.length ? `<p class="lp-erro">${r.erros.length} item(ns) com problema:</p>
            <ul class="lp-lista">${r.erros.map((e) => `<li>Item ${e.item}: ${h(e.erro)}</li>`).join("")}</ul>` : ""}</section>`;
        toast(`${r.criados.length} produção(ões) na fila` + (r.erros.length ? ` · ${r.erros.length} com erro` : ""), !r.criados.length);
        if (r.criados.length) { form.elements.lista.value = ""; desenharPrevia(); }
      } catch (e) {
        toast(e.message, true);
      } finally {
        botao.disabled = false;
      }
    });
  }

  window.StudioLoteProducao = { "lote-producao": lote, lerItens };
})();
