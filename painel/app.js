"use strict";
/* fv · estúdio — painel local. Sem build: HTML/CSS/JS puros servidos por motor/painel.py. */

const TOKEN = document.querySelector('meta[name="fv-token"]').content;
const ETAPAS = [["roteiro", "Roteiro"], ["narracao", "Narração"], ["midia", "Mídia"], ["analisar", "Análise"],
  ["timeline", "Montagem"], ["render", "Render"], ["thumbnail", "Thumbnail"], ["publicacao", "Publicação"],
  ["verificar", "Verificação"], ["shorts", "Shorts"]];
const ROTULO_STATUS = { pronto: "pronto", produzindo: "produzindo", na_fila: "na fila", erro: "erro",
  incompleto: "incompleto", editado: "editado à mão", vazio: "vazio" };

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const url = (u) => (u ? encodeURI(u) : "");

const estado = { canais: null, config: null, trabalhos: [], ocupado: false, rota: null, param: "", detalhe: null, log: { id: null, n: 0 } };

/* ------------------------------------------------------------------ utilidades */
async function api(caminho, corpo) {
  const opcoes = corpo === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-FV-Token": TOKEN },
    body: JSON.stringify(corpo),
  };
  const r = await fetch("/api/" + caminho, opcoes);
  let dados = null;
  try { dados = await r.json(); } catch { /* resposta sem JSON */ }
  if (!r.ok) throw new Error((dados && dados.erro) || `HTTP ${r.status}`);
  return dados;
}

let tempoToast = null;
function toast(msg, erro = false) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.toggle("erro", erro);
  t.classList.add("visivel");
  clearTimeout(tempoToast);
  tempoToast = setTimeout(() => t.classList.remove("visivel"), erro ? 5200 : 2400);
}

async function copiar(texto, rotulo = "Copiado") {
  try {
    await navigator.clipboard.writeText(texto);
  } catch {
    const a = document.createElement("textarea");
    a.value = texto;
    document.body.appendChild(a);
    a.select();
    document.execCommand("copy");
    a.remove();
  }
  toast(rotulo);
}

