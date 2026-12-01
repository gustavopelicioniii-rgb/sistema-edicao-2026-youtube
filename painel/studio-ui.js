"use strict";

const StudioUI = {
  motores: [["algoritmo","Algoritmo local"],["claude-code","Claude Code (plano)"],["claude","Claude (API)"],["openai","GPT (API)"],["codex","Codex (plano)"],["ollama","Ollama local"]],
  opcoes(lista, atual) {
    return lista.map(([id, nome]) => `<option value="${esc(id)}" ${id === atual ? "selected" : ""}>${esc(nome)}</option>`).join("");
  },
  async estilos() {
    const dados = await api("estilos");
    return [["canal","Como o canal"], ...dados.items.filter(x => x.id !== "canal").map(x => [x.id,x.nome])];
  },
  campos(estilos, atual = {}) {
    const sel = (nome, label, lista) => `<label>${label}<select name="${nome}">${this.opcoes(lista, atual[nome])}</select></label>`;
    return {
      estilo: sel("estilo","Estilo do vídeo",estilos) + sel("formato","Formato",[["horizontal","Horizontal"],["vertical","Vertical"],["ambos","Os dois"]]),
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
