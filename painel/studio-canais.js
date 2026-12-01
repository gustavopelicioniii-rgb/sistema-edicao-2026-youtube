"use strict";
function amostras(i) {
  return `<div class="amostras">${[i.cor_primaria, i.cor_secundaria, i.cor_fundo]
    .map((c) => `<span style="background:${esc(c)}"><em>${esc(c)}</em></span>`).join("")}</div>`;
}

function cartaoCanal(c, comIdeias) {
  const r = c.ritmo, i = c.identidade;
  const v = (r.variacao && r.variacao.length ? r.variacao : [1]);
  const barras = [...v, ...v].slice(0, 16).map((x, k) =>
    `<i style="height:${Math.max(10, Math.min(100, (x / 1.8) * 100))}%;animation-delay:${k * 25}ms"></i>`).join("");
  const movs = (c.movimentos || []).filter((m) => m !== "nenhum").length;
  const ideias = comIdeias && c.estudio.ideias.length
    ? `<h3>Ideias do canal · clique para usar</h3><div class="ideias">${c.estudio.ideias.slice(0, 8)
      .map((t) => `<button type="button" class="ideia">${esc(t)}</button>`).join("")}</div>` : "";
  return `<div class="caixa canal-cartao">
    <h3>Estilo do canal ${c.aprendido ? '<span class="selo-aprendido">· aprendido de referências</span>' : ""}</h3>
    <div class="nome">${esc(c.nome)}</div>
    <p class="nicho">${esc(c.estudio.nicho || c.comentario || "")}</p>
    ${amostras(i)}
    <div class="ritmo" title="Ritmo dos cortes (variação da duração dos takes)">${barras}</div>
    <div class="medidas">
      <div class="medida"><b>${num(r.take_medio_s)}s</b><span>take médio</span></div>
      <div class="medida"><b>${num(c.estudio.palavras_por_minuto)}</b><span>palavras/min</span></div>
      <div class="medida"><b>${num(c.estudio.duracao_alvo_min)}′</b><span>duração alvo</span></div>
      <div class="medida"><b>${esc((c.idioma || "").toUpperCase())}</b><span>idioma</span></div>
      <div class="medida"><b>${esc(i.estilo === "sobrio" ? "sóbrio" : i.estilo)}</b><span>estilo</span></div>
      <div class="medida"><b>${movs}</b><span>movimentos</span></div>
    </div>
    ${c.estudio.tom ? `<p class="dim" style="margin:0 0 16px;font-size:13.5px">Tom: ${esc(c.estudio.tom)}</p>` : ""}
    ${ideias}
  </div>`;
}