function fmtDur(s) {
  s = Math.floor(Number(s) || 0);  // igual ao Python (hms): é o tempo que vai na descrição do YouTube
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), x = String(s % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${x}` : `${m}:${x}`;
}
const fmtSeg = (s) => (s >= 90 ? `${(s / 60).toFixed(1).replace(".", ",")} min` : `${Math.round(s)} s`);
const num = (x) => (x == null ? "—" : Number(x).toLocaleString("pt-BR", { maximumFractionDigits: 1 }));
const vazio = (titulo, texto) => `<div class="vazio-grande"><b>${esc(titulo)}</b>${texto}</div>`;

function relogio() {
  const d = new Date();
  const q = Math.floor((d.getMilliseconds() / 1000) * 30);
  $("#timecode").textContent = [d.getHours(), d.getMinutes(), d.getSeconds(), q].map((n) => String(n).padStart(2, "0")).join(":");
  requestAnimationFrame(relogio);
}

async function carregarCanais(forcar = false) {
  if (!estado.canais || forcar) estado.canais = await api("canais");
  return estado.canais;
}

async function carregarConfig(forcar = false) {
  if (!estado.config || forcar) estado.config = await api("config");
  desenharChaves();
  return estado.config;
}

function desenharChaves() {
  const c = estado.config;
  if (!c) return;
  const itens = [["Claude", c.chaves.ANTHROPIC_API_KEY || (c.claude_code && !c.claude_code_aninhado)], ["Ollama", !!c.ollama], ["Pexels", c.chaves.PEXELS_API_KEY],
    ["Pixabay", c.chaves.PIXABAY_API_KEY], ["Imagens IA", c.ia_imagens], ["Acervo", c.acervo_videos > 0]];
  $("#chaves").innerHTML = itens.map(([n, on]) =>
    `<a class="chave ${on ? "on" : ""}" href="#/config" title="${n}: ${on ? "pronto" : "não configurado"}">${n}</a>`).join("");
}

/* ------------------------------------------------------------------ navegação */
const alvoStudio = (rota) => (alvo, param) => window.StudioHome.render(alvo, rota, param);
const TELAS = { ...(window.StudioPaginas || {}), ...(window.StudioProducao || {}), visao: alvoStudio("visao"), fila: alvoStudio("fila"),
  novo: telaNovo, videos: alvoStudio("videos"), video: telaVideo, canais: telaCanais, bibliotecas: telaBibliotecas, config: telaConfig };

async function navegar() {
  const [rota, ...resto] = (location.hash.replace(/^#\/?/, "") || "visao").split("/");
  estado.rota = Object.hasOwn(TELAS, rota) ? rota : "visao";
  estado.param = decodeURIComponent(resto.join("/"));
  const ativa = window.StudioHome.navRoute(estado.rota, estado.param);
  $$("#os-nav a").forEach((a) => {
    const atual = a.dataset.rota === ativa;
    a.classList.toggle("ativo", atual);
    if (atual) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  window.scrollTo(0, 0);
  const alvo = $("#conteudo");
  try {
    await TELAS[estado.rota](alvo, estado.param);
  } catch (e) {
    alvo.innerHTML = `<div class="faixa vermelha"><b>Erro</b><span>${esc(e.message)}</span></div>`;
  }
  alvo.focus({ preventScroll: true });
}

window.addEventListener("hashchange", navegar);
document.addEventListener("keydown", (e) => {
  if (e.target.closest("input, textarea, select") || e.ctrlKey || e.metaKey || e.altKey) return;
  const destino = { 1: "novo", 2: "videos", 3: "canais", 4: "bibliotecas", 5: "config" }[e.key];
  if (destino) location.hash = "#/" + destino;
});

/* ------------------------------------------------------------------ estado e fila (sondagem) */
async function atualizarEstado() {
  try {
    const s = await api("estado");
    estado.ocupado = s.ocupado;
    estado.trabalhos = s.trabalhos;
    const rodando = s.trabalhos.find((t) => t.status === "rodando");
    $("#tally").classList.toggle("ativo", s.ocupado);
    const noAr = $("#no-ar");
    noAr.classList.toggle("ativo", !!rodando);
    noAr.textContent = rodando ? `GRAVANDO · ${(rodando.etapa || "início").toUpperCase()}` : s.ocupado ? "NA FILA" : "EM ESPERA";
    desenharFila();
    window.StudioHome.online(true);
    if (estado.rota === "video") await atualizarDetalhe();
  } catch {
    $("#no-ar").textContent = "SEM CONEXÃO";
    window.StudioHome.online(false);
  }
  setTimeout(atualizarEstado, estado.ocupado ? 1200 : 3000);
}

function desenharFila() {
  const ativos = estado.trabalhos.filter((t) => ["rodando", "na_fila"].includes(t.status));
  const recentes = estado.trabalhos.filter((t) => !["rodando", "na_fila"].includes(t.status)).slice(-3).reverse();
  const item = (t) => {
    const href = t.episodio ? `#/video/${encodeURIComponent(t.episodio)}` : t.tipo === "canal" ? "#/canais" : "#/bibliotecas";
    const st = { rodando: `● ${t.etapa || "rodando"}`, na_fila: "na fila", ok: "✓ concluído", erro: "✕ erro", cancelado: "cancelado" }[t.status];
    return `<a class="fila-item ${t.status}" href="${href}"><b>${esc(t.titulo)}</b><span>${esc(st)}</span></a>`;
  };
  $("#fila-mini").innerHTML = (ativos.length ? `<h4>Fila</h4>${ativos.map(item).join("")}` : "")
    + (recentes.length ? `<h4>Recentes</h4>${recentes.map(item).join("")}` : "");
}

/* ------------------------------------------------------------------ cartão de estilo do canal */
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

