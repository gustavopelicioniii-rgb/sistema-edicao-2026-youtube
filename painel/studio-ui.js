"use strict";

const StudioUI = {
  motores: [["algoritmo","Algoritmo local"],["claude-code","Claude Code (plano)"],["claude","Claude (API)"],["openai","GPT (API)"],["codex","Codex (plano)"],["ollama","Ollama local"]],
  opcoes(lista, atual) {
    return lista.map(([id, nome]) => `<option value="${esc(id)}" ${id === atual ? "selected" : ""}>${esc(nome)}</option>`).join("");
  },
  presets: {},
  async estilos() {
    const dados = await api("estilos");
    for (const x of dados.items) {
      this.presets[x.id] = x;
      if (x.descricao) this.descricoesEstilo[x.id] = x.descricao;
    }
    return [["canal","Como o canal"], ...dados.items.filter(x => x.id !== "canal").map(x => [x.id,x.nome])];
  },
  descricoesEstilo: {
    "canal": "Segue o jeito que o canal aprendeu dos vídeos de referência.",
    "documentario-vox": "Colagem editorial, datas e comparações em tela.",
    "documentario-arquivo": "Acervo, legendas de identificação e linhas do tempo.",
    "explicador-visual": "Diagramas e gráficos para explicar um conceito.",
    "montagem-propria": "Edição a partir dos seus próprios arquivos."
  },
  // Galeria de estilos: um cartão com imagem por estilo; o <select name="estilo"> fica escondido e guarda o valor
  galeriaEstilos(estilos, atual) {
    const escolhido = atual || estilos[0]?.[0];
    return `<div class="os-estilos" data-galeria-estilos role="radiogroup" aria-label="Estilo do vídeo">
      <p class="os-estilos-titulo">Estilo do vídeo <small>passe o mouse para ver o movimento</small></p>
      <div class="os-estilos-grade">${estilos.map(([id, nome]) => `
        <button type="button" class="os-estilo-op" role="radio" aria-checked="${id === escolhido}" tabindex="${id === escolhido ? 0 : -1}" data-estilo="${esc(id)}">
          <span class="os-estilo-img" data-inicial="${esc(nome.slice(0, 1))}"><img src="${id === "canal" ? "" : `/estatico/estilo-${esc(id)}.jpg`}" alt="" loading="lazy" onerror="this.remove()"></span>
          <span class="os-estilo-txt"><b>${esc(nome)}</b><small>${esc(this.descricoesEstilo[id] || "")}</small></span>
          <span class="os-estilo-check" aria-hidden="true">✓</span>
        </button>`).join("")}</div></div>
      <select name="estilo" hidden aria-hidden="true" tabindex="-1">${this.opcoes(estilos, escolhido)}</select>`;
  },
  ligarGaleria(form) {
    const galeria = form.querySelector("[data-galeria-estilos]");
    const sel = form.elements.estilo;
    if (!galeria || !sel) return () => {};
    const ops = [...galeria.querySelectorAll("[data-estilo]")];
    const marcar = () => {
      for (const b of ops) { const sim = b.dataset.estilo === sel.value; b.setAttribute("aria-checked", sim); b.tabIndex = sim ? 0 : -1; }
      galeria.dataset.formato = form.elements.formato?.value === "vertical" ? "vertical" : "horizontal";
    };
    const escolher = (b) => { if (sel.value !== b.dataset.estilo) { sel.value = b.dataset.estilo; sel.dispatchEvent(new Event("change", { bubbles: true })); } marcar(); };
    ops.forEach((b, i) => {
      b.addEventListener("click", () => escolher(b));
      b.addEventListener("keydown", (ev) => {
        const passo = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[ev.key];
        if (!passo) return;
        ev.preventDefault();
        const prox = ops[(i + passo + ops.length) % ops.length];
        prox.focus(); escolher(prox);
      });
    });
    sel.addEventListener("change", marcar);
    form.elements.formato?.addEventListener("change", marcar);
    marcar();
    return marcar;
  },
  // A capa do canal ilustra o cartão "Como o canal"
  capaCanal(form, nome) {
    const caixa = form.querySelector('[data-estilo="canal"] .os-estilo-img');
    if (!caixa) return;
    caixa.querySelector("img")?.remove();
    if (!nome) return;
    const img = new Image();
    img.alt = ""; img.onerror = () => img.remove();
    img.src = `/estatico/canal-${encodeURIComponent(nome)}-capa.jpg`;
    caixa.append(img);
  },
  campos(estilos, atual = {}) {
    const sel = (nome, label, lista) => `<label>${label}<select name="${nome}">${this.opcoes(lista, atual[nome])}</select></label>`;
    return {
      estilo: sel("formato","Formato",[["horizontal","Horizontal"],["vertical","Vertical"],["ambos","Os dois"]]) + this.galeriaEstilos(estilos, atual.estilo),
      motor: sel("motor","Motor de edição",this.motores) + sel("legenda","Legendas",[["canal","Como o canal"],["bloco","Em blocos"],["palavra","Palavra destacada"],["discreta","Discretas"],["desligada","Desligadas"]]) +
        `<label>Limite de chamadas do diretor<input type="number" name="teto_chamadas" min="0" step="1" required value="${esc(atual.teto_chamadas ?? 0)}"></label>
         <label><input type="checkbox" name="revisor"> Revisar quadros do vídeo após a exportação</label>
         <label><input type="checkbox" name="autorizar_ia" ${atual.autorizar_ia === true ? "checked" : ""}> Autorizo o uso de IA até esse limite</label>`
    };
  },
  valores(form) {
    const e = form.elements;
    return {estilo:e.estilo.value, formato:e.formato.value, motor:e.motor.value, legenda:e.legenda.value,
      teto_chamadas:Number(e.teto_chamadas.value), autorizar_ia:e.autorizar_ia.checked, revisor:e.revisor.checked};
  },
  abas(nomes) {
    return `<nav class="os-section-tabs" aria-label="Seções">${nomes.map((nome,i) =>
      `<button type="button" data-secao="${i}" aria-pressed="${i===0}">${esc(nome)}</button>`).join("")}</nav>`;
  },
  // Abas em dois níveis: grupos (Assistir, Cenas, …) e, quando o grupo tem mais de uma, as sub-abas
  abasAgrupadas(nomes, grupos) {
    return `<nav class="os-abas" aria-label="Seções do vídeo">
      <div class="os-abas-grupos">${grupos.map(([nome, itens], g) =>
        `<button type="button" data-grupo="${g}" data-alvo="${itens[0]}" aria-pressed="false">${esc(nome)}</button>`).join("")}</div>
      <div class="os-abas-sub">${grupos.map(([, itens], g) => itens.length < 2 ? "" : itens.map((i) =>
        `<button type="button" data-secao="${i}" data-do-grupo="${g}" aria-pressed="false" hidden>${esc(nomes[i])}</button>`).join("")).join("")}</div>
    </nav>`;
  },
  ligarAbasAgrupadas(root, grupos, abrir = () => {}, inicial = 0) {
    const nav = root.querySelector(".os-abas");
    function ativar(i) {
      const g = grupos.findIndex(([, itens]) => itens.includes(i));
      $$("[data-grupo]", nav).forEach((b) => b.setAttribute("aria-pressed", String(Number(b.dataset.grupo) === g)));
      $$("[data-secao]", nav).forEach((b) => {
        b.hidden = Number(b.dataset.doGrupo) !== g;
        b.setAttribute("aria-pressed", String(Number(b.dataset.secao) === i));
      });
      nav.querySelector(".os-abas-sub").hidden = grupos[g][1].length < 2;
      $$("[data-pagina]", root).forEach((p) => { p.hidden = Number(p.dataset.pagina) !== i; });
      abrir(i);
    }
    $$("[data-grupo]", nav).forEach((b) => b.onclick = () => ativar(Number(b.dataset.alvo)));
    $$("[data-secao]", nav).forEach((b) => b.onclick = () => ativar(Number(b.dataset.secao)));
    ativar(inicial);
    return ativar;
  },
  ligarAbas(root, abrir = () => {}) {
    const botoes = $$("[data-secao]",root);
    function ativar(i) {
      botoes.forEach((b,k) => b.setAttribute("aria-pressed",String(k===i)));
      $$("[data-pagina]",root).forEach(p => {p.hidden = Number(p.dataset.pagina)!==i;});
      abrir(i);
    }
    botoes.forEach((b,i) => b.onclick = () => ativar(i));
    ativar(0);
    return ativar;
  },
  async excluirVideo(botao, nome, titulo, concluir) {
    if (!confirm(`Excluir “${titulo || nome}”? O episódio e os arquivos serão movidos para a lixeira local.`)) return;
    botao.disabled = true;
    try {
      await api(`episodio/${encodeURIComponent(nome)}/excluir`, {});
      toast("Vídeo movido para a lixeira");
      await concluir();
    } catch (erro) {
      toast(erro.message, true);
    } finally {
      botao.disabled = false;
    }
  },
  async arquivo(rota, file) {
    const r = await fetch("/api/"+rota,{method:"POST",headers:{"X-FV-Token":TOKEN,"Content-Type":file.type || "application/octet-stream"},body:file});
    const dados = await r.json();
    if (!r.ok) throw new Error(dados.erro || "Falha ao importar o arquivo.");
    return dados;
  }
};
