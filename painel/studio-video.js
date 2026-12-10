"use strict";
const emAndamento = (d) => d.trabalho && ["rodando", "na_fila"].includes(d.trabalho.status);
const sessoesVideo = new WeakMap();

function htmlRevisaoAbertura() {
  return `<section class="os-abertura" data-abertura aria-labelledby="abertura-titulo" hidden>
    <h2 id="abertura-titulo">Revisão antes da exportação</h2>
    <p class="os-abertura-status" data-abertura-status role="status" tabindex="-1"></p>
    <form class="os-abertura-corpo" data-abertura-form>
      <div class="os-abertura-previa" data-abertura-previa hidden>
        <h3>Prévia da abertura <span data-abertura-duracao></span></h3>
        <video controls playsinline preload="metadata" aria-label="Prévia da abertura"></video>
        <details data-abertura-gancho hidden><summary>Texto do gancho</summary><p></p></details>
      </div>
      <div class="os-abertura-opcoes" data-abertura-opcoes></div>
      <button class="os-button" type="submit" data-abertura-acao aria-describedby="abertura-ajuda" hidden></button>
    </form>
    <p id="abertura-ajuda" class="os-abertura-ajuda"></p>
    <p class="os-abertura-erro" data-abertura-erro role="alert"></p>
  </section>`;
}