/* ------------------------------------------------------------------ tela: novo vídeo */
async function telaNovo(alvo, ideiaId) {
  const [canais, cfg] = await Promise.all([carregarCanais(true), carregarConfig(true)]);
  if (!canais.length) {
    alvo.innerHTML = vazio("Nenhum canal", '<p>Crie um canal a partir de vídeos de referência em <a href="#/canais">Canais</a>.</p>');
    return;
  }
  const salvo = localStorage.getItem("fv-canal");
  const atual = canais.find((c) => c.nome === salvo) || canais[0];
  const avisos = [];
  if (!cfg.ollama) {
    avisos.push(["vermelha", "Ollama parado", 'O roteiro padrão usa o Ollama local, que não está rodando: abra o app Ollama. Com ele parado, cole o seu roteiro e escolha outro provedor em “Ajustes desta tomada”.']);
  } else {
    avisos.push(["ambar", "Roteiro local", "O roteiro sai do Ollama (gemma3:4b, modelo pequeno que erra fatos). Para mais controle, cole o seu roteiro no campo “Seu roteiro”: aí o Ollama só escolhe as imagens e faz título, descrição e tags."]);
  }
  if (!cfg.chaves.PEXELS_API_KEY && !cfg.chaves.PIXABAY_API_KEY && !cfg.acervo_videos && !cfg.ia_imagens) {
    avisos.push(["vermelha", "Sem imagens", 'Sem chave do Pexels/Pixabay, sem imagens por IA da Cloudflare e com o acervo vazio, não há de onde tirar imagem. Veja <a href="#/config">Configuração</a> e <a href="#/bibliotecas">Bibliotecas</a>.']);
  } else if (!cfg.chaves.PEXELS_API_KEY && !cfg.chaves.PIXABAY_API_KEY && !cfg.acervo_videos && cfg.ia_imagens) {
    avisos.push(["ambar", "Só imagens IA", "Sem vídeo de banco nem acervo, todas as cenas vão ser imagens geradas pela Cloudflare (com movimento). Marque “conteúdo alterado ou sintético” no YouTube se parecerem reais."]);
  }
  alvo.innerHTML = `<div class="entrada">
    <div class="cabeca"><div>
      <p class="sobretitulo">Nova tomada</p>
      <h1>O que vamos<br>gravar hoje?</h1>
      <p class="sub">Escolha o canal, escreva o tema e aperte o REC. O estúdio escreve o roteiro, grava a voz, busca as imagens, edita, faz as thumbnails e prepara título, descrição e tags.</p>
    </div></div>
    ${avisos.map(([cor, rot, txt]) => `<div class="faixa ${cor}"><b>${rot}</b><span>${txt}</span></div>`).join("")}
    <div class="grade-2">
      <form class="claquete" id="form-novo" autocomplete="off">
        <div class="claquete-barras"></div>
        <div class="claquete-corpo">
          <div class="campo"><label for="f-canal">Canal</label>
            <select id="f-canal">${canais.map((c) => `<option value="${esc(c.nome)}" ${c.nome === atual.nome ? "selected" : ""}>${esc(c.nome)}</option>`).join("")}</select></div>
          <div class="campo"><label for="f-dur">Duração</label>
            <div class="duracao-linha"><input type="range" id="f-dur" min="1" max="20" step="0.5"><output id="o-dur"></output></div></div>
          <div class="campo largo"><label for="f-tema">Tema</label>
            <textarea id="f-tema" rows="2" placeholder="Ex.: por que os navios de carga não afundam"></textarea></div>
          <div class="campo largo"><label for="f-roteiro">Seu roteiro · opcional · cole o texto pronto (parágrafos separados por linha em branco); a IA só escolhe as imagens e faz título, descrição e tags</label>
            <textarea id="f-roteiro" rows="5" style="font-size:15px;font-weight:500" placeholder="Primeiro parágrafo da narração...&#10;&#10;Segundo parágrafo...&#10;&#10;Terceiro parágrafo..."></textarea></div>
          <div class="campo largo"><label for="f-ref">Referência · opcional · vídeo do YouTube para modelar o assunto</label>
            <input id="f-ref" type="url" placeholder="https://www.youtube.com/watch?v=..."></div>
        </div>
        <details class="avancado"><summary>Ajustes desta tomada</summary>
          <div class="linha-opcoes">
            <label>Roteiro<select id="f-llm"><option value="">padrão do canal</option><option value="claude">Claude (API)</option><option value="claude-code">Claude Code (seu plano)</option><option value="ollama">Ollama (local)</option><option value="manual">manual</option></select></label>
            <label>Voz<select id="f-voz"><option value="">padrão do canal</option><option value="piper">Piper (local)</option><option value="windows">Windows (provisória)</option><option value="elevenlabs">ElevenLabs</option></select></label>
            <label>Parar depois de<select id="f-ate"><option value="">tudo</option><option value="roteiro">roteiro</option><option value="narracao">narração</option><option value="timeline">montagem</option></select></label>
            <label>Nome da pasta<input id="f-nome" placeholder="automático"></label>
          </div>
          <div class="linha-opcoes">
            <label>Vídeo × imagens<select id="f-mist"><option value="">padrão do canal</option><option value="auto">automático (vídeo primeiro)</option><option value="0">só vídeo</option><option value="25">25% imagens</option><option value="50">50% imagens · 50% vídeo</option><option value="75">75% imagens</option><option value="100">só imagens</option></select></label>
            <label>Imagens de onde<select id="f-orig"><option value="usuario_e_ia">suas + IA (Cloudflare)</option><option value="ia">só IA</option><option value="usuario">só as suas</option></select></label>
          </div>
        </details>
        <div class="claquete-pe"><button class="botao-rec" type="submit" id="b-rec">Produzir</button><span class="dim mono" id="estimativa"></span></div>
      </form>
      <div id="cartao-canal"></div>
    </div>
  </div>`;

  const mostrarDuracao = () => {
    const c = canais.find((x) => x.nome === $("#f-canal").value);
    const min = Number($("#f-dur").value);
    $("#o-dur").textContent = `${num(min)} min`;
    const ppm = c.estudio.palavras_por_minuto || 150;
    $("#estimativa").textContent = `≈ ${Math.round(min * ppm).toLocaleString("pt-BR")} palavras de narração`;
  };
  const ligarIdeias = () => $$(".ideia").forEach((b) => b.addEventListener("click", () => {
    $("#f-tema").value = b.textContent;
    $("#f-tema").focus();
  }));
  const trocarCanal = () => {
    const c = canais.find((x) => x.nome === $("#f-canal").value);
    localStorage.setItem("fv-canal", c.nome);
    $("#f-dur").value = c.estudio.duracao_alvo_min || 8;
    mostrarDuracao();
    $("#cartao-canal").innerHTML = cartaoCanal(c, true);
    ligarIdeias();
  };
  $("#f-canal").addEventListener("change", trocarCanal);
  $("#f-dur").addEventListener("input", mostrarDuracao);
  trocarCanal();
  const idIdeia = ideiaId || "";
  if (idIdeia) {
    const dados = await api("studio/ideias").catch(() => ({ items: [] }));
    const ideia = dados.items?.find(x => String(x.id) === idIdeia);
    if (ideia) {
      if (canais.some(x => x.nome === ideia.perfil)) {
        $("#f-canal").value = ideia.perfil;
        trocarCanal();
      }
      $("#f-tema").value = ideia.titulo || "";
      $("#f-ref").value = (typeof ideia.referencias?.[0] === "string" ? ideia.referencias[0] : ideia.referencias?.[0]?.url) || "";
    }
  }

  $("#form-novo").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const b = $("#b-rec");
    b.disabled = true;
    try {
      const r = await api("produzir", {
        canal: $("#f-canal").value, tema: $("#f-tema").value, referencia: $("#f-ref").value, roteiro: $("#f-roteiro").value,
        duracao: Number($("#f-dur").value), llm: $("#f-llm").value, voz: $("#f-voz").value,
        ate: $("#f-ate").value, nome: $("#f-nome").value, ideia: idIdeia,
        ...($("#f-mist").value ? { imagens_pct: $("#f-mist").value, origem_imagens: $("#f-orig").value } : {}),
      });
      toast(estado.ocupado ? "Entrou na fila" : "Gravando");
      location.hash = `#/producao/${encodeURIComponent(r.episodio)}`;
    } catch (e) {
      toast(e.message, true);
      b.disabled = false;
    }
  });
}

