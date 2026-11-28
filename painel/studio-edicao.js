"use strict";

(() => {
  const campos = ["inicio", "fim", "fonte", "entrada", "movimento", "revisar"];
  const movimentos = [
    ["nenhum", "Sem movimento"], ["zoom_in", "Aproximar"], ["zoom_out", "Afastar"],
    ["punch", "Zoom fixo"], ["deriva_esq", "Deriva à esquerda"], ["deriva_dir", "Deriva à direita"],
  ];
  const MAX_HISTORICO = 60;
  const $ = (r, s) => r.querySelector(s);
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[c]);
  const seguro = (url) => typeof url === "string" && /^\/(?:arquivo|api\/edicao)\//.test(url) ? url : "";
  const round = (n) => Math.round(n * 1000) / 1000;
  const clamp = (n, min, max) => Math.min(max, Math.max(min, n));
  const pad = (n) => String(n).padStart(2, "0");
  const tempo = (s, preciso = false) => {
    const ms = Math.round(Math.max(0, s || 0) * 1000);
    const inteiro = Math.floor(ms / 1000);
    return pad(Math.floor(inteiro / 60)) + ":" + pad(inteiro % 60) +
      (preciso ? "." + String(ms % 1000).padStart(3, "0") : "");
  };

  async function request(rota, dados) {
    const opcoes = dados === undefined ? {} : {
      method: "POST", headers: {
        "Content-Type": "application/json",
        "X-FV-Token": document.querySelector('meta[name="fv-token"]')?.content || "",
      }, body: JSON.stringify(dados),
    };
    const r = await fetch("/api/edicao/" + rota, opcoes);
    const corpo = await r.json();
    if (!r.ok) throw new Error(corpo.erro || ("HTTP " + r.status));
    return corpo;
  }

  async function edicao(alvo, param) {
    const pai = typeof alvo === "string" ? document.querySelector(alvo) : alvo;
    if (!pai) return;
    const raiz = document.createElement("section");
    const nome = String(param || "");
    raiz.className = "ed-editor";
    raiz.tabIndex = -1;
    raiz.innerHTML = '<h1>Editor de timeline</h1><p class="ed-nota" role="status">Carregando timeline…</p>';
    pai.replaceChildren(raiz);
    if (!nome) {
      raiz.innerHTML = '<h1>Editor de timeline</h1><p class="ed-nota">Abra a edição pelo episódio em produção.</p>' +
        '<a class="os-button" href="#/videos">Ver vídeos</a>';
      return;
    }
    const rota = encodeURIComponent(nome);
    let dados;
    try { dados = await request(rota); }
    catch (erro) {
      if (!raiz.isConnected) return;
      $(raiz, "[role=status]").textContent = erro.message;
      raiz.insertAdjacentHTML("beforeend", '<a class="os-button" href="#/video/' + esc(rota) + '">Voltar ao vídeo</a>');
      return;
    }
    if (!raiz.isConnected) return;
    montar(raiz, dados, rota);
  }

  function montar(raiz, dados, rota) {
    const tl = dados.timeline;
    const total = tl.duracao;
    const sincronizado = Boolean(tl.sincronizado);
    const fonte = (id) => Object.hasOwn(dados.fontes, id) ? dados.fontes[id] : {};
    const fps = tl.fps || 30;
    let originais = tl.video.slice();
    let takes = originais.slice();
    let selecionado = 0;
    let zoom = 58;
    let posicao = 0;
    let modo = dados.renders[0] ? "render" : "fonte";
    let versao = dados.rascunho?.versao ?? null;
    let base = dados.base;
    let alteracoes = {};
    let salvas = JSON.stringify(dados.rascunho?.alteracoes || {});
    let pendenteEscolha = Boolean(dados.rascunho);
    let gravando = false;
    let aplicando = false;
    let saindo = false;
    let timer = 0;
    let fila = Promise.resolve();
    let desfazer = [];
    let refazer = [];
    const navegador = new AbortController();
    const sinal = { signal: navegador.signal };
    const hashInicial = location.hash;
    const img = (u, classe = "") => seguro(u) ?
      '<img class="' + classe + '" src="' + esc(u) + '" loading="lazy" decoding="async" alt="">' : "";

    raiz.innerHTML = '<header class="ed-topo"><div><a class="ed-voltar" href="#/video/' + esc(rota) + '">' +
      '‹ Voltar ao vídeo</a><h1>Editor de timeline</h1><p class="ed-subtitulo">' + esc(dados.titulo) + '</p></div>' +
      '<div class="ed-comandos"><button class="os-button" data-ev="undo" title="Ctrl+Z">Desfazer</button>' +
      '<button class="os-button" data-ev="redo" title="Ctrl+Shift+Z">Refazer</button>' +
      '<button class="os-button primary" data-ev="apply">Aplicar e renderizar</button></div></header>' +
      '<div class="ed-rascunho" hidden></div><p class="ed-status" role="status" aria-live="polite"></p>' +
      '<div class="ed-workbench"><section class="ed-painel ed-monitor" aria-label="Monitor">' +
      '<header class="ed-barra"><h2>Monitor</h2><div class="ed-segmentado">' +
      '<button class="os-button" data-ev="render">Render atual</button>' +
      '<button class="os-button" data-ev="source">Fonte do take</button></div></header>' +
      '<div class="ed-view"><video playsinline preload="metadata" aria-label="Prévia do episódio"></video>' +
      '<p class="ed-fallback" hidden></p></div><div class="ed-transporte">' +
      '<button class="os-button" data-ev="play" title="Espaço">Reproduzir</button>' +
      '<output class="ed-time">00:00.000</output><span class="ed-monitor-label"></span></div></section>' +
      '<aside class="ed-painel ed-inspector" aria-label="Inspetor do take"></aside></div>' +
      '<section class="ed-painel ed-timeline" aria-label="Linha do tempo"><header class="ed-barra">' +
      '<div><h2>Linha do tempo</h2><span class="ed-nota">' + takes.length + ' takes · ' + tempo(total) + '</span></div>' +
      '<div class="ed-zoom"><label>Zoom <input type="range" min="8" max="180" value="' + zoom + '" data-zoom></label>' +
      '<label><input type="checkbox" data-snap checked> Encaixar nas palavras</label></div></header>' +
      '<div class="ed-grid"><div class="ed-legenda-faixas" aria-hidden="true"><span>Tempo</span><span>Vídeo</span>' +
      '<span>Narração</span><span>Legenda</span><span>Trilha</span></div><div class="ed-scroll" tabindex="0" aria-label="Faixas da timeline">' +
      '<div class="ed-track-content"><div class="ed-ruler"></div><div class="ed-track-video"></div>' +
      '<div class="ed-track-voz"><canvas class="ed-wave" aria-hidden="true"></canvas><div class="ed-pars"></div></div>' +
      '<div class="ed-track-leg"></div><div class="ed-track-trilha"></div>' +
      '<div class="ed-agulha" aria-hidden="true"></div><div class="ed-guia" aria-hidden="true" hidden></div></div>' +
      '</div></div><p class="ed-atalhos">Espaço reproduz · ← e → mudam de take · T alterna a sugestão · Alt + arrastar ajusta a entrada</p></section>' +
      '<dialog class="ed-galeria" aria-labelledby="ed-galeria-titulo"><div class="ed-barra"><h2 id="ed-galeria-titulo">Clipes do episódio</h2>' +
      '<button class="os-button" data-ev="close-gallery">Fechar</button></div><div class="ed-galeria-controles">' +
      '<label>Buscar clipe <input type="search" data-gallery-search></label>' +
      '<p class="ed-nota">Selecione para trocar o take ou arraste um clipe para a timeline.</p></div>' +
      '<div class="ed-galeria-itens"></div></dialog>';

    const video = $(raiz, "video");
    const fallback = $(raiz, ".ed-fallback");
    const scroll = $(raiz, ".ed-scroll");
    const track = $(raiz, ".ed-track-content");
    const agulha = $(raiz, ".ed-agulha");
    const guia = $(raiz, ".ed-guia");
    const galeria = $(raiz, ".ed-galeria");
    const inspetor = $(raiz, ".ed-inspector");
    const status = $(raiz, ".ed-status");
    const controle = (id) => $(raiz, '[data-ev="' + id + '"]');
    const temMudancas = () => Object.keys(alteracoes).length > 0;
    const mensagem = (texto, erro = false) => {
      status.textContent = texto;
      status.classList.toggle("ed-erro", erro);
    };

    function controles() {
      controle("undo").disabled = pendenteEscolha || aplicando || !desfazer.length;
      controle("redo").disabled = pendenteEscolha || aplicando || !refazer.length;
      controle("apply").disabled = pendenteEscolha || aplicando || !temMudancas();
      controle("render").disabled = !dados.renders.length;
      controle("render").setAttribute("aria-pressed", modo === "render");
      controle("source").setAttribute("aria-pressed", modo === "fonte");
      controle("play").disabled = video.hidden;
      controle("play").textContent = video.paused ? "Reproduzir" : "Pausar";
    }

    function reconstruir() {
      takes = originais.map((item) => ({ ...item, ...alteracoes[item.id] }));
    }

    function corpo() {
      return { base, versao_rascunho: versao, alteracoes };
    }

    function persistir() {
      clearTimeout(timer);
      fila = fila.catch(() => {}).then(async () => {
        if (pendenteEscolha || JSON.stringify(alteracoes) === salvas) return;
        const dadosEnvio = corpo();
        const instantaneo = JSON.stringify(dadosEnvio.alteracoes);
        gravando = true;
        try {
          const resposta = await request(rota + "/rascunho", dadosEnvio);
          versao = resposta.rascunho?.versao ?? null;
          salvas = instantaneo;
          if (!aplicando && !saindo) mensagem(resposta.rascunho ? "Rascunho salvo" : "Sem alterações no rascunho");
        } finally { gravando = false; }
      });
      fila.catch((erro) => { if (raiz.isConnected) mensagem(erro.message, true); });
      return fila;
    }

    function agendar() {
      clearTimeout(timer);
      mensagem("Salvando rascunho…");
      timer = setTimeout(persistir, 180);
    }

    function atualizar(mudancas) {
      if (pendenteEscolha || aplicando) return;
      const novo = { ...alteracoes };
      for (const [indice, parcial] of mudancas) {
        const item = originais[indice];
        const valores = { ...novo[item.id], ...parcial };
        for (const campo of campos) {
          if ((campo === "revisar" ? Boolean(item[campo]) : item[campo]) === valores[campo]) delete valores[campo];
        }
        if (Object.keys(valores).length) novo[item.id] = valores;
        else delete novo[item.id];
      }
      if (JSON.stringify(novo) === JSON.stringify(alteracoes)) return;
      desfazer.push(alteracoes);
      if (desfazer.length > MAX_HISTORICO) desfazer.shift();
      refazer = [];
      alteracoes = novo;
      posEdicao();
    }

    function historico(de, para) {
      if (pendenteEscolha || aplicando || !de.length) return;
      para.push(alteracoes);
      alteracoes = de.pop();
      posEdicao();
    }

    function posEdicao() {
      reconstruir();
      atualizarSelecao();
      posicao = clamp(posicao, takes[selecionado].inicio, takes[selecionado].fim);
      if (modo === "fonte") ajustarMonitor(posicao, video.paused === false);
      desenho();
      agendar();
    }

    function playhead(valor) {
      posicao = clamp(valor, 0, total);
      agulha.style.transform = "translateX(" + (posicao * zoom) + "px)";
      $(raiz, ".ed-time").textContent = tempo(posicao, true);
    }

    const velocidade = (item) => item.velocidade || 1;
    const entrada = (item) => item.entrada || 0;
    const saida = (item) => entrada(item) + (item.fim - item.inicio) * velocidade(item);
    let inicioMidia = 0;
    let fimMidia = null;
    let buscaMidia = 0;
    let tocarAoAbrir = false;
    let mediaAtual = "";
    let videoClock = 0;
    let renderTimer = 0;

    function acionarMidia() {
      if (video.readyState === 0) return;
      video.currentTime = Math.min(video.duration || Infinity, buscaMidia);
      if (tocarAoAbrir) video.play().catch(() => {});
      tocarAoAbrir = false;
    }

    function ajustarMonitor(pos, reproduzir = false) {
      const item = takes[selecionado];
      const ehFonte = modo === "fonte";
      const arquivo = ehFonte ? fonte(item.fonte) : dados.renders[0];
      const url = seguro(arquivo?.url);
      const disponivel = Boolean(url);
      const poster = seguro((ehFonte ? arquivo?.miniatura : null) || dados.miniaturas[item.id]?.take);
      if (poster) video.poster = poster;
      else video.removeAttribute("poster");
      video.hidden = !disponivel;
      fallback.hidden = disponivel;
      fallback.textContent = ehFonte ? (item.tipo === "motion" ? "Veja esta peça de motion no render atual." :
        "Fonte de prévia indisponível.") : "O episódio ainda não tem um render.";
      $(raiz, ".ed-monitor-label").textContent = arquivo?.nome || "";
      playhead(pos);
      if (!disponivel) {
        video.pause();
        controles();
        return;
      }
      inicioMidia = ehFonte ? entrada(item) : 0;
      fimMidia = ehFonte ? saida(item) : null;
      buscaMidia = ehFonte ? inicioMidia + (pos - item.inicio) * velocidade(item) : pos;
      tocarAoAbrir = reproduzir;
      video.playbackRate = ehFonte ? clamp(velocidade(item), 0.0625, 16) : 1;
      video.muted = ehFonte;
      const fragmento = ehFonte ? "#t=" + round(inicioMidia) + "," + round(fimMidia) : "";
      if (mediaAtual !== url + fragmento) {
        video.pause();
        mediaAtual = url + fragmento;
        video.src = mediaAtual;
      } else {
        if (!reproduzir) video.pause();
        acionarMidia();
      }
      controles();
    }

    function avancarAgulha() {
      if (video.hidden || video.seeking || video.readyState < 2) return;
      const item = takes[selecionado];
      if (modo === "fonte") {
        const local = video.currentTime;
        if (fimMidia !== null && local >= fimMidia - 0.012) {
          video.pause();
          playhead(item.fim);
        } else {
          playhead(clamp(item.inicio + (local - inicioMidia) / velocidade(item), item.inicio, item.fim));
        }
      } else playhead(video.currentTime);
    }

    function vigiarVideo() {
      avancarAgulha();
      if (!video.paused) videoClock = requestAnimationFrame(vigiarVideo);
    }

    video.addEventListener("loadedmetadata", acionarMidia, sinal);
    video.addEventListener("play", () => {
      controles();
      cancelAnimationFrame(videoClock);
      videoClock = requestAnimationFrame(vigiarVideo);
    }, sinal);
    for (const evento of ["pause", "ended", "seeked"]) video.addEventListener(evento, () => {
      if (video.paused) cancelAnimationFrame(videoClock);
      avancarAgulha();
      controles();
    }, sinal);
    video.addEventListener("error", () => {
      if (saindo || video.hidden) return;
      video.hidden = true;
      fallback.hidden = false;
      fallback.textContent = "O navegador não conseguiu abrir esta prévia.";
      controles();
    }, sinal);

    function reproduzir() {
      if (video.hidden) return;
      if (!video.paused) video.pause();
      else {
        if (fimMidia !== null && video.currentTime >= fimMidia - 0.02) video.currentTime = inicioMidia;
        if (video.ended) video.currentTime = inicioMidia;
        video.play().catch((erro) => mensagem(erro.message, true));
      }
    }

    function selecionar(indice, tocar = true, focar = false) {
      selecionado = clamp(indice, 0, takes.length - 1);
      const item = takes[selecionado];
      modo = item.tipo === "motion" && dados.renders.length ? "render" : "fonte";
      atualizarSelecao();
      ajustarMonitor(item.inicio, tocar);
      focoTake(focar);
    }

    function focoTake(focar) {
      const btn = $(raiz, '[data-take="' + selecionado + '"]');
      if (focar) {
        btn?.focus({ preventScroll: true });
        btn?.scrollIntoView({ block: "nearest", inline: "nearest" });
      }
    }



    function atualizarSelecao() {
      const item = takes[selecionado];
      const src = fonte(item.fonte);
      const ehClipe = item.tipo === "clipe";
      const editaFonte = ehClipe && !sincronizado && !pendenteEscolha && !aplicando;
      const editaTempo = selecionado < takes.length - 1 && !pendenteEscolha && !aplicando;
      const par = dados.paragrafos.find((p) => p.i === item.paragrafo);
      const trecho = dados.palavras.filter((p) => p.inicio < item.fim && p.fim > item.inicio)
        .map((p) => p.p).join(" ");
      const opcoes = (item.candidatos || []).map((c, i) => ({ ...c, indice: i }))
        .filter((c) => fonte(c.fonte).url);
      const sugestoes = opcoes.slice(0, 12).map((c) => {
        const outro = fonte(c.fonte);
        const quadro = dados.miniaturas[item.id]?.sugestoes[c.indice] || outro.miniatura;
        return '<button type="button" class="ed-sugestao" data-sugestao="' + c.indice + '"' +
          (editaFonte ? "" : " disabled") + '>' + img(quadro) + '<span><strong>' + esc(outro.nome) + '</strong>' +
          '<small>' + tempo(c.entrada, true) + (c.score == null ? "" : " · CLIP " + Number(c.score).toFixed(2)) +
          '</small></span></button>';
      }).join("");
      const notas = [
        ["Busca", src.busca || item.busca],
        ["Nota CLIP", item.confianca == null || item.fonte !== originais[selecionado].fonte ||
          item.entrada !== originais[selecionado].entrada ?
          opcoes.find((c) => c.fonte === item.fonte && c.entrada === item.entrada)?.score?.toFixed(2) :
          Number(item.confianca).toFixed(2)],
        ["Origem", src.origem],
        ["Licença", src.licenca],
      ].filter(([, valor]) => valor != null && valor !== "");
      inspetor.innerHTML = '<div class="ed-barra"><h2>Take ' + (selecionado + 1) +
        '</h2><span class="ed-nota">' + tempo(item.inicio, true) + ' – ' + tempo(item.fim, true) + '</span></div>' +
        '<div class="ed-inside"><div class="ed-inspector-lead"><strong>' + esc(src.nome || item.template ||
          item.fonte || "Fonte indisponível") + '</strong>' + (item.revisar ? '<span class="ed-badge amber">Revisar</span>' : "") +
        '</div>' + (item.paragrafo ? '<p class="ed-nota">Parágrafo ' + esc(item.paragrafo) + '</p>' : "") +
        (trecho || par?.texto ? '<p class="ed-fala">' + esc(trecho || par.texto) + '</p>' : "") +
        (notas.length ? '<dl class="ed-meta">' + notas.map(([k, v]) => '<dt>' + esc(k) + '</dt><dd>' + esc(v) + '</dd>')
          .join("") + '</dl>' : "") +
        '<div class="ed-fields">' + (ehClipe ? '<label>Entrada <input data-campo="entrada" type="number" min="0" step="0.001" value="' +
          esc(entrada(item)) + '"' + (editaFonte ? "" : " disabled") + '></label>' +
          '<label>Movimento <select data-campo="movimento"' + (pendenteEscolha || aplicando ? " disabled" : "") + '>' +
          movimentos.map(([k, v]) => '<option value="' + k + '"' +
            (k === (item.movimento || "nenhum") ? " selected" : "") + '>' + v + '</option>').join("") +
          '</select></label>' : "") +
        '<label>' + (src.imagem ? "Duração do movimento (s)" : "Ponto de corte (s)") +
          ' <input data-campo="' + (src.imagem ? "duracao" : "corte") + '" type="number" min="0" step="0.001" value="' +
          (src.imagem ? round(item.fim - item.inicio) : item.fim) + '"' + (editaTempo ? "" : " disabled") + '></label></div>' +
        (sincronizado && ehClipe ? '<p class="ed-nota">A entrada acompanha a fala neste corte sincronizado.</p>' : "") +
        '<div class="ed-comandos ed-inspector-acoes">' + (ehClipe ? '<button class="os-button" data-ev="gallery"' +
          (editaFonte ? "" : " disabled") + '>Trocar por…</button>' : "") +
        '<button class="os-button" data-ev="review"' + (item.revisar && !pendenteEscolha && !aplicando ? "" : " disabled") +
        '>Marcar como revisado</button></div>' +
        (sugestoes ? '<h3>Sugestões</h3><div class="ed-sugestoes">' + sugestoes + '</div>' : "") + '</div>';
      const anterior = $(track, '[aria-current="true"]');
      if (anterior) anterior.removeAttribute("aria-current");
      $(track, '[data-take="' + selecionado + '"]')?.setAttribute("aria-current", "true");
      controles();
    }

    function fonteAceita(item, id, novoInicio) {
      const media = fonte(id);
      const limite = Number(media.duracao);
      return media.url && Number.isFinite(limite) && novoInicio >= 0 &&
        novoInicio + (item.fim - item.inicio) * velocidade(item) <= limite + 0.001;
    }

    function trocar(indice, id, inicio = 0) {
      const item = takes[indice];
      if (!item || item.tipo !== "clipe" || sincronizado || pendenteEscolha || aplicando) return;
      if (!fonteAceita(item, id, inicio)) {
        mensagem("O clipe selecionado precisa cobrir toda a duração do take.", true);
        return;
      }
      selecionado = indice;
      atualizar([[indice, { fonte: id, entrada: round(inicio), revisar: false }]]);
    }

    function sugerir(indice) {
      const item = takes[selecionado];
      const candidato = item.candidatos?.[indice];
      if (candidato) trocar(selecionado, candidato.fonte, candidato.entrada || 0);
    }

    function proximaSugestao() {
      const item = takes[selecionado];
      const candidatas = item.candidatos || [];
      if (!candidatas.length) return;
      const atual = candidatas.findIndex((c) => c.fonte === item.fonte && Math.abs(c.entrada - entrada(item)) < 0.001);
      for (let passo = 1; passo <= candidatas.length; passo++) {
        const c = candidatas[(atual + passo) % candidatas.length];
        if (fonteAceita(item, c.fonte, c.entrada || 0)) {
          trocar(selecionado, c.fonte, c.entrada || 0);
          return;
        }
      }
      mensagem("Nenhuma sugestão cobre a duração deste take.", true);
    }

    function slip(indice, valor) {
      const item = takes[indice];
      if (sincronizado || !Number.isFinite(valor)) return;
      const limite = (fonte(item.fonte).duracao || 0) - (item.fim - item.inicio) * velocidade(item);
      if (limite < -0.001 || valor < 0 || valor > limite + 0.001) {
        mensagem("A entrada precisa deixar espaço para todo o take dentro da fonte.", true);
        return;
      }
      atualizar([[indice, { entrada: round(valor) }]]);
    }

    const palavras = [...new Set(dados.palavras.map((p) => p.inicio))].sort((a, b) => a - b);

    function pontoCorte(indice, valor) {
      const antes = takes[indice];
      const depois = takes[indice + 1];
      if (!depois || !Number.isFinite(valor)) return null;
      const umQuadro = 1 / fps;
      let minimo = antes.inicio + umQuadro;
      let maximo = depois.fim - umQuadro;
      if (antes.tipo === "clipe") {
        const duracao = fonte(antes.fonte).duracao;
        if (Number.isFinite(duracao)) maximo = Math.min(maximo, antes.inicio + (duracao - entrada(antes)) / velocidade(antes));
      }
      if (depois.tipo === "clipe" && !sincronizado) {
        const duracao = fonte(depois.fonte).duracao;
        if (Number.isFinite(duracao)) minimo = Math.max(minimo, depois.fim - (duracao - entrada(depois)) / velocidade(depois));
      }
      if (minimo > maximo) return null;
      const alvo = clamp(valor, minimo, maximo);
      let a = 0;
      let b = palavras.length;
      while (a < b) {
        const i = (a + b) >> 1;
        if (palavras[i] < alvo) a = i + 1;
        else b = i;
      }
      if ($(raiz, "[data-snap]").checked) {
        const proximas = [palavras[a - 1], palavras[a]].filter((x) => x >= minimo && x <= maximo).sort(
          (x, y) => Math.abs(x - alvo) - Math.abs(y - alvo)
        );
        if (proximas.length && Math.abs(proximas[0] - alvo) <= Math.min(0.35, 12 / zoom)) return proximas[0];
      }
      return round(alvo);
    }

    function moverCorte(indice, ponto) {
      if (ponto == null) {
        mensagem("As fontes dos dois takes precisam ter margem para mover este corte.", true);
        return;
      }
      const direita = { inicio: ponto };
      if (sincronizado && takes[indice + 1].tipo === "clipe") direita.entrada = ponto;
      atualizar([[indice, { fim: ponto }], [indice + 1, direita]]);
    }

    const bloco = (inicio, fim) => ' style="left:' + (Number(inicio) * zoom) + 'px;width:' +
      (Math.max(0, Number(fim) - Number(inicio)) * zoom) + 'px"';
    const marcaTempo = (n) => '<span class="ed-marca" style="left:' + (n * zoom) + 'px">' + tempo(n) + '</span>';

    function desenho() {
      track.style.width = Math.max(1, total * zoom) + "px";
      const marcas = [];
      const passo = [1, 2, 5, 10, 15, 30, 60, 120, 300, 600].find((s) => s * zoom >= 72) || 600;
      for (let t = 0; t <= total; t += passo) marcas.push(marcaTempo(t));
      $(track, ".ed-ruler").innerHTML = marcas.join("");
      $(track, ".ed-track-video").innerHTML = takes.map((item, i) => {
        const src = fonte(item.fonte);
        const quadro = item.fonte === originais[i].fonte && Math.abs(entrada(item) - entrada(originais[i])) < 0.001 ?
          dados.miniaturas[item.id]?.take || src.miniatura : src.miniatura;
        const rotulo = 'Take ' + (i + 1) + ' · ' + (src.nome || item.template || item.fonte || "Sem fonte");
        return '<div class="ed-take-slot"' + bloco(item.inicio, item.fim) +
          '><button type="button" class="ed-take' + (item.revisar ? " revisar" : "") + '" data-take="' + i + '"' +
          (i === selecionado ? ' aria-current="true"' : "") + ' title="' + esc(rotulo) + '" aria-label="' +
          esc(rotulo + (item.revisar ? " · Revisar" : "")) + '">' + img(quadro, "ed-frame") +
          '<span class="ed-take-num">' + (i + 1) + '</span>' + (src.imagem ? '<span class="ed-take-badge">' +
            (src.imagem === "ia" ? "IA" : "Sua imagem") + '</span>' : "") + '</button>' +
          (i + 1 < takes.length ? '<span class="ed-corte" data-corte="' + i + '" title="Arraste o corte"></span>' : "") + '</div>';
      }).join("");
      const partes = (lista, label) => lista.map((p) => '<span class="ed-intervalo"' +
        bloco(clamp(p.inicio, 0, total), clamp(p.fim, 0, total)) + ' title="' + esc(label(p)) + '">' +
        esc(label(p)) + '</span>').join("");
      $(track, ".ed-pars").innerHTML = partes(dados.paragrafos, (p) => "Parágrafo " + p.i);
      $(track, ".ed-track-leg").innerHTML = partes(tl.legendas?.ativas === false ? [] : dados.legendas, (l) => l.texto);
      $(track, ".ed-track-trilha").innerHTML = partes(tl.trilha || [], (t) =>
        (t.arquivo || "Trilha").split(/[/\\]/).pop() + (t.volume_db == null ? "" : " · " + t.volume_db + " dB"));
      playhead(posicao);
      onda();
    }

    function onda() {
      const canvas = $(track, ".ed-wave");
      const pontos = dados.onda?.pontos || [];
      const largura = Math.min(Math.ceil(total * zoom), scroll.clientWidth);
      const altura = canvas.clientHeight;
      if (largura < 1 || altura < 1) return;
      const fator = Math.min(devicePixelRatio || 1, 2);
      canvas.style.width = largura + "px";
      canvas.style.transform = "translateX(" + scroll.scrollLeft + "px)";
      canvas.width = largura * fator;
      canvas.height = altura * fator;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      ctx.scale(fator, fator);
      ctx.fillStyle = "#a393d8";
      for (let x = 0; x < largura && pontos.length; x += 2) {
        const t = (x + scroll.scrollLeft) / zoom - dados.atraso_audio;
        if (t < 0 || t >= dados.onda.duracao) continue;
        const amplitude = pontos[Math.floor(t / dados.onda.passo_s)] || 0;
        const alturaBarra = Math.max(1, Math.sqrt(amplitude) * (altura - 9));
        ctx.fillRect(x, (altura - alturaBarra) / 2, 1, alturaBarra);
      }
    }



    let quadroOnda = 0;
    function pedirOnda() {
      cancelAnimationFrame(quadroOnda);
      quadroOnda = requestAnimationFrame(onda);
    }
    scroll.addEventListener("scroll", pedirOnda, { passive: true, ...sinal });
    const tamanho = new ResizeObserver(pedirOnda);
    tamanho.observe(scroll);

    let gesto = null;
    let suprimirClique = false;
    track.addEventListener("pointerdown", (e) => {
      if (e.button !== 0 || pendenteEscolha || aplicando) return;
      const borda = e.target.closest("[data-corte]");
      const take = e.target.closest("[data-take]");
      if (!borda && (!take || !e.altKey || sincronizado)) return;
      const i = Number(borda?.dataset.corte ?? take.dataset.take);
      if (!borda && takes[i].tipo !== "clipe") return;
      gesto = { i, tipo: borda ? "corte" : "slip", id: e.pointerId, x: e.clientX, valor: null,
        origem: borda ? takes[i].fim : entrada(takes[i]), moveu: false };
      e.preventDefault();
      track.setPointerCapture(e.pointerId);
    }, sinal);
    track.addEventListener("pointermove", (e) => {
      if (!gesto || gesto.id !== e.pointerId) return;
      const delta = e.clientX - gesto.x;
      if (!gesto.moveu && Math.abs(delta) < 3) return;
      gesto.moveu = true;
      const item = takes[gesto.i];
      if (gesto.tipo === "corte") {
        gesto.valor = pontoCorte(gesto.i, gesto.origem + delta / zoom);
        guia.hidden = gesto.valor == null;
        guia.style.transform = "translateX(" + (gesto.valor * zoom) + "px)";
      } else {
        const maximo = (fonte(item.fonte).duracao || 0) - (item.fim - item.inicio) * velocidade(item);
        gesto.valor = maximo < 0 ? null : round(clamp(gesto.origem + delta * velocidade(item) / zoom, 0, maximo));
        if (gesto.valor != null) mensagem("Entrada em " + tempo(gesto.valor, true));
      }
    }, sinal);
    function terminarGesto(e) {
      if (!gesto || gesto.id !== e.pointerId) return;
      const atual = gesto;
      gesto = null;
      guia.hidden = true;
      if (!atual.moveu || e.type === "pointercancel") return;
      suprimirClique = true;
      setTimeout(() => { suprimirClique = false; }, 0);
      if (atual.tipo === "corte") moverCorte(atual.i, atual.valor);
      else if (atual.valor != null) slip(atual.i, atual.valor);
    }
    track.addEventListener("pointerup", terminarGesto, sinal);
    track.addEventListener("pointercancel", terminarGesto, sinal);

    let fonteArrastada = null;
    const tipoDrag = "application/x-studio-take";
    track.addEventListener("dragover", (e) => {
      const alvo = e.target.closest("[data-take]");
      if (!alvo || !fonteArrastada || takes[Number(alvo.dataset.take)].tipo !== "clipe") return;
      e.preventDefault();
      e.dataTransfer.dropEffect = "copy";
    }, sinal);
    track.addEventListener("drop", (e) => {
      const alvo = e.target.closest("[data-take]");
      if (!alvo || !fonteArrastada || e.dataTransfer.getData(tipoDrag) !== fonteArrastada) return;
      e.preventDefault();
      trocar(Number(alvo.dataset.take), fonteArrastada);
      galeria.close();
    }, sinal);

    function listarGaleria(filtro = "") {
      const busca = filtro.toLocaleLowerCase("pt-BR");
      const visiveis = Object.values(dados.fontes).filter((f) =>
        (f.nome + " " + f.id + " " + (f.origem || "")).toLocaleLowerCase("pt-BR").includes(busca));
      const lista = $(galeria, ".ed-galeria-itens");
      lista.innerHTML = visiveis.map((f) => '<button type="button" class="ed-galeria-item" draggable="true" data-fonte="' +
        esc(f.id) + '">' + img(f.miniatura) + '<span><strong>' + esc(f.nome) + '</strong><small>' +
        esc([f.origem, Number.isFinite(f.duracao) ? tempo(f.duracao) : ""].filter(Boolean).join(" · ")) +
        '</small></span></button>').join("") || '<p class="ed-nota">Nenhum clipe encontrado.</p>';
    }
    const buscaGaleria = $(galeria, "[data-gallery-search]");
    buscaGaleria.addEventListener("input", () => listarGaleria(buscaGaleria.value), sinal);
    galeria.addEventListener("dragstart", (e) => {
      const btn = e.target.closest("[data-fonte]");
      if (!btn) return;
      fonteArrastada = btn.dataset.fonte;
      e.dataTransfer.effectAllowed = "copy";
      e.dataTransfer.setData(tipoDrag, fonteArrastada);
      galeria.classList.add("arrastando");
    }, sinal);
    galeria.addEventListener("dragend", () => {
      fonteArrastada = null;
      galeria.classList.remove("arrastando");
    }, sinal);
    galeria.addEventListener("close", () => {
      fonteArrastada = null;
      galeria.classList.remove("arrastando");
      controle("gallery")?.focus();
    }, sinal);

    function avisoRascunho() {
      const blocoAviso = $(raiz, ".ed-rascunho");
      blocoAviso.hidden = !pendenteEscolha;
      if (!pendenteEscolha) return;
      const suporte = dados.rascunho.conflito ?
        "A timeline foi alterada depois que este rascunho foi salvo." : "Há um rascunho com alterações ainda não aplicadas.";
      blocoAviso.innerHTML = "<p>" + suporte + "</p><div class=\"ed-comandos\">" +
        (dados.rascunho.conflito ? "" : '<button class="os-button" data-ev="continuar">Continuar rascunho</button>') +
        '<button class="os-button" data-ev="descartar">Descartar rascunho</button></div>';
    }

    async function aplicar() {
      if (!temMudancas() || aplicando || pendenteEscolha) return;
      aplicando = true;
      atualizarSelecao();
      try {
        await fila.catch(() => {});
        clearTimeout(timer);
        const resposta = await request(rota + "/aplicar", corpo());
        base = resposta.base;
        versao = null;
        originais = takes.map((item) => ({ ...item }));
        alteracoes = {};
        salvas = "{}";
        desfazer = [];
        refazer = [];
        dados.rascunho = null;
        mensagem("Timeline aplicada. Render adicionado à fila.");
        acompanharRender(resposta.trabalho?.id);
      } catch (erro) {
        mensagem(erro.message, true);
      } finally {
        aplicando = false;
        atualizarSelecao();
      }
    }

    function acompanharRender(id) {
      if (!id) return;
      clearTimeout(renderTimer);
      async function consultar() {
        if (saindo) return;
        try {
          const resposta = await fetch("/api/trabalho/" + encodeURIComponent(id), { signal: navegador.signal });
          if (!resposta.ok) return;
          const tarefa = await resposta.json();
          if (tarefa.status === "ok") {
            const atual = await request(rota);
            dados.renders = atual.renders;
            if (modo === "render") ajustarMonitor(posicao);
            controles();
            if (!temMudancas()) mensagem("Render atualizado. Abra Render atual para conferir.");
          } else if (["na_fila", "rodando"].includes(tarefa.status)) {
            renderTimer = setTimeout(consultar, 1800);
          } else if (!temMudancas()) {
            mensagem("O render terminou com estado " + tarefa.status + ". Confira o acompanhamento.", true);
          }
        } catch (erro) {
          if (!saindo && !temMudancas()) mensagem(erro.message, true);
        }
      }
      renderTimer = setTimeout(consultar, 1800);
    }

    async function acao(id) {
      const arco = takes[selecionado];
      if (id === "play") reproduzir();
      if (id === "undo") historico(desfazer, refazer);
      if (id === "redo") historico(refazer, desfazer);
      if (id === "apply") await aplicar();
      if (id === "render") { modo = "render"; ajustarMonitor(posicao); }
      if (id === "source") { modo = "fonte"; ajustarMonitor(clamp(posicao, arco.inicio, arco.fim)); }
      if (id === "review") atualizar([[selecionado, { revisar: false }]]);
      if (id === "gallery") {
        buscaGaleria.value = "";
        listarGaleria();
        galeria.show();
        buscaGaleria.focus();
      }
      if (id === "close-gallery") galeria.close();
      if (id === "continuar" || id === "descartar") {
        if (!pendenteEscolha) return;
        if (id === "descartar") {
          if (!window.confirm("Descartar as alterações deste rascunho?")) return;
          const resposta = await request(rota + "/rascunho", { ...corpo(), alteracoes: {} });
          versao = resposta.rascunho?.versao ?? null;
          salvas = "{}";
          mensagem("Rascunho descartado");
        } else {
          alteracoes = dados.rascunho.alteracoes;
          reconstruir();
          desenho();
          mensagem("Rascunho carregado");
        }
        pendenteEscolha = false;
        avisoRascunho();
        atualizarSelecao();
      }
    }

    raiz.addEventListener("click", (e) => {
      if (suprimirClique) return;
      const btn = e.target.closest("button");
      if (btn?.disabled) return;
      if (btn?.dataset.ev) acao(btn.dataset.ev).catch((erro) => mensagem(erro.message, true));
      else if (btn?.dataset.take != null) selecionar(Number(btn.dataset.take), true);
      else if (btn?.dataset.sugestao != null) sugerir(Number(btn.dataset.sugestao));
      else if (btn?.dataset.fonte) {
        trocar(selecionado, btn.dataset.fonte);
        if (!status.classList.contains("ed-erro")) galeria.close();
      } else if (e.target.closest(".ed-ruler")) {
        const tempoAlvo = clamp((e.clientX - track.getBoundingClientRect().left) / zoom, 0, total);
        const indice = takes.findIndex((item) => item.fim > tempoAlvo);
        if (indice >= 0) selecionado = indice;
        atualizarSelecao();
        ajustarMonitor(tempoAlvo, false);
      }
    }, sinal);

    raiz.addEventListener("input", (e) => {
      if (!e.target.hasAttribute("data-zoom")) return;
      const proporcao = (scroll.scrollLeft + scroll.clientWidth / 2) / zoom;
      zoom = Number(e.target.value);
      desenho();
      scroll.scrollLeft = Math.max(0, proporcao * zoom - scroll.clientWidth / 2);
    }, sinal);
    raiz.addEventListener("change", (e) => {
      const campo = e.target.dataset.campo;
      if (!campo || e.target.value === "") return;
      if (campo === "entrada") slip(selecionado, e.target.valueAsNumber);
      if (campo === "movimento") atualizar([[selecionado, { movimento: e.target.value }]]);
      if (campo === "duracao" || campo === "corte") {
        const valor = e.target.valueAsNumber + (campo === "duracao" ? takes[selecionado].inicio : 0);
        moverCorte(selecionado, pontoCorte(selecionado, valor));
      }
      $(inspetor, '[data-campo="' + campo + '"]')?.focus();
    }, sinal);

    raiz.addEventListener("keydown", (e) => {
      if (galeria.open && e.key === "Escape") { galeria.close(); return; }
      if (e.target.closest("input, select, textarea, [contenteditable], dialog") || e.altKey) return;
      const tecla = e.key.toLowerCase();
      if ((e.ctrlKey || e.metaKey) && tecla === "z") {
        e.preventDefault();
        if (e.shiftKey) historico(refazer, desfazer);
        else historico(desfazer, refazer);
      } else if ((e.ctrlKey || e.metaKey) && tecla === "y") {
        e.preventDefault();
        historico(refazer, desfazer);
      } else if (!e.ctrlKey && !e.metaKey) {
        if (tecla === " " && (!e.target.closest("button, a") || e.target.closest("[data-take]"))) {
          e.preventDefault();
          reproduzir();
        }
        if (tecla === "arrowleft" || tecla === "arrowright") {
          e.preventDefault();
          selecionar(selecionado + (tecla === "arrowleft" ? -1 : 1), true, true);
        }
        if (tecla === "t") { e.preventDefault(); proximaSugestao(); }
      }
    }, sinal);

    function rascunhoPendente() {
      return pendenteEscolha || gravando || aplicando || temMudancas();
    }
    window.addEventListener("beforeunload", (e) => {
      if (raiz.isConnected && rascunhoPendente()) {
        e.preventDefault();
        e.returnValue = "";
      }
    }, sinal);
    window.addEventListener("hashchange", (e) => {
      if (!raiz.isConnected || location.hash === hashInicial) return;
      if (rascunhoPendente() && !window.confirm("Há um rascunho ainda não aplicado. Sair do editor?")) {
        e.stopImmediatePropagation();
        history.replaceState(null, "", hashInicial);
        return;
      }
      saindo = true;
      if (!aplicando) persistir();
    }, { capture: true, ...sinal });

    const desmontar = new MutationObserver(() => {
      if (raiz.isConnected) return;
      saindo = true;
      if (!aplicando) persistir();
      navegador.abort();
      tamanho.disconnect();
      desmontar.disconnect();
      cancelAnimationFrame(videoClock);
      cancelAnimationFrame(quadroOnda);
      clearTimeout(renderTimer);
      video.pause();
    });
    desmontar.observe(raiz.parentNode, { childList: true });

    avisoRascunho();
    desenho();
    atualizarSelecao();
    ajustarMonitor(0);
    raiz.focus({ preventScroll: true });
  }

  window.StudioEdicao = { edicao };
})();
