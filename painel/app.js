"use strict";
/* fv · estúdio — painel local. Sem build: HTML/CSS/JS puros servidos por motor/painel.py. */

const TOKEN = document.querySelector('meta[name="fv-token"]').content;
const ETAPAS = [["roteiro", "Roteiro"], ["narracao", "Narração"], ["midia", "Mídia"], ["analisar", "Análise"],
  ["timeline", "Montagem"], ["render", "Render"], ["thumbnail", "Thumbnail"], ["publicacao", "Publicação"],
  ["verificar", "Verificação"], ["shorts", "Shorts"]];
const ROTULO_STATUS = { pronto: "pronto", produzindo: "produzindo", na_fila: "na fila", erro: "erro",
  incompleto: "incompleto", editado: "editado à mão", vazio: "vazio", revisar: "revisar cenas" };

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
// Calendário, Radar de tendências e Explorar nichos saíram do painel (pesquisa fica na extensão do Garimpo)
const { calendario: _cal, tendencias: _tend, nichos: _nich, ...PAGINAS } = window.StudioPaginas || {};
const TELAS = { ...PAGINAS, ...(window.StudioLoteProducao || {}), ...(window.StudioProducao || {}), ...(window.StudioEdicao || {}), visao: alvoStudio("visao"), fila: alvoStudio("fila"),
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
    window.StudioQualidade?.observar(s.trabalhos);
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

/* ------------------------------------------------------------------ início */
window.StudioHome.mount();
navegar();
atualizarEstado();
carregarConfig().catch(() => {});