/* ------------------------------------------------------------------ tela: vídeos */
function cartaoVideo(e) {
  const rot = ROTULO_STATUS[e.status] || e.status;
  const etapa = e.etapa && e.status !== "pronto" ? ` · ${e.etapa}` : "";
  return `<a class="video-cartao" href="#/video/${encodeURIComponent(e.nome)}">
    <div class="capa" style="${e.capa ? `background-image:url('${url(e.capa)}')` : ""}">
      ${e.capa ? "" : '<div class="sem">SEM IMAGEM</div>'}
      <span class="estado ${esc(e.status)}">${esc(rot + etapa)}</span>
    </div>
    <div class="info"><b>${esc(e.titulo)}</b><span>${esc(e.perfil || "—")} · ${e.duracao_s ? fmtDur(e.duracao_s) + " · " : ""}${esc(e.atualizado)}</span></div>
  </a>`;
}

async function telaVideos(alvo) {
  const eps = await api("episodios");
  alvo.innerHTML = `<div class="entrada">
    <div class="cabeca"><div><p class="sobretitulo">Arquivo</p><h1>Vídeos</h1>
      <p class="sub">${eps.length} episódio(s). Os feitos pelo estúdio mostram as 9 etapas; os antigos, editados à mão, só o vídeo.</p></div>
      <a class="botao" href="#/novo">+ Novo vídeo</a></div>
    ${eps.length ? `<div class="grade-videos">${eps.map(cartaoVideo).join("")}</div>` : vazio("Nada gravado ainda", '<p><a href="#/novo">Produza o primeiro vídeo</a>.</p>')}
  </div>`;
}

