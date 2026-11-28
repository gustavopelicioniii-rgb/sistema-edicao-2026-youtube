"use strict";
(() => {
  const climas = ["tensa", "épica", "calma", "alegre", "misteriosa", "emocional", "corporativa", "documental"];
  const $ = (alvo, sel) => alvo.querySelector(sel);
  const h = (text) => String(text ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[c]);
  const nomeClima = (clima) => clima ? clima[0].toLocaleUpperCase("pt-BR") + clima.slice(1) : "Sem clima";
  const opcoes = (lista, ativo = "", label = "Todos os climas") =>
    '<option value="">' + h(label) + '</option>' + lista.map((clima) =>
      '<option value="' + h(clima) + '"' + (clima === ativo ? " selected" : "") + ">" + h(nomeClima(clima)) + "</option>").join("");
  const opcaoDeclarada = '<option value="">Desconhecido</option><option value="sim">Sim</option><option value="nao">Não</option>';
  const status = '<p class="st-status" role="status" aria-live="polite"></p>';
  const token = () => document.querySelector('meta[name="fv-token"]')?.content || "";

  function layout(alvo, html) {
    const painel = document.createElement("section");
    painel.className = "st-painel";
    painel.innerHTML = html;
    alvo.replaceChildren(painel);
    return painel;
  }

  async function api(query = "", dados) {
    return ler(await fetch("/api/trilhas" + query, dados === undefined ? {} : {
      method: "POST",
      headers: {"Content-Type": "application/json", "X-FV-Token": token()},
      body: JSON.stringify(dados),
    }));
  }

  async function ler(resp) {
    const dados = await resp.json().catch(() => null);
    if (!resp.ok || !dados || dados.ok === false) {
      throw new Error(dados?.erro?.mensagem || dados?.erro || "A operação falhou (HTTP " + resp.status + ").");
    }
    return dados;
  }

  function mensagem(el, texto, erro = false) {
    el.textContent = texto;
    el.classList.toggle("st-erro", erro);
  }

  async function agir(form, tarefa) {
    const botao = $(form, 'button[type="submit"]');
    const msg = $(form, ".st-status");
    botao.disabled = true;
    form.setAttribute("aria-busy", "true");
    mensagem(msg, "Processando…");
    try {
      mensagem(msg, await tarefa());
    } catch (erro) {
      mensagem(msg, erro.message, true);
    } finally {
      botao.disabled = false;
      form.removeAttribute("aria-busy");
    }
  }

  function tempo(valor) {
    if (!(Number.isFinite(valor) && valor > 0)) return "—";
    const segundos = Math.round(valor);
    return Math.floor(segundos / 60) + ":" + String(segundos % 60).padStart(2, "0");
  }

  function linkOrigem(item) {
    if (!item.site) return h(item.origem || "Origem desconhecida");
    try {
      const url = new URL(item.site);
      if (["https:", "http:"].includes(url.protocol) && !url.username && !url.password) {
        return '<a href="' + h(url.href) + '" target="_blank" rel="noopener noreferrer">' + h(item.origem || "Ver origem") + "</a>";
      }
    } catch { /* origem de registros antigos pode não ter URL válida */ }
    return h(item.origem || "Origem desconhecida");
  }

  function player(area, item) {
    const elemento = $(area, "audio");
    const url = "/api/trilhas/previa/" + encodeURIComponent(item.id);
    const legenda = $(area, "[data-st-ouvindo]");
    if (elemento.dataset.url !== url) {
      elemento.src = url;
      elemento.dataset.url = url;
    }
    legenda.textContent = "Prévia · " + item.titulo;
    elemento.onerror = () => { legenda.textContent = "Prévia indisponível · " + item.titulo; };
    area.hidden = false;
    elemento.play().catch(() => {});
  }

  const htmlPlayer = '<div class="st-player" hidden><strong data-st-ouvindo>Prévia</strong>' +
    '<audio controls preload="none" aria-label="Prévia de até quinze segundos"></audio></div>';

  function htmlFaixas(items, comEscolha) {
    if (!items.length) return '<p class="st-vazio">Nenhuma trilha neste filtro.</p>';
    return '<ul class="st-faixas">' + items.map((i) => {
      const declarada = i.uso_comercial === true;
      const selo = declarada ? "OK para monetizar · declarado" : "Não usar em canal monetizado";
      const batida = i.bpm ? i.bpm + " BPM aprox." : "BPM —";
      const energia = i.energia ? "Energia " + i.energia + "/5" : "Energia —";
      return '<li><div class="st-faixa-nome"><b>' + h(i.titulo) + '</b><small>' +
        linkOrigem(i) + ' <span aria-hidden="true">·</span> ' + h(i.licenca || "Licença desconhecida") +
        "</small></div><div class=\"st-faixa-dados\"><span>" + h(nomeClima(i.clima)) + "</span><span>" +
        h([tempo(i.duracao_s), batida, energia].join(" · ")) + "</span></div>" +
        '<span class="st-selo' + (declarada ? " st-sim" : "") + '">' + h(selo) + "</span>" +
        '<div class="st-acoes"><button type="button" data-st-ouvir="' + h(i.id) + '">Ouvir</button>' +
        (comEscolha ? '<button type="button" data-st-usar="' + h(i.id) + '"' + (i.apta ? "" : " disabled") +
          ' aria-label="Selecionar ' + h(i.titulo) + '">Selecionar</button>' : "") + "</div></li>";
    }).join("") + "</ul>";
  }

  function lista(alvo, dados, aoSelecionar) {
    const filtro = $(alvo, "[data-st-lista-filtro]");
    const area = $(alvo, "[data-st-faixas]");
    const controle = $(alvo, ".st-player");
    const itens = dados.items;
    function exibir() {
      area.innerHTML = htmlFaixas(itens.filter((i) => !filtro.value || i.clima === filtro.value), Boolean(aoSelecionar));
    }
    filtro.addEventListener("change", exibir);
    area.addEventListener("click", (e) => {
      const botao = e.target.closest("[data-st-ouvir], [data-st-usar]");
      if (!botao) return;
      const item = itens.find((i) => i.id === (botao.dataset.stOuvir || botao.dataset.stUsar));
      if (!item) return;
      if (botao.dataset.stOuvir) player(controle, item);
      else if (aoSelecionar && item.apta) aoSelecionar(item);
    });
    exibir();
    return exibir;
  }

  async function biblioteca(alvo) {
    const painel = layout(alvo, '<header class="st-cabecalho"><h2>Trilhas</h2><p>Importe áudio local e registre as condições de uso.</p></header>' +
      '<div class="st-colunas"><section class="st-cartao"><h3>Importar trilha</h3><form data-st-importar>' +
      '<label class="st-drop" tabindex="0"><span>Arraste um áudio ou escolha um arquivo</span>' +
      '<small>MP3, WAV, M4A ou FLAC · até 100 MB</small><input type="file" name="audio" accept=".mp3,.wav,.m4a,.flac" required></label>' +
      '<p class="st-arquivo" data-st-arquivo></p><div class="st-form-campos">' +
      '<label>Título<input name="titulo" maxlength="150" placeholder="Nome do arquivo"></label>' +
      '<label>Origem<input name="origem" list="st-origens" maxlength="100" required><datalist id="st-origens"></datalist></label>' +
      '<label>Licença<input name="licenca" maxlength="260" required placeholder="Nome ou condições informadas"></label>' +
      '<label>Uso comercial<select name="uso_comercial">' + opcaoDeclarada + '</select></label>' +
      '<label>Clima<select name="clima" required>' + opcoes(climas, "", "Selecione") + '</select></label>' +
      '<label>Energia<select name="energia">' + [1, 2, 3, 4, 5].map((i) =>
        '<option' + (i === 3 ? " selected" : "") + ">" + i + "</option>").join("") + '</select></label>' +
      '<label>Autor<input name="autor" maxlength="150"></label><label>Exige atribuição<select name="atribuir">' +
      opcaoDeclarada + '</select></label><label class="st-largo">Link da origem<input name="site" type="url" maxlength="600"></label>' +
      '<label class="st-largo">Texto exigido para os créditos<textarea name="credito" rows="2" maxlength="450"></textarea></label>' +
      '</div><button type="submit" class="st-primario">Importar áudio</button>' + status + '</form>' +
      '<details><summary>Onde encontrar trilhas</summary><p>Baixe pelo site e registre a licença daquela faixa antes de importar.</p>' +
      '<ul><li><a href="https://studio.youtube.com/" target="_blank" rel="noopener noreferrer">YouTube Studio · Biblioteca de áudio</a></li>' +
      '<li><a href="https://mixkit.co/free-stock-music/" target="_blank" rel="noopener noreferrer">Mixkit Music</a></li>' +
      '<li><a href="https://pixabay.com/music/" target="_blank" rel="noopener noreferrer">Pixabay Music</a></li></ul>' +
      '<p>Guarde a origem e a licença para eventual reivindicação de Content ID.</p></details></section>' +
      '<section class="st-cartao"><div class="st-cabecalho-lista"><h3>Biblioteca sonora</h3><label>Clima' +
      '<select data-st-lista-filtro>' + opcoes(climas) + '</select></label></div>' + htmlPlayer +
      '<div data-st-faixas><p class="st-vazio">Carregando trilhas…</p></div></section></div>');
    const form = $(painel, "form");
    const info = $(form, "[data-st-arquivo]");
    const drop = $(form, ".st-drop");
    const input = form.elements.audio;
    const limite = 100 * 1024 * 1024;
    function arquivo() {
      const faixa = input.files[0];
      const erro = faixa?.size > limite ? "O áudio passa de 100 MB." : "";
      input.setCustomValidity(erro);
      mensagem(info, erro || (faixa ? faixa.name : ""), Boolean(erro));
    }
    input.addEventListener("change", arquivo);
    drop.addEventListener("keydown", (e) => {
      if (e.target === drop && ["Enter", " "].includes(e.key)) { e.preventDefault(); input.click(); }
    });
    for (const evento of ["dragover", "dragleave", "drop"]) {
      drop.addEventListener(evento, (e) => {
        e.preventDefault();
        drop.classList.toggle("st-arrastando", evento === "dragover");
        if (evento !== "drop") return;
        if (e.dataTransfer.files.length !== 1) {
          mensagem(info, "Arraste um áudio por vez para preencher seus metadados.", true);
          return;
        }
        input.files = e.dataTransfer.files;
        arquivo();
      });
    }
    try {
      const dados = await api();
      if (!painel.isConnected) return;
      $(form, "datalist").innerHTML = dados.origens.map((v) => '<option value="' + h(v) + '"></option>').join("");
      const atualizar = lista(painel, dados);
      form.addEventListener("submit", (e) => {
        e.preventDefault();
        agir(form, async () => {
          const file = input.files[0];
          if (!file || file.size > limite) throw new Error("Selecione um áudio de até 100 MB.");
          const campos = Object.fromEntries(new FormData(form));
          const flag = (v) => v === "" ? null : v === "sim";
          const {audio, ...metadados} = {...campos, arquivo: file.name, energia: Number(campos.energia),
            uso_comercial: flag(campos.uso_comercial), atribuir: flag(campos.atribuir)};
          const bytes = new TextEncoder().encode(JSON.stringify(metadados));
          const header = btoa(String.fromCharCode(...bytes));
          if (header.length > 8192) throw new Error("Reduza o texto dos metadados da trilha.");
          const rsp = await ler(await fetch("/api/trilhas/importar", {
            method: "POST",
            headers: {"X-FV-Token": token(), "Content-Type": "application/octet-stream", "X-Studio-Trilha-Meta": header},
            body: file,
          }));
          dados.items.push(rsp.item);
          dados.items.sort((a, b) => a.titulo.localeCompare(b.titulo, "pt-BR"));
          $(painel, "[data-st-lista-filtro]").value = rsp.item.clima;
          atualizar();
          form.reset();
          arquivo();
          return "Trilha importada.";
        });
      });
    } catch (erro) {
      $(painel, "[data-st-faixas]").textContent = erro.message;
      $(form, "button").disabled = true;
    }
  }

  async function canal(alvo, perfil) {
    const painel = layout(alvo, '<div class="st-cartao"><h3>Trilha</h3><p class="st-vazio" role="status">Carregando preferências…</p></div>');
    const cartao = $(painel, ".st-cartao");
    try {
      const dados = await api("?" + new URLSearchParams({perfil}));
      if (!painel.isConnected) return;
      const cfg = dados.perfil;
      cartao.innerHTML = '<h3>Trilha</h3><form><fieldset><legend>Climas preferidos</legend><div class="st-checks">' +
        climas.map((c) => '<label><input type="checkbox" name="climas" value="' + h(c) + '"' +
          (cfg.climas.includes(c) ? " checked" : "") + "> " + h(nomeClima(c)) + "</label>").join("") +
        '</div></fieldset><div class="st-form-campos"><label>Volume da trilha (dB)<input name="volume_db" type="number" ' +
        'min="-26" max="-12" step="any" value="' + h(Math.max(-26, Math.min(-12, cfg.volume_db))) + '" required></label>' +
        '<label>Intensidade do ducking<input name="ducking_intensidade" type="number" min="1" max="20" step="any" value="' +
        h(cfg.ducking_intensidade) + '" required><small>1 desativa a redução durante a voz.</small></label>' +
        '<label class="st-largo">Troca de música<select name="modo"><option value="video">Uma música por vídeo</option>' +
        '<option value="paragrafos">Trocar em parágrafos longos</option></select></label></div>' +
        '<button type="submit" class="st-primario">Salvar trilha do canal</button>' + status + '</form>';
      const form = $(cartao, "form");
      form.elements.modo.value = cfg.modo;
      form.addEventListener("submit", (e) => {
        e.preventDefault();
        agir(form, async () => {
          const campos = new FormData(form);
          await api("", {acao: "configurar_perfil", perfil, climas: campos.getAll("climas"), modo: campos.get("modo"),
            volume_db: Number(campos.get("volume_db")), ducking_intensidade: Number(campos.get("ducking_intensidade"))});
          return "Preferências salvas.";
        });
      });
    } catch (erro) {
      $(cartao, ".st-vazio").textContent = erro.message;
    }
  }

  async function episodio(alvo, nome) {
    const painel = layout(alvo, '<div class="st-cartao"><h3>Trocar música</h3><p class="st-vazio" role="status">Carregando trilhas…</p></div>');
    const cartao = $(painel, ".st-cartao");
    try {
      const dados = await api("?" + new URLSearchParams({episodio: nome}));
      if (!painel.isConnected) return;
      const anterior = dados.episodio;
      const emUso = [...new Set(anterior.trilha.map((t) => t.titulo).filter(Boolean))].join(", ");
      cartao.innerHTML = '<div class="st-cabecalho-lista"><h3>Trocar música</h3><label>Clima da biblioteca<select data-st-lista-filtro>' +
        opcoes(climas, anterior.trilha_clima) + '</select></label></div><p>Em uso · <span data-st-em-uso>' + h(emUso || "Sem trilha identificada") +
        '</span></p>' + htmlPlayer + '<div data-st-faixas></div><form><div class="st-acoes st-aplicar"><span data-st-escolha></span>' +
        '<button type="button" data-st-automatica>Escolha automática</button><button type="submit" class="st-primario">Aplicar</button></div>' + status + '</form>';
      const form = $(cartao, "form");
      const escolha = $(form, "[data-st-escolha]");
      let selecionada = dados.items.find((i) => i.id === anterior.trilha_id) || null;
      const mostrar = () => { escolha.textContent = selecionada ? "Selecionada · " + selecionada.titulo : "Seleção automática"; };
      lista(cartao, dados, (item) => { selecionada = item; mostrar(); });
      $(form, "[data-st-automatica]").addEventListener("click", () => { selecionada = null; mostrar(); });
      mostrar();
      form.addEventListener("submit", (e) => {
        e.preventDefault();
        agir(form, async () => {
          const rsp = await api("", {acao: "aplicar", episodio: nome, trilha_id: selecionada?.id || null});
          $(cartao, "[data-st-em-uso]").textContent =
            [...new Set(rsp.trilha.map((t) => t.titulo).filter(Boolean))].join(", ") || "Sem trilha identificada";
          alvo.dispatchEvent(new CustomEvent("studio:trilha-aplicada", {bubbles: true, detail: rsp}));
          return rsp.trabalho ? "Exportação adicionada à fila." : "Escolha de trilha salva.";
        });
      });
    } catch (erro) {
      $(cartao, ".st-vazio").textContent = erro.message;
    }
  }

  function campoNovo(valor = "") {
    return '<label>Clima da trilha<select name="trilha_clima">' + opcoes(climas, valor, "Automático pelo canal e roteiro") + "</select></label>";
  }

  window.StudioTrilhas = {biblioteca, canal, episodio, campoNovo};
})();
