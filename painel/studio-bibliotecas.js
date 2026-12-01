"use strict";
async function telaBibliotecas(alvo) {
  const cfg = await carregarConfig(true);
  const libs = cfg.bibliotecas;
  const tipo = { video: "vídeos", musica: "músicas", efeito: "efeitos" };
  alvo.innerHTML = `<div class="entrada">
    <div class="cabeca"><div><p class="sobretitulo">Material</p><h1>Bibliotecas</h1>
      <p class="sub">Gerencie os vídeos, músicas e efeitos guardados no computador.</p></div></div>
    ${StudioUI.abas(["Acervo","Trilhas","Efeitos e habilidades"])}
    <section data-pagina="1" class="os-sheet" hidden><div data-studio-trilhas></div></section>
    <section data-pagina="2" class="os-stack" hidden><div data-studio-habilidades></div></section>
    <div class="grade-2" data-pagina="0">
      <div class="pilha">
        <div class="caixa"><h3>No disco</h3>${libs.length ? `<table><thead><tr><th>Tipo</th><th>Pasta</th><th>Arquivos</th><th>Licença</th></tr></thead><tbody>${libs.map((l) => `
          <tr><td>${tipo[l.tipo] || l.tipo}</td><td class="mono" style="font-size:12.5px">${esc(l.pasta)}</td><td>${l.arquivos} · ${num(l.mb)} MB</td>
          <td>${esc(l.origem)}: ${esc(l.licenca)}${l.uso_comercial ? "" : ' <b style="color:var(--ambar)">· sem uso comercial</b>'}</td></tr>`).join("")}</tbody></table>`
          : '<p class="dim" style="margin:0">Vazias. Importe arquivos ao lado.</p>'}</div>
        <div class="caixa"><h3>Mixkit, do jeito permitido</h3>
          <p style="margin:0 0 10px">A Mixkit não tem API e os termos dela proíbem robôs, download em massa e raspagem. O caminho certo é você escolher e baixar no site; o estúdio organiza, registra a licença e usa nos vídeos.</p>
          <ol class="avisos" style="margin-bottom:14px"><li>Baixe os vídeos e músicas que quiser em mixkit.co (ficam em Downloads com nome <span class="mono">mixkit-…</span>).</li>
            <li>Importe a pasta aqui ao lado. Itens com selo <i>Restricted License</i>: marque “licença restrita”.</li>
            <li>Clique em “Indexar acervo” (só os novos são processados).</li></ol>
          <a class="botao pequeno" href="https://mixkit.co/free-stock-video/" target="_blank" rel="noopener noreferrer">Abrir mixkit.co ↗</a></div>
      </div>
      <form class="caixa form-linhas" id="form-importar">
        <h2>Importar arquivos</h2>
        <label>Pasta com os arquivos baixados<input id="i-pasta" value="${esc(cfg.downloads || "")}"></label>
        <label>Origem<select id="i-origem"><option value="mixkit">Mixkit · só arquivos mixkit-*</option><option value="proprio">Meus vídeos/músicas · pasta só com eles</option></select></label>
        <label class="marcar"><input type="checkbox" id="i-restrito"> licença restrita (sem uso comercial)</label>
        <label class="marcar"><input type="checkbox" id="i-mover"> mover em vez de copiar</label>
        <div class="barra-acoes"><button class="botao" type="submit">Importar</button><button class="botao" type="button" id="b-indexar">Indexar acervo</button></div>
      </form>
    </div>
  </div>`;
  $("#form-importar").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const origem = $("#i-origem").value;
    try {
      await api("acervo/importar", { pasta: $("#i-pasta").value, origem, restrito: $("#i-restrito").checked,
        mover: $("#i-mover").checked, todos: origem === "proprio" });
      toast("Importando… acompanhe na fila");
    } catch (e) { toast(e.message, true); }
  });
  $("#b-indexar").addEventListener("click", () => api("acervo/indexar", {}).then(() => toast("Indexando o acervo…")).catch((e) => toast(e.message, true)));
  StudioUI.ligarAbas(alvo);
  window.StudioTrilhas?.biblioteca($("[data-studio-trilhas]", alvo));
  const habilidades=$("[data-studio-habilidades]",alvo);
  window.StudioHabilidades?.montar(habilidades).catch(e=>{habilidades.textContent=e.message;});
}