/* ------------------------------------------------------------------ tela: um vídeo */
const emAndamento = (d) => d.trabalho && ["rodando", "na_fila"].includes(d.trabalho.status);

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
  return `<div class="entrada">
    <div class="cabeca"><div style="min-width:0">
      <p class="sobretitulo">${esc(d.perfil || "")} · ${esc(d.nome)}${statusTrab ? ` · ${esc(statusTrab)}` : ""}</p>
      <h1 id="v-titulo" style="font-size:clamp(30px,3.4vw,46px)">${esc(titulo)}</h1>
      ${d.estudio.tema && d.estudio.tema !== titulo ? `<p class="sub">Tema: ${esc(d.estudio.tema)}</p>` : ""}
    </div>
    <div class="barra-acoes">
      ${emAndamento(d) ? `<button class="botao perigo" type="button" id="b-cancelar">Cancelar</button>` : ""}
      <button class="botao" type="button" id="b-pasta">Abrir pasta</button>
    </div></div>
    ${trab && trab.status === "erro" ? `<div class="faixa vermelha"><b>Parou</b><span>A produção parou com erro. Veja o log abaixo, corrija e use “Rodar de novo”.</span></div>` : ""}
    <div class="tira" id="tira">${quadrosEtapas(d)}</div>
    <div class="grade-detalhe" style="margin-top:22px">
      <div class="pilha">
        <div class="monitor" data-rotulo="● PROGRAMA" data-info="${esc(info)}">${monitor}</div>
        ${a.thumbnails.length ? `<div class="caixa"><h3>Thumbnails · clique para escolher a principal</h3><div class="thumbs" id="thumbs">${a.thumbnails.map((t, i) => `
          <button type="button" class="thumb ${t.principal ? "principal" : ""}" data-nome="${esc(t.nome)}" aria-label="Thumbnail ${i + 1}">
            <img src="${url(t.url)}?v=${Date.now()}" alt="Thumbnail ${i + 1}" loading="lazy"><span class="selo">${t.principal ? "PRINCIPAL" : "OPÇÃO " + (i + 1)}</span></button>`).join("")}
          </div></div>` : ""}
        ${htmlShorts(a)}
        <div class="caixa"><h3>Log da produção</h3><div class="log" id="log"></div></div>
      </div>
      <div class="pilha">${htmlPublicacao(d)}${htmlRetomar(d)}</div>
    </div>
  </div>`;
}