function md(texto) {
  const inline = (s) => esc(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\[([^\]]+)\]\((https?:[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
  let html = "", lista = false, tabela = [];
  const fecharLista = () => { if (lista) { html += "</ul>"; lista = false; } };
  const fecharTabela = () => {
    if (!tabela.length) return;
    const cels = (l) => l.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
    const [cab, , ...corpo] = tabela;
    html += `<table><thead><tr>${cels(cab).map((c) => `<th>${inline(c)}</th>`).join("")}</tr></thead><tbody>${corpo
      .map((l) => `<tr>${cels(l).map((c) => `<td>${inline(c)}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
    tabela = [];
  };
  for (const l of texto.split(/\r?\n/)) {
    if (/^\s*\|/.test(l)) { fecharLista(); tabela.push(l); continue; }
    fecharTabela();
    let m;
    if ((m = l.match(/^(#{1,3})\s+(.*)/))) { fecharLista(); html += `<h${m[1].length}>${inline(m[2])}</h${m[1].length}>`; }
    else if ((m = l.match(/^\s*-\s+(.*)/))) { if (!lista) { html += "<ul>"; lista = true; } html += `<li>${inline(m[1])}</li>`; }
    else if (l.trim()) { fecharLista(); html += `<p>${inline(l)}</p>`; }
    else fecharLista();
  }
  fecharLista();
  fecharTabela();
  return html;
}

function miniCanal(c, ativo) {
  return `<button type="button" class="canal-mini ${ativo ? "ativo" : ""}" data-canal="${esc(c.nome)}">
    ${c.aprendido ? '<span class="selo-aprendido">APRENDIDO</span>' : '<span class="selo-aprendido" style="color:var(--texto-3)">MANUAL</span>'}
    <div class="nome">${esc(c.nome)}</div>
    <p>${esc(c.estudio.nicho || c.comentario || "")}</p>
    ${amostras(c.identidade)}
    <div class="meta">${esc((c.idioma || "").toUpperCase())} · take ${num(c.ritmo.take_medio_s)} s · ${num(c.estudio.palavras_por_minuto)} ppm · ${esc(c.formato)}</div>
  </button>`;
}

async function telaCanais(alvo, selecionado = "") {
  const [canais, extrasIni] = await Promise.all([carregarCanais(true), api("studio/canais").catch(() => ({items:[]}))]);
  let extras = extrasIni;
  alvo.innerHTML = `<div class="entrada">
    <div class="cabeca"><div><h1>Meus canais</h1>
      <p class="sub">Cada canal guarda o estilo medido nos vídeos de referência: ritmo de cortes, cores, movimento, velocidade da fala e o guia do roteiro.</p></div></div>
    <div class="grade-2">
      <div class="pilha"><div class="grade-canais">${canais.map((c) => miniCanal(c, false)).join("")}</div><div id="relatorio"></div></div>
      <form class="caixa form-linhas" id="form-canal">
        <h2>Aprender um estilo</h2>
        <p class="dim" style="margin:-8px 0 0;font-size:13.5px">Cole de 1 a 5 vídeos que representam o canal que você quer criar. O estúdio mede o estilo; nada desses vídeos entra nos seus.</p>
        <label>Nome do canal<input id="c-nome" required placeholder="ex.: curiosidades-engenharia"></label>
        <label>Vídeos de referência · um por linha<textarea id="c-refs" required placeholder="https://www.youtube.com/watch?v=..."></textarea></label>
        <label>Nicho<input id="c-nicho" placeholder="ex.: curiosidades de engenharia"></label>
        <label>Público<input id="c-publico" placeholder="opcional"></label>
        <div class="linha-opcoes">
          <label>Idioma do canal<select id="c-idioma"><option value="pt">Português</option><option value="es">Espanhol</option><option value="en">Inglês</option></select></label>
          <label>Minutos analisados<input id="c-min" type="number" min="1" max="60" value="8"></label>
        </div>
        <label class="marcar"><input type="checkbox" id="c-forcar"> substituir se o canal já existir</label>
        <div><button class="botao-rec" type="submit" style="font-size:18px">Aprender</button></div>
      </form>
    </div>
  </div>`;
  const mostrar = async (nome) => {
    $$(".canal-mini").forEach((b) => b.classList.toggle("ativo", b.dataset.canal === nome));
    const c = canais.find((x) => x.nome === nome);
    const r = c.relatorio ? await api(`canal/${encodeURIComponent(nome)}/relatorio`) : { markdown: "" };
    const extra = extras.items?.find(x=> (x.perfil || x.id) === nome) || {};
    const campos = [["nome","Nome de exibição"],["capa_url","URL da capa"],["avatar_url","URL do avatar"],["youtube_id","ID do YouTube"]];
    const titulo = extra.nome || nome, agora = Date.now();
    const visual = `<div class="caixa os-visual" style="margin-top:12px"><h2>Capa e avatar</h2>
        <div class="os-visual-prev" style="${extra.capa_url ? `background-image:url('${esc(extra.capa_url)}?t=${agora}')` : ""}">
          <span class="os-visual-shade"></span>${extra.capa_url ? "" : '<span class="os-visual-vazio">sem capa</span>'}
          <div class="os-visual-main"><div class="os-avatar">${extra.avatar_url ? `<img src="${esc(extra.avatar_url)}?t=${agora}" alt="">` : esc(titulo.slice(0, 1).toUpperCase())}</div><b>${esc(titulo)}</b></div>
        </div>
        <div class="barra-acoes" style="margin-top:12px">
          <label class="botao">Enviar capa<input type="file" accept="image/*" data-img="capa" hidden></label>
          <label class="botao">Enviar avatar<input type="file" accept="image/*" data-img="avatar" hidden></label>
          <button class="botao" type="button" id="b-visual-auto">Gerar automático</button>
          ${extra.capa_url || extra.avatar_url ? '<button class="botao perigo pequeno" type="button" id="b-visual-limpar">Remover</button>' : ""}
        </div>
        <p class="dim" style="font-size:12.5px;margin:10px 0 0">A capa é recortada em 1280×440 (o formato do cartão) e o avatar em 256×256. O automático usa o melhor quadro sem texto dos vídeos deste canal e um monograma com as iniciais na cor do canal.</p></div>`;
    const mist = window.StudioMistura ? `<div class="caixa sp-tela" style="margin-top:12px"><h2>Vídeo × imagens</h2>
        ${StudioMistura.formMistura(c.mistura || {}, false, estado.config || null, "Salvar no canal")}
        <p class="dim" style="font-size:12.5px;margin:10px 0 0">Vale para os próximos vídeos deste canal. Na aba Mídia de cada vídeo dá para mudar só nele.</p></div>` : "";
    $("#relatorio").innerHTML = cartaoCanal(c, false) + visual + mist
      + '<div data-studio-trilha-canal></div>'
      + `<form class="caixa form-linhas" id="os-perfil" style="margin-top:12px"><h2>Dados do canal</h2>
          ${campos.map(([key,label])=>`<label>${label}<input name="${key}" value="${esc(extra[key] || "")}"></label>`).join("")}
          <label class="marcar"><input type="checkbox" name="ativo" ${extra.ativo===false?"":"checked"}> Canal ativo</label>
          <button class="os-button primary" type="submit">Salvar canal</button></form>`
      + (r.markdown ? `<div class="caixa relatorio" style="margin-top:20px">${md(r.markdown)}</div>`
        : `<div class="caixa" style="margin-top:20px"><p class="dim" style="margin:0">Canal configurado à mão (sem relatório de estilo).</p></div>`);
    const fMist = $("#relatorio [data-sp-mistura]");
    if (fMist) StudioMistura.ligarMistura(fMist, async (v) => {
      const r = await api(`canal/${encodeURIComponent(nome)}/mistura`, v);
      c.mistura = r.mistura;
      toast(r.mistura.imagens_pct == null ? "Mistura automática salva no canal" : `Canal: ${r.mistura.imagens_pct}% imagens salvo`);
    }, { canal: nome });
    window.StudioTrilhas?.canal($("[data-studio-trilha-canal]"), nome);
    const recarregarVisual = async (msg) => {
      extras = await api("studio/canais").catch(() => extras);
      toast(msg);
      await mostrar(nome);
    };
    $$("#relatorio [data-img]").forEach((inp) => inp.addEventListener("change", async () => {
      const arq = inp.files[0];
      if (!arq) return;
      try {
        const r = await fetch(`/api/canal/${encodeURIComponent(nome)}/${inp.dataset.img}`, {
          method: "POST", headers: { "X-FV-Token": TOKEN, "Content-Type": arq.type || "image/jpeg" }, body: arq });
        const d = await r.json().catch(() => ({}));
        if (!r.ok) throw new Error(d.erro || "Falha ao enviar a imagem.");
        await recarregarVisual(inp.dataset.img === "capa" ? "Capa atualizada" : "Avatar atualizado");
      } catch (err) { toast(err.message, true); }
    }));
    $("#b-visual-auto")?.addEventListener("click", async (e) => {
      const b = e.currentTarget;
      b.disabled = true;
      try {
        await api(`canal/${encodeURIComponent(nome)}/visual-auto`, { nome: titulo });
        await recarregarVisual("Capa e avatar gerados");
      } catch (err) { toast(err.message, true); b.disabled = false; }
    });
    $("#b-visual-limpar")?.addEventListener("click", async () => {
      if (!confirm("Remover a capa e o avatar deste canal?")) return;
      try {
        for (const tipo of ["capa", "avatar"]) await api(`canal/${encodeURIComponent(nome)}/visual-remover`, { tipo });
        await recarregarVisual("Capa e avatar removidos");
      } catch (err) { toast(err.message, true); }
    });
    $("#os-perfil")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const dados = Object.fromEntries(new FormData(e.currentTarget));
      dados.ativo = e.currentTarget.elements.ativo.checked;
      try {
        await api("studio/canais", { acao:"salvar", perfil:nome, ...dados });
        toast("Canal salvo");
      } catch (err) { toast(err.message, true); }
    });
  };
  $$(".canal-mini").forEach((b) => b.addEventListener("click", () => mostrar(b.dataset.canal)));
  if (canais.length) mostrar(canais.some(c => c.nome === selecionado) ? selecionado : canais[0].nome).catch(e=>toast(e.message,true));
  $("#form-canal").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    try {
      await api("canal", {
        nome: $("#c-nome").value, referencias: $("#c-refs").value.split(/\s+/).filter(Boolean),
        nicho: $("#c-nicho").value, publico: $("#c-publico").value, idioma: $("#c-idioma").value,
        minutos: Number($("#c-min").value) || 8, forcar: $("#c-forcar").checked,
      });
      toast("Aprendendo o estilo… acompanhe na fila");
    } catch (e) { toast(e.message, true); }
  });
}