function montarRevisaoAbertura(raiz, nome, aberta, aoAtualizar = () => {}) {
  const painel = $("[data-abertura]", raiz);
  const status = $("[data-abertura-status]", painel);
  const previa = $("[data-abertura-previa]", painel);
  const player = $("video", previa);
  const gancho = $("[data-abertura-gancho]", previa);
  const form = $("[data-abertura-form]", painel);
  const opcoes = $("[data-abertura-opcoes]", form);
  const botao = $("[data-abertura-acao]", form);
  const ajuda = $("#abertura-ajuda", painel);
  const erro = $("[data-abertura-erro]", painel);
  const rota = `abertura/${encodeURIComponent(nome)}`;
  let pacote, trabalho, acao, versaoExibida, assinatura;
  let buscando = false, enviando = false, falhaConsulta = false, rodada = 0;

  const definirTexto = (el, texto) => { if (el.textContent !== texto) el.textContent = texto; };
  const escolha = () => Object.fromEntries(new FormData(form));
  const bloqueiaRetomada = () => pacote?.ativa && pacote.estado !== "aprovada"
    && (pacote.preparacao_disponivel || pacote.estado === "pronta");

  function desenhar() {
    const retomar = $("#form-retomar", raiz);
    if (retomar) retomar.hidden = !!bloqueiaRetomada();
    painel.hidden = pacote?.ativa !== true;
    aoAtualizar(pacote);
    if (painel.hidden) return;

    const {estado: fase, versao, titulos, capas, video, duracao_s, preparacao_disponivel} = pacote;
    const pronto = fase === "pronta" && versao && video && titulos.length && capas.length;
    const aprovado = fase === "aprovada";
    const ocupado = emAndamento({trabalho});
    const foco = document.activeElement;
    const focoNasOpcoes = opcoes.contains(foco);
    const fonte = pronto || aprovado ? video : null;
    if (player.getAttribute("src") !== fonte) {
      if (fonte) player.setAttribute("src", fonte);
      else { player.removeAttribute("src"); player.load(); }
    }
    previa.hidden = !fonte;
    definirTexto($("[data-abertura-duracao]", previa), duracao_s == null ? "" : `· ${fmtDur(duracao_s)}`);
    gancho.hidden = !pacote.gancho;
    definirTexto($("p", gancho), pacote.gancho || "");

    const chave = JSON.stringify([fase, versao, fonte, titulos, capas, pacote.escolha]);
    if (assinatura !== chave) {
      const anterior = versao === versaoExibida ? escolha() : {};
      const capa = capas.find(c => c.id === pacote.escolha?.capa);
      opcoes.innerHTML = pronto ? `
        <fieldset><legend>Escolha um título</legend><div class="os-abertura-titulos">
          ${titulos.map(t => `<label><input type="radio" name="titulo" required value="${esc(t)}" ${t === anterior.titulo ? "checked" : ""}><span>${esc(t)}</span></label>`).join("")}
        </div></fieldset>
        <fieldset><legend>Escolha uma capa</legend><div class="os-abertura-capas">
          ${capas.map((c, i) => `<label><img src="${esc(c.url)}" alt="" width="160" height="90">
            <span><input type="radio" name="capa" required value="${esc(c.id)}" ${c.id === anterior.capa ? "checked" : ""}> Capa ${i + 1}</span></label>`).join("")}
        </div></fieldset>` : aprovado && pacote.escolha ? `
          <div class="os-abertura-escolhida"><h3>Escolha aprovada</h3><p>${esc(pacote.escolha.titulo)}</p>
            ${capa ? `<img src="${esc(capa.url)}" alt="Capa aprovada" width="160" height="90">` : ""}</div>` : "";
      assinatura = chave;
      versaoExibida = versao;
    }

    let mensagem;
    if (aprovado) {
      mensagem = trabalho?.status === "na_fila" ? "Abertura aprovada. Exportação na fila."
        : trabalho?.status === "rodando" ? "Abertura aprovada. Exportação em andamento."
        : trabalho?.status === "erro" ? "Abertura aprovada. A exportação parou com erro."
        : trabalho?.status === "cancelado" ? "Abertura aprovada. Exportação cancelada."
        : "Abertura aprovada.";
    } else if (fase === "desatualizada") {
      mensagem = ocupado ? "A montagem mudou. Atualizando a prévia…" : "A montagem mudou. Prepare uma nova prévia para aprovar.";
    } else if (pronto) {
      mensagem = ocupado ? "Prévia disponível. Aguarde a tarefa do episódio terminar para aprovar." : "Prévia pronta para aprovação.";
    } else if (ocupado) {
      mensagem = trabalho.status === "na_fila" ? "Preparação na fila." : "Preparando a abertura, os títulos e as capas…";
    } else {
      mensagem = preparacao_disponivel ? "A prévia ainda não está disponível." : "A prévia fica disponível depois da montagem.";
    }
    definirTexto(status, mensagem);
    acao = pronto ? "aprovar" : !aprovado && preparacao_disponivel ? "preparar" : null;
    botao.hidden = !acao;
    botao.classList.toggle("primary", acao === "aprovar");
    definirTexto(botao, enviando ? "Enviando…" : acao === "aprovar" ? "Aprovar e exportar" : "Preparar prévia");
    botao.setAttribute("aria-disabled", String(!!(ocupado || enviando || falhaConsulta)));
    definirTexto(ajuda, falhaConsulta ? "Não foi possível atualizar a revisão. Tentando novamente…"
      : acao === "aprovar" && !ocupado ? "Selecione um título e uma capa para liberar a exportação." : "");

    if (focoNasOpcoes && !foco.isConnected) {
      const equivalente = $$("input", opcoes).find(i => i.name === foco.name && i.value === foco.value);
      (equivalente || status).focus({preventScroll: true});
    } else if ((foco === botao && botao.hidden) || (previa.contains(foco) && previa.hidden)) {
      status.focus({preventScroll: true});
    }
  }

  async function atualizar(novoTrabalho) {
    if (!aberta()) return;
    trabalho = novoTrabalho;
    desenhar();
    if (buscando || enviando) return;
    buscando = true;
    const consulta = rodada;
    try {
      const atual = await api(rota);
      if (!aberta() || consulta !== rodada) return;
      pacote = atual;
      falhaConsulta = false;
    } catch {
      if (consulta === rodada) falhaConsulta = true;
    } finally {
      buscando = false;
      if (aberta() && consulta === rodada) desenhar();
    }
  }

  botao.addEventListener("click", (ev) => {
    if (botao.getAttribute("aria-disabled") === "true") ev.preventDefault();
  });
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    if (!aberta() || !acao || enviando || falhaConsulta || emAndamento({trabalho})) return;
    const dados = acao === "aprovar" ? {acao, versao: pacote.versao, ...escolha()} : {acao};
    if (acao === "aprovar" && (!dados.titulo || !dados.capa)) return;
    enviando = true;
    rodada++;
    erro.textContent = "";
    desenhar();
    try {
      const resposta = await api(rota, dados);
      if (!aberta()) return;
      if (dados.acao === "aprovar") pacote = resposta;
      if (resposta.trabalho) trabalho = resposta.trabalho;
    } catch (e) {
      if (!aberta()) return;
      erro.textContent = e.message;
      falhaConsulta = true;
    } finally {
      enviando = false;
      if (aberta()) desenhar();
    }
  });
  return {atualizar, bloqueiaRetomada};
}

function etapasProducao(d, revisao) {
  const t = d.trabalho;
  const passos = ETAPAS.map(([id, nome]) => {
    const etapa = d.etapas?.[id];
    let estadoEtapa = etapa?.status === "ok" ? "feito" : etapa?.status === "erro" ? "erro" : "pendente";
    if (t?.etapa === id) {
      if (t.status === "rodando") estadoEtapa = "rodando";
      else if (t.status === "erro") estadoEtapa = "erro";
      else if (["cancelado", "interrompido"].includes(t.status) && estadoEtapa !== "feito") estadoEtapa = "interrompido";
    }
    return {id, nome, estado: estadoEtapa, segundos: etapa?.segundos};
  });
  if (revisao?.ativa) {
    const estado = revisao.estado === "aprovada" ? "feito"
      : revisao.estado === "pronta" ? "revisao" : "pendente";
    passos.splice(passos.findIndex(p => p.id === "render"), 0, {id: "revisao", nome: "Revisão da abertura", estado});
  }
  return passos;
}