function ligarVideo(d) {
  const nome = d.nome;
  const pub = () => estado.detalhe.publicacao;
  if (d.publicacao?.titulo && !$("#os-publicacao-slot")) {
    const slot = document.createElement("div");
    slot.id = "os-publicacao-slot";
    $("#conteudo .entrada")?.append(slot);
    if (!slot.isConnected) $("#conteudo").append(slot);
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
  const bc = $("#b-cancelar");
  if (bc) bc.addEventListener("click", async () => {
    if (!estado.detalhe.trabalho || !confirm("Cancelar esta produção? O que já foi feito fica salvo.")) return;
    await api(`trabalho/${estado.detalhe.trabalho.id}/cancelar`, {}).catch((e) => toast(e.message, true));
    toast("Cancelando…");
  });
  const fr = $("#form-retomar");
  if (fr) fr.addEventListener("submit", async (ev) => {
    ev.preventDefault();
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
  const r = await api(`trabalho/${t.id}?desde=${estado.log.n}`);
  if (r.linhas.length) {
    const noFim = caixa.scrollHeight - caixa.scrollTop - caixa.clientHeight < 40;
    caixa.insertAdjacentHTML("beforeend", r.linhas.map(linhaLog).join(""));
    if (noFim) caixa.scrollTop = caixa.scrollHeight;
  }
  estado.log.n = r.n;
}

async function telaVideo(alvo, nome) {
  estado.detalhe = null;
  estado.log = { id: null, n: 0 };
  let d;
  for (let k = 0; ; k++) {  // logo depois do PRODUZIR, a fila ainda está criando a pasta do episódio
    try {
      d = await api("episodio/" + encodeURIComponent(nome));
      break;
    } catch (e) {
      if (k >= 30 || !/não encontrado/.test(e.message)) throw e;
      alvo.innerHTML = '<div class="faixa ambar"><b>Preparando</b><span>Criando a pasta do vídeo na fila…</span></div>';
      await new Promise((r) => setTimeout(r, 1000));
      if (estado.rota !== "video" || estado.param !== nome) return;
    }
  }
  estado.detalhe = d;
  alvo.innerHTML = htmlVideo(d);
  ligarVideo(d);
  await atualizarLog(d);
}

async function atualizarDetalhe(forcar = false) {
  const nome = estado.param;
  if (!nome || !estado.detalhe || estado.detalhe.nome !== nome) return;
  const d = await api("episodio/" + encodeURIComponent(nome));
  const antes = estado.detalhe;
  estado.detalhe = d;
  const mudou = forcar
    || emAndamento(antes) !== emAndamento(d)
    || (antes.trabalho && d.trabalho && antes.trabalho.id !== d.trabalho.id)
    || antes.arquivos.video !== d.arquivos.video
    || antes.arquivos.thumbnails.length !== d.arquivos.thumbnails.length
    || !!(antes.publicacao || {}).titulo !== !!(d.publicacao || {}).titulo;
  if (mudou) {
    const y = window.scrollY;
    const video = $(".monitor video");
    if (video && !video.paused && !forcar && antes.arquivos.video === d.arquivos.video) return;  // não interrompe quem está assistindo
    $("#conteudo").innerHTML = htmlVideo(d);
    ligarVideo(d);
    estado.log = { id: null, n: 0 };
    await atualizarLog(d);
    window.scrollTo(0, y);
    return;
  }
  const tira = $("#tira");
  if (tira) tira.innerHTML = quadrosEtapas(d);
  await atualizarLog(d);
}

/* ------------------------------------------------------------------ tela: canais */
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
    });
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

/* ------------------------------------------------------------------ tela: bibliotecas */
async function telaBibliotecas(alvo) {
  const cfg = await carregarConfig(true);
  const libs = cfg.bibliotecas;
  const tipo = { video: "vídeos", musica: "músicas", efeito: "efeitos" };
  alvo.innerHTML = `<div class="entrada">
    <div class="cabeca"><div><p class="sobretitulo">Material</p><h1>Bibliotecas</h1>
      <p class="sub">Vídeos e músicas que ficam no seu computador: o acervo é buscado por CLIP em todo vídeo; as trilhas entram em rodízio.</p></div></div>
    <div class="grade-2">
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
}

/* ------------------------------------------------------------------ tela: configuração */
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
  await window.StudioExtras.config(alvo);
}

/* ------------------------------------------------------------------ início */
window.StudioHome.mount();
navegar();
atualizarEstado();
carregarConfig().catch(() => {});