const rotulosProgressoVideo = {
  feito: "Concluída", erro: "Erro", rodando: "Em andamento", pendente: "Pendente",
  revisao: "Aguardando aprovação", interrompido: "Interrompida"
};

function htmlProgressoVideo(d, revisao) {
  const passos = etapasProducao(d, revisao);
  const atual = passos.find(p => p.estado === "rodando") || passos.find(p => p.estado === "revisao");
  const t = d.trabalho;
  const pronto = passos.filter(p => p.estado === "feito").length;
  const progresso = atual?.estado === "rodando" ? t.progresso : null;
  const comMedida = progresso?.total > 0 && Number.isFinite(progresso.atual);
  const pct = comMedida ? Math.max(0, Math.min(100, Math.round(100 * progresso.atual / progresso.total))) : null;
  const estadoGeral = atual ? `${atual.nome} · ${rotulosProgressoVideo[atual.estado]}`
    : ({na_fila: "Na fila", rodando: "Iniciando produção", erro: "Produção com erro", cancelado: "Produção cancelada",
      interrompido: "Produção interrompida", ok: pronto === passos.length ? "Produção concluída" : "Execução concluída"})[t?.status]
      || (d.arquivos?.video ? "Vídeo disponível" : "Produção ainda não iniciada");
  const concluida = pronto === passos.length && !atual && !["rodando", "na_fila"].includes(t?.status);
  const corpo = `<header class="os-video-progress-head">
      <h2 id="video-progress-title">Progresso da produção</h2>
      <p>${pronto} de ${passos.length} etapas concluídas</p>
    </header>
    <div class="os-video-progress-current" role="status"><strong>${esc(estadoGeral)}</strong>
      ${pct == null ? "" : `<span>${pct}% nesta etapa</span><progress aria-label="Progresso de ${esc(atual.nome)}" value="${pct}" max="100"></progress>`}
      ${progresso?.msg ? `<small>${esc(progresso.msg)}</small>` : ""}
    </div>
    <ol class="os-video-progress-steps">${passos.map((p, i) => `<li data-estado="${p.estado}" ${p === atual ? 'aria-current="step"' : ""}>
      <span class="os-step-number" aria-hidden="true">${String(i + 1).padStart(2, "0")}</span>
      <div><strong>${esc(p.nome)}</strong><small>${rotulosProgressoVideo[p.estado]}${p.estado === "feito" && p.segundos != null ? ` · ${fmtSeg(p.segundos)}` : ""}</small></div>
    </li>`).join("")}</ol>`;
  if (!concluida) return corpo;
  const total = passos.reduce((s, p) => s + (p.segundos || 0), 0);
  return `<details class="os-progresso-recolhido"><summary><span class="os-ok" aria-hidden="true">✓</span>
      <b>Produção concluída</b><span>${pronto} de ${passos.length} etapas${total ? ` · ${fmtSeg(total)}` : ""}</span><span class="os-ver">ver etapas</span></summary>${corpo}</details>`;
}

function atualizarProgressoVideo(raiz, d, revisao) {
  const painel = $("[data-video-progresso]", raiz);
  const html = htmlProgressoVideo(d, revisao);
  if (painel && painel.innerHTML !== html) painel.innerHTML = html;
}

function quadrosEtapas(d) {
  const rodando = d.trabalho && d.trabalho.status === "rodando" ? d.trabalho.etapa : null;
  return ETAPAS.map(([k, rot], i) => {
    const e = d.etapas[k];
    let cls = "", t = "—";
    if (rodando === k) { cls = "rodando"; t = "gravando…"; }
    else if (e && e.status === "ok") { cls = "feito"; t = e.segundos != null ? fmtSeg(e.segundos) : "ok"; }
    else if (e && e.status === "erro") { cls = "erro"; t = "erro"; }
    const dica = e && e.erro ? e.erro : rot;
    return `<div class="quadro ${cls}" title="${esc(dica)}"><span class="n">${String(i + 1).padStart(2, "0")}</span><span class="e">${rot}</span><span class="t">${t}</span></div>`;
  }).join("");
}

function notaTitulo(p, t) {
  const a = (p.analise_titulos || []).find((x) => x.titulo === t);
  if (!a) return `<em class="conta ${t.length > 60 ? "longo" : ""}" title="caracteres">${t.length}</em>`;
  const dica = a.problemas.length ? a.problemas.join(" · ") : a.bons.join(" · ");
  return `<em class="conta ${a.nota < 70 ? "longo" : ""}" title="${esc(dica)}">${a.nota}/100 · ${t.length}c</em>`;
}

function htmlGancho(g) {
  if (!g || g.nota == null) return "";
  const cor = g.nota >= 72 ? "verde" : "ambar";
  return `<div class="faixa ${cor}" style="margin:0"><b>Gancho ${g.nota}</b><span>Fórmula: ${esc(g.formula)}${g.trocou ? ` (trocado: o original tinha ${g.nota_original})` : ""}. Ponto mais fraco: ${esc(String(g.mais_fraca).replace(/_/g, " "))} — ${esc(g.como_melhorar)}.</span></div>`;
}

function htmlShorts(a) {
  if (!a.shorts || !a.shorts.length) return "";
  return `<div class="caixa"><h3>Shorts · ${a.shorts.length}</h3><div class="shorts">${a.shorts.map((x) => `
    <div class="short"><video controls preload="metadata" src="${url(x.url)}"></video>
      <b>${esc(x.titulo)}</b><span class="dim mono">${fmtDur(x.inicio)}–${fmtDur(x.fim)} · ${Math.round(x.duracao_s)} s · gancho ${x.nota_gancho}</span>
      <button class="botao pequeno" type="button" data-copiar-texto="${esc(x.titulo)}">Copiar título</button></div>`).join("")}
  </div></div>`;
}

function htmlPublicacao(d) {
  const p = d.publicacao;
  if (!p || !p.titulo) {
    const t = d.roteiro.titulos || [];
    return `<div class="caixa"><h3>Publicação</h3>${t.length
      ? `<p style="margin:0 0 8px">Títulos sugeridos no roteiro:</p><ul class="avisos">${t.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`
      : ""}<p class="dim" style="margin:10px 0 0;font-size:13.5px">Título, descrição com capítulos e tags aparecem aqui quando a produção terminar.</p></div>`;
  }
  const titulos = [p.titulo, ...(p.titulos_alternativos || [])];
  return `
    <div class="caixa"><h3>Título · escolha um</h3><div class="titulos" id="titulos">${titulos.map((t, i) => `
      <label class="titulo-op ${i === 0 ? "marcado" : ""}"><input type="radio" name="titulo" value="${esc(t)}" ${i === 0 ? "checked" : ""}>
      <span>${esc(t)}</span>${notaTitulo(p, t)}</label>`).join("")}
    </div></div>
    ${htmlGancho(p.gancho)}
    <div class="caixa"><div class="barra-acoes" style="justify-content:space-between;margin-bottom:10px"><h3 style="margin:0">Descrição</h3>
      <button class="botao pequeno" type="button" data-copiar="descricao">Copiar</button></div>
      <textarea class="texto-bloco" readonly id="t-desc">${esc(p.descricao)}</textarea></div>
    <div class="caixa"><div class="barra-acoes" style="justify-content:space-between;margin-bottom:12px"><h3 style="margin:0">Tags · ${p.tags.length}</h3>
      <button class="botao pequeno" type="button" data-copiar="tags">Copiar</button></div>
      <div class="tags">${p.tags.map((t) => `<span class="tag">${esc(t)}</span>`).join("")}</div></div>
    ${p.capitulos && p.capitulos.length ? `<div class="caixa"><h3>Capítulos</h3><ul class="capitulos">${p.capitulos.map((c) => `<li><b>${fmtDur(c.inicio)}</b><span>${esc(c.titulo)}</span></li>`).join("")}</ul></div>` : ""}
    ${p.avisos && p.avisos.length ? `<div class="caixa"><h3>Antes de publicar</h3><ul class="avisos">${p.avisos.map((a) => `<li>${esc(a)}</li>`).join("")}</ul></div>` : ""}
    <div class="barra-acoes"><button class="botao" type="button" data-copiar="tudo">Copiar título + descrição + tags</button>
      ${d.arquivos.publicar_md ? `<a class="botao" href="${url(d.arquivos.publicar_md)}" target="_blank" rel="noopener">PUBLICAR.md</a>` : ""}</div>`;
}

function htmlRetomar(d) {
  const ocupado = emAndamento(d);
  return `<form class="caixa form-linhas" id="form-retomar">
    <h3 style="margin-bottom:0">Refazer ou continuar</h3>
    <label>A partir da etapa<select id="r-de"><option value="">onde parou (refaz só o que mudou)</option>
      ${ETAPAS.map(([k, r]) => `<option value="${k}">${r}</option>`).join("")}</select></label>
    <label class="marcar"><input type="checkbox" id="r-refazer"> ignorar o cache dessa etapa (ex.: gerar outro roteiro)</label>
    <div class="barra-acoes"><button class="botao" type="submit" ${ocupado ? "disabled" : ""}>${ocupado ? "Produção em andamento…" : "Rodar de novo"}</button>
      ${d.arquivos.roteiro_txt ? `<a class="botao pequeno" href="${url(d.arquivos.roteiro_txt)}" target="_blank" rel="noopener">ver roteiro.txt</a>` : ""}</div>
    <p class="dim" style="margin:0;font-size:13px">Editou o roteiro.txt? Rode de novo: a voz e a montagem são refeitas e a mídia dos outros parágrafos é reaproveitada.</p>
  </form>`;
}

// Prévia da thumbnail principal nos tamanhos em que ela aparece no YouTube (o texto precisa ler até no menor)
function htmlTamanhosYoutube(t, titulo) {
  if (!t) return "";
  const lugares = [["Página inicial (computador)", 360], ["Celular", 246], ["Vídeos sugeridos", 168]];
  return `<div class="caixa yt-tamanhos"><h3>Como aparece no YouTube</h3><div class="yt-tamanhos-grade">${lugares.map(([nome, w]) => `
    <figure style="--w:${w}px"><img src="${url(t.url)}?v=${Date.now()}" alt="" loading="lazy" width="${w}" height="${Math.round(w * 9 / 16)}">
      <figcaption><b>${esc(titulo)}</b><span>${esc(nome)} · ${w} px</span></figcaption></figure>`).join("")}</div></div>`;
}

// Espaço do episódio: uma aba por etapa, na ordem do trabalho
const ABAS_VIDEO = ["Assistir", "Revisar cenas", "Banco de mídia", "Google Flow", "Roteiro", "Narração", "Edição", "Thumbnail", "Textos", "Publicação", "Etapas", "Arquivos"];
const ABA = { assistir: 0, revisar: 1, cenas: 2, flow: 3, roteiro: 4, narracao: 5, edicao: 6, thumbnail: 7, textos: 8, publicacao: 9, etapas: 10, arquivos: 11 };
const GRUPOS_VIDEO = [["Assistir", [ABA.assistir]], ["Cenas", [ABA.revisar, ABA.cenas, ABA.flow]],
  ["Roteiro e voz", [ABA.roteiro, ABA.narracao]], ["Edição", [ABA.edicao]],
  ["Publicar", [ABA.thumbnail, ABA.textos, ABA.publicacao]], ["Técnico", [ABA.etapas, ABA.arquivos]]];

function htmlVideo(d) {
  const p = d.publicacao || {};
  const titulo = p.titulo || (d.roteiro.titulos || [])[0] || d.estudio.tema || d.nome;
  const a = d.arquivos;
  const principal = a.thumbnails.find((t) => t.principal) || a.thumbnails[0];
  const info = p.duracao_s ? `${fmtDur(p.duracao_s)} · 1920×1080` : "";
  const monitor = a.video
    ? `<video controls preload="metadata" src="${url(a.video)}" ${principal ? `poster="${url(principal.url)}"` : ""}></video>`
    : `<div class="vazio">${emAndamento(d) ? "gravando…<br>o vídeo aparece aqui quando o render terminar" : "sem vídeo ainda"}</div>`;
  const trab = d.trabalho;
  const statusTrab = trab ? { rodando: "gravando", na_fila: "na fila", ok: "concluído", erro: "parou com erro", cancelado: "cancelado" }[trab.status] : null;
  return `<div class="os-stack" data-estudio-video>
    <div class="os-internal-heading" data-video-cabecalho><div style="min-width:0">
      <p class="sobretitulo">${esc(d.perfil || "")} · ${esc(d.nome)}${statusTrab ? ` · ${esc(statusTrab)}` : ""}</p>
      <h1 id="v-titulo" style="font-size:clamp(30px,3.4vw,46px)">${esc(titulo)}</h1>
      ${d.estudio.tema && d.estudio.tema !== titulo ? `<p class="sub">Tema: ${esc(d.estudio.tema)}</p>` : ""}
    </div>
    <div class="barra-acoes">
      ${emAndamento(d) ? `<button class="botao perigo" type="button" id="b-cancelar">Cancelar</button>` : ""}
      ${a.timeline ? `<a class="botao" href="#/edicao/${encodeURIComponent(d.nome)}">Editar timeline</a>` : ""}
      <details class="os-mais"><summary class="botao" aria-label="Mais ações">⋯</summary><div class="os-mais-menu">
        <button class="botao" type="button" id="b-pasta">Abrir pasta</button>
        ${!emAndamento(d) ? '<button class="botao perigo" type="button" id="b-excluir-video">Excluir vídeo</button>' : ""}
      </div></details>
    </div></div>
    <section class="os-video-progress" data-video-progresso aria-labelledby="video-progress-title">${htmlProgressoVideo(d)}</section>
    ${htmlRevisaoAbertura()}
    <div class="os-stack os-video-secoes" data-video-secoes>
    ${trab && trab.status === "erro" ? `<div class="faixa vermelha"><b>Parou</b><span>A produção parou com erro. Veja o log em Etapas para identificar o problema.</span></div>` : ""}
    ${d.status === "revisar" ? `<div class="faixa ambar os-revisar-aviso"><b>Montagem pronta para revisar</b><span>Confira as cenas e aprove para exportar o vídeo.</span><button class="botao pequeno" type="button" data-ir-revisar>Revisar cenas</button></div>` : ""}
    ${StudioUI.abasAgrupadas(ABAS_VIDEO, GRUPOS_VIDEO)}
    <section data-pagina="${ABA.assistir}" class="os-sheet os-video-player">${monitor}${htmlShorts(a)}</section>
    <section data-pagina="${ABA.roteiro}" class="ep-embutido" data-etapa-embutida="roteiros" hidden></section>
    <section data-pagina="${ABA.narracao}" class="ep-embutido" data-etapa-embutida="narracoes" hidden></section>
    <section data-pagina="${ABA.revisar}" data-revisar-cenas hidden></section>
    <section data-pagina="${ABA.cenas}" class="ep-embutido" data-etapa-embutida="midia" hidden></section>
    <section data-pagina="${ABA.flow}" data-flow-episodio hidden></section>
    <section data-pagina="${ABA.edicao}" hidden>${a.timeline ? '<div data-edicao-embutida></div>' : '<p class="os-sheet">A timeline aparece depois da montagem.</p>'}</section>
    <section data-pagina="${ABA.thumbnail}" class="os-stack" hidden><div class="os-sheet">
        ${a.thumbnails.length ? `<div class="caixa"><h3>Thumbnails · clique para escolher a principal</h3><div class="thumbs" id="thumbs">${a.thumbnails.map((t, i) => `
          <button type="button" class="thumb ${t.principal ? "principal" : ""}" data-nome="${esc(t.nome)}" aria-label="Thumbnail ${i + 1}">
            <img src="${url(t.url)}?v=${Date.now()}" alt="Thumbnail ${i + 1}" loading="lazy"><span class="selo">${t.principal ? "PRINCIPAL" : "OPÇÃO " + (i + 1)}</span></button>`).join("")}
          </div></div>${htmlTamanhosYoutube(principal, titulo)}` : ""}</div>
      <div data-meta-thumb></div>
      <div class="ep-embutido" data-etapa-embutida="thumbnails"></div>
    </section>
    <section data-pagina="${ABA.textos}" class="os-stack" hidden>${htmlPublicacao(d)}</section>
    <section data-pagina="${ABA.publicacao}" class="os-sheet" hidden><div id="os-publicacao-slot">${p.titulo ? "" : "Os dados aparecem após a exportação."}</div></section>
    <section data-pagina="${ABA.etapas}" class="os-sheet" hidden>
      <div class="os-section-tabs" id="tira" aria-live="polite">${quadrosEtapas(d)}</div>
      ${htmlRetomar(d)}<h3>Log da produção</h3><div class="log" id="log"></div>
    </section>
    <section data-pagina="${ABA.arquivos}" class="os-sheet" hidden>
      ${(a.lista || []).map(f=>`<p><a href="${url(f.url)}">${esc(f.nome)}</a> · ${num(f.bytes/1048576)} MB</p>`).join("") || "Aguardando arquivos de saída."}
      <hr><h3>Material do episódio</h3><div data-lote-video></div>
    </section></div>
  </div>`;
}

function ligarVideo(d, raiz, revisao) {
  const nome = d.nome;
  const pub = () => estado.detalhe.publicacao;
  if(raiz){
    const anterior=estado.abaVideo;
    const edicao = $("[data-edicao-embutida]", raiz);
    const ativar = StudioUI.ligarAbasAgrupadas(raiz, GRUPOS_VIDEO, i => {
      estado.abaVideo = {nome, i};
      if (i === ABA.edicao && edicao && !edicao.firstChild) {
        window.StudioEdicao.edicao(edicao, nome, {embutido: true});
      } else if (i !== ABA.edicao) {
        $("video", edicao || raiz.querySelector(`[data-pagina="${ABA.edicao}"]`))?.pause();
      }
      // Roteiro, Narração, Cenas e Thumbnail: as telas de cada etapa, abertas só neste episódio
      const pagina = raiz.querySelector(`[data-pagina="${i}"]`);
      if (i === ABA.flow && pagina && !pagina.firstChild) void window.StudioFlow?.episodio(pagina, nome);
      const metaThumb = i === ABA.thumbnail && pagina ? $("[data-meta-thumb]", pagina) : null;
      if (metaThumb && !metaThumb.firstChild) void window.StudioCenas?.thumbMeta(metaThumb, nome, () => atualizarDetalhe(true));
      if (i === ABA.revisar && pagina && !pagina.firstChild) void window.StudioCenas?.montar(pagina, nome, {aoAprovar: () => atualizarDetalhe(true)});
      const caixas = pagina ? [pagina, ...pagina.querySelectorAll("[data-etapa-embutida]")] : [];
      for (const caixa of caixas) {
        const tela = caixa.dataset.etapaEmbutida && window.StudioPaginas?.[caixa.dataset.etapaEmbutida];
        if (tela && !caixa.firstChild) void tela(caixa, "episodio=" + nome);
      }
    });
    if(anterior?.nome===nome) ativar(anterior.i);
    else if (d.status === "revisar") ativar(ABA.revisar);
    $("[data-ir-revisar]", raiz)?.addEventListener("click", () => ativar(ABA.revisar));
    window.StudioLote?.montar($("[data-lote-video]",raiz),{destino:nome});
  }
  if (d.publicacao?.titulo && $("#os-publicacao-slot")) {
    const slot = $("#os-publicacao-slot");
    window.StudioExtras.video(d).catch((err) => { if (slot.isConnected) slot.textContent = err.message; });
  }
  $$("[data-copiar-texto]").forEach((b) => b.addEventListener("click", () => copiar(b.dataset.copiarTexto, "Título do Short copiado")));
  $$("[data-copiar]").forEach((b) => b.addEventListener("click", () => {
    const p = pub();
    const tipo = b.dataset.copiar;
    if (tipo === "descricao") copiar(p.descricao, "Descrição copiada");
    else if (tipo === "tags") copiar(p.tags.join(", "), "Tags copiadas");
    else copiar(`${p.titulo}\n\n${p.descricao}\n\n${p.tags.join(", ")}`, "Título, descrição e tags copiados");
  }));
  $$("#titulos input").forEach((r) => r.addEventListener("change", async () => {
    try {
      const p = await api(`episodio/${encodeURIComponent(nome)}/escolher`, { titulo: r.value });
      estado.detalhe.publicacao = p;
      $$(".titulo-op").forEach((l) => l.classList.toggle("marcado", l.contains(r)));
      $("#v-titulo").textContent = p.titulo;
      toast("Título escolhido");
    } catch (e) { toast(e.message, true); }
  }));
  $$("#thumbs .thumb").forEach((b) => b.addEventListener("click", async () => {
    try {
      const p = await api(`episodio/${encodeURIComponent(nome)}/escolher`, { thumbnail: b.dataset.nome });
      estado.detalhe.publicacao = p;
      $$("#thumbs .thumb").forEach((x, i) => {
        const sel = x === b;
        x.classList.toggle("principal", sel);
        $(".selo", x).textContent = sel ? "PRINCIPAL" : "OPÇÃO " + (i + 1);
      });
      toast("Thumbnail principal escolhida");
    } catch (e) { toast(e.message, true); }
  }));
  const bp = $("#b-pasta");
  if (bp) bp.addEventListener("click", () => api(`episodio/${encodeURIComponent(nome)}/abrir`, {}).then(() => toast("Abrindo a pasta…")).catch((e) => toast(e.message, true)));
  $("#b-excluir-video", raiz)?.addEventListener("click", (ev) => {
    StudioUI.excluirVideo(ev.currentTarget, nome, $("#v-titulo", raiz)?.textContent, () => {
      location.hash = "#/videos";
    });
  });
  const bc = $("#b-cancelar");
  if (bc) bc.addEventListener("click", async () => {
    if (!estado.detalhe.trabalho || !confirm("Cancelar esta produção? O que já foi feito fica salvo.")) return;
    await api(`trabalho/${estado.detalhe.trabalho.id}/cancelar`, {}).catch((e) => toast(e.message, true));
    toast("Cancelando…");
  });
  const fr = $("#form-retomar");
  if (fr) fr.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    if (revisao.bloqueiaRetomada()) return;
    const de = $("#r-de").value;
    const refazer = $("#r-refazer").checked && de ? [de] : [];
    try {
      await api(`episodio/${encodeURIComponent(nome)}/retomar`, { de, refazer });
      toast("Na fila");
      await atualizarDetalhe(true);
    } catch (e) { toast(e.message, true); }
  });
}

function linhaLog(l) {
  const s = esc(l);
  if (/^=== \[/.test(l.trim())) return `<span class="l-etapa">${s}</span>`;
  if (/ERRO|Traceback|falhou|FALHOU|Error/.test(l)) return `<span class="l-erro">${s}</span>\n`;
  if (/^PRONTO|\[verificar\] OK/.test(l.trim())) return `<span class="l-ok">${s}</span>\n`;
  return s.replace(/^(\s*\[[^\]]+\])/, '<span class="l-tag">$1</span>') + "\n";
}

async function atualizarLog(d) {
  const caixa = $("#log");
  if (!caixa) return;
  const t = d.trabalho;
  if (!t) {
    if (!caixa.dataset.vazio) {
      caixa.innerHTML = '<span class="dim">Nenhuma produção deste vídeo desde que o painel abriu. O andamento salvo aparece na tira acima.</span>';
      caixa.dataset.vazio = "1";
    }
    return;
  }
  if (estado.log.id !== t.id) {
    estado.log = { id: t.id, n: 0 };
    caixa.innerHTML = "";
    delete caixa.dataset.vazio;
  }
  const log = estado.log;
  const desde = log.n;
  const r = await api(`trabalho/${t.id}?desde=${desde}`);
  if (!caixa.isConnected || estado.log !== log || log.n !== desde) return;
  if (r.linhas.length) {
    const noFim = caixa.scrollHeight - caixa.scrollTop - caixa.clientHeight < 40;
    caixa.insertAdjacentHTML("beforeend", r.linhas.map(linhaLog).join(""));
    if (noFim) caixa.scrollTop = caixa.scrollHeight;
  }
  log.n = r.n;
}

function telaVideo(alvo, nome) {
  const hash = location.hash;
  const naRota = () => location.hash === hash && estado.rota === "video" && estado.param === nome;
  estado.detalhe = null;
  estado.log = { id: null, n: 0 };
  alvo.innerHTML = '<div class="faixa ambar" role="status">Carregando o vídeo…</div>';
  const aviso = alvo.firstElementChild;
  const carregando = () => naRota() && aviso.isConnected;

  async function carregar() {
    let d;
    for (let k = 0; carregando(); k++) {
      try {
        d = await api("episodio/" + encodeURIComponent(nome));
        break;
      } catch (e) {
        if (!carregando()) return;
        const naFila = estado.trabalhos.some(t => t.episodio === nome && emAndamento({trabalho: t}));
        if (!/não encontrado/i.test(e.message) || (k >= 30 && !naFila)) throw e;
        const mensagem = "Aguardando a fila criar o episódio…";
        if (aviso.textContent !== mensagem) aviso.textContent = mensagem;
        await new Promise((r) => setTimeout(r, naFila ? 3000 : 1000));
      }
    }
    if (!carregando()) return;
    estado.detalhe = d;
    alvo.innerHTML = htmlVideo(d);
    const raiz = $("[data-estudio-video]", alvo);
    const aberta = () => raiz.isConnected && naRota();
    const sessao = {exibido: d, aberta, pacote: null};
    const revisao = montarRevisaoAbertura(raiz, nome, aberta, pacote => {
      sessao.pacote = pacote;
      atualizarProgressoVideo(raiz, estado.detalhe || d, pacote);
    });
    sessao.revisao = revisao;
    sessoesVideo.set(raiz, sessao);
    ligarVideo(d, raiz, revisao);
    void revisao.atualizar(d.trabalho);
    void atualizarLog(d).catch(() => {});
  }
  void carregar().catch(e => {
    if (carregando()) alvo.innerHTML = `<div class="faixa vermelha" role="alert">${esc(e.message)}</div>`;
  });
}

async function atualizarDetalhe(forcar = false) {
  const nome = estado.param;
  const raiz = $("#conteudo [data-estudio-video]");
  const sessao = sessoesVideo.get(raiz);
  const solicitado = estado.detalhe;
  if (!nome || solicitado?.nome !== nome || !sessao?.aberta()) return;
  const d = await api("episodio/" + encodeURIComponent(nome));
  if (!sessao.aberta() || estado.detalhe !== solicitado) return;
  estado.detalhe = d;
  const antes = sessao.exibido;
  const mudou = forcar
    || antes.trabalho?.id !== d.trabalho?.id
    || antes.trabalho?.status !== d.trabalho?.status
    || antes.arquivos.timeline !== d.arquivos.timeline
    || antes.arquivos.video !== d.arquivos.video
    || antes.arquivos.thumbnails.length !== d.arquivos.thumbnails.length
    || !!(antes.publicacao || {}).titulo !== !!(d.publicacao || {}).titulo;
  const video = $(".os-video-player video", raiz);
  const edicaoAberta = (estado.abaVideo?.i === ABA.edicao && $("[data-edicao-embutida] .ed-editor", raiz))
    || [ABA.revisar, ABA.roteiro, ABA.narracao, ABA.cenas, ABA.flow, ABA.thumbnail].includes(estado.abaVideo?.i);
  const foco = document.activeElement;
  const preservaInteracao = edicaoAberta || (video && !video.paused)
    || (raiz.contains(foco) && !$("[data-abertura]", raiz).contains(foco));
  if (mudou && (forcar || !preservaInteracao)) {
    const novo = document.createElement("template");
    novo.innerHTML = htmlVideo(d);
    for (const seletor of ["[data-video-cabecalho]", "[data-video-secoes]"]) {
      $(seletor, raiz).replaceWith($(seletor, novo.content));
    }
    sessao.exibido = d;
    estado.log = { id: null, n: 0 };
    ligarVideo(d, raiz, sessao.revisao);
  }
  atualizarProgressoVideo(raiz, d, sessao.pacote);
  void sessao.revisao.atualizar(d.trabalho);
  const tira = $("#tira", raiz);
  const quadros = quadrosEtapas(d);
  if (tira && tira.innerHTML !== quadros) tira.innerHTML = quadros;
  await atualizarLog(d);
}


