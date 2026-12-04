"use strict";
async function telaNovo(alvo, ideiaId) {
  const [canais, cfg] = await Promise.all([carregarCanais(true), carregarConfig(true)]);
  if (!canais.length) {
    alvo.innerHTML = vazio("Nenhum canal", '<p>Crie um canal a partir de vídeos de referência em <a href="#/canais">Canais</a>.</p>');
    return;
  }
  const salvo = localStorage.getItem("fv-canal");
  const atual = canais.find((c) => c.nome === salvo) || canais[0];
  const avisos = [];
  if (cfg.codex_status === "chatgpt") {
    avisos.push(["verde", "GPT conectado", "A geração de roteiro usa sua conta ChatGPT via Codex. Você pode mudar o motor em “Motor e acabamento”."]);
  } else if (!cfg.ollama) {
    avisos.push(["vermelha", "Ollama parado", 'O roteiro padrão usa o Ollama local, que não está rodando: abra o app Ollama. Com ele parado, cole o seu roteiro e escolha outro provedor em “Motor e acabamento”.']);
  } else {
    avisos.push(["ambar", "Roteiro local", "O roteiro sai do Ollama (gemma3:4b, modelo pequeno que erra fatos). Para mais controle, cole o seu roteiro no campo “Seu roteiro”: aí o Ollama só escolhe as imagens e faz título, descrição e tags."]);
  }
  if (!cfg.chaves.PEXELS_API_KEY && !cfg.chaves.PIXABAY_API_KEY && !cfg.acervo_videos && !cfg.ia_imagens) {
    avisos.push(["vermelha", "Sem imagens", 'Sem chave do Pexels/Pixabay, sem imagens por IA da Cloudflare e com o acervo vazio, não há de onde tirar imagem. Veja <a href="#/config">Configuração</a> e <a href="#/bibliotecas">Bibliotecas</a>.']);
  } else if (!cfg.chaves.PEXELS_API_KEY && !cfg.chaves.PIXABAY_API_KEY && !cfg.acervo_videos && cfg.ia_imagens) {
    avisos.push(["ambar", "Só imagens IA", "Sem vídeo de banco nem acervo, todas as cenas vão ser imagens geradas pela Cloudflare (com movimento). Marque “conteúdo alterado ou sintético” no YouTube se parecerem reais."]);
  }
  const catalogo = await StudioUI.estilos();
  const escolhaEstilo = ideiaId?.startsWith("estilo/") ? ideiaId.slice("estilo/".length) : "";
  const estiloInicial = catalogo.some(([id]) => id === escolhaEstilo) ? escolhaEstilo : "";
  const campos = StudioUI.campos(catalogo, { estilo: estiloInicial });
  alvo.innerHTML = `<section class="sp-tela os-novo">
    <header class="sp-topo"><h1>Nova produção</h1><a class="os-button" href="#/videos">Central de produção</a></header>
    <form class="os-work-grid" id="form-novo"><div class="sp-pilha">
      <section class="sp-card"><h2>1. Canal e estilo</h2><div class="os-fields">
          <div class="campo"><label for="f-canal">Canal</label>
            <select id="f-canal">${canais.map((c) => `<option value="${esc(c.nome)}" ${c.nome === atual.nome ? "selected" : ""}>${esc(c.nome)}</option>`).join("")}</select></div>
          ${campos.estilo}
          <div class="campo"><label for="f-dur">Duração</label>
            <div class="duracao-linha"><input type="range" id="f-dur" min="1" max="20" step="0.5"><output id="o-dur" for="f-dur"></output></div></div>
        </div></section>
      <section class="sp-card"><h2>2. Conteúdo</h2>
          <label>Fonte do conteúdo<select id="f-modo"><option value="ia">A IA escreve</option><option value="texto">Meu roteiro</option><option value="audio">Meu roteiro + meu áudio</option><option value="chat">Colar do chat (Claude/ChatGPT)</option></select></label>
          <div class="os-novo-grupo" data-modo="chat"><label for="f-chat">Resposta inteira do chat</label>
            <textarea id="f-chat" rows="8" placeholder="Cole aqui a resposta do Claude ou do ChatGPT: roteiro, título, descrição e tags. O estúdio separa o texto narrado dos metadados."></textarea>
            <div class="barra-acoes"><button class="os-button" type="button" id="b-chat">Separar roteiro e metadados</button></div>
            <output id="o-chat" aria-live="polite"></output></div>
          <div class="os-novo-grupo" data-modo="ia"><label for="f-tema">Tema</label>
            <textarea id="f-tema" rows="2" placeholder="Ex.: por que os navios de carga não afundam"></textarea></div>
          <div class="os-novo-grupo" data-modo="texto"><label for="f-roteiro">Seu roteiro</label>
            <textarea id="f-roteiro" rows="5" placeholder="Primeiro parágrafo da narração...&#10;&#10;Segundo parágrafo...&#10;&#10;Terceiro parágrafo..."></textarea><label>Importar roteiro<input id="f-doc" type="file" accept=".txt,.docx"></label><output id="o-roteiro"></output></div>
          <div class="os-novo-grupo" data-modo="ia"><label for="f-ref">Referência · opcional · vídeo do YouTube para modelar o assunto</label>
            <input id="f-ref" type="url" placeholder="https://www.youtube.com/watch?v=..."></div>
          <div class="os-novo-grupo" data-modo="audio"><label>Narração própria<input id="f-audio" type="file" accept=".wav,.mp3,.m4a,audio/*"></label><audio controls hidden id="o-audio"></audio></div>
          <section class="os-novo-grupo" aria-labelledby="novo-material"><h3 id="novo-material">Material para este vídeo</h3><div id="novo-lote"></div></section>
        </section><section class="sp-card"><h2>3. Motor e acabamento</h2><div class="os-fields">${campos.motor}</div>
          <div class="os-fields">
            <label>Roteiro<select id="f-llm"><option value="">padrão do canal</option><option value="codex"${cfg.codex_status === "chatgpt" ? " selected" : ""}>GPT (conta ChatGPT)</option><option value="claude">Claude (API)</option><option value="claude-code">Claude Code (seu plano)</option><option value="ollama">Ollama (local)</option><option value="manual">manual</option></select></label>
            <label>Voz<select id="f-voz"><option value="">padrão do canal</option><option value="piper"${cfg.codex_status === "chatgpt" ? " selected" : ""}>Piper (provisória, local)</option><option value="windows">Windows (provisória)</option><option value="elevenlabs">ElevenLabs</option></select></label>
            <label>Parar depois de<select id="f-ate"><option value="">tudo</option><option value="roteiro">roteiro</option><option value="narracao">narração</option><option value="timeline">montagem</option></select></label>
            <label>Nome da pasta<input id="f-nome" placeholder="automático"></label>
          </div>
          <div class="os-fields">
            <label>Vídeo × imagens<select id="f-mist"><option value="">padrão do canal</option><option value="auto">automático (vídeo primeiro)</option><option value="0">só vídeo</option><option value="25">25% imagens</option><option value="30">30% imagens · 70% vídeo</option><option value="50">50% imagens · 50% vídeo</option><option value="75">75% imagens</option><option value="100">só imagens</option></select></label>
            <label>Imagens de onde<select id="f-orig"><option value="usuario_e_ia">suas + IA (Cloudflare)</option><option value="ia">só IA</option><option value="usuario">só as suas</option></select></label>
          </div>
          ${window.StudioTrilhas?.campoNovo() || ""}
          <div class="os-abertura-opcao">
            <label for="f-revisar-cenas"><input type="checkbox" id="f-revisar-cenas" checked> Revisar as cenas antes de exportar <small class="dim">(a produção para depois da montagem; você troca as imagens fracas e aprova)</small></label>
            <label for="f-revisar-abertura"><input type="checkbox" id="f-revisar-abertura" aria-describedby="f-revisar-abertura-ajuda"> Revisar abertura, título e capa antes da exportação</label>
            <p id="f-revisar-abertura-ajuda"></p>
          </div>
        </section></div><aside class="sp-card os-summary"><h2>Resumo da produção</h2><p id="resumo"></p>
        <p id="estimativa"></p><div id="novo-previsao"></div>
        ${avisos.map(([cor,rot,txt])=>`<div class="sp-aviso" data-cor="${cor}"><div><strong>${rot}</strong><p>${txt}</p></div></div>`).join("")}
        <button class="os-button primary" type="submit" id="b-rec">Produzir</button></aside></form></section>`;
  const form = $("#form-novo");
  const modo = () => $("#f-modo").value;
  // Colar do chat: o servidor separa o texto narrado (vai para "Seu roteiro") do título, descrição e tags
  let metadadosChat = null;
  async function separarChat() {
    const saida = $("#o-chat");
    try {
      const r = await api("colar-chat", { texto: $("#f-chat").value });
      $("#f-roteiro").value = r.roteiro;
      metadadosChat = { titulos: r.titulos, descricao: r.descricao, tags: r.tags };
      const partes = [`${r.paragrafos} parágrafos · ${r.palavras} palavras`];
      if (r.titulos.length) partes.push(`título: “${r.titulos[0]}”` + (r.titulos.length > 1 ? ` (+${r.titulos.length - 1})` : ""));
      if (r.descricao) partes.push("descrição");
      if (r.tags.length) partes.push(`${r.tags.length} tags`);
      if (r.capitulos.length) partes.push(`${r.capitulos.length} capítulos (o estúdio recalcula os tempos)`);
      saida.innerHTML = `<p>${esc(partes.join(" · "))}</p>` + r.avisos.map((a) => `<p class="dim">${esc(a)}</p>`).join("");
      if (!$("#f-tema").value && r.titulos[0]) $("#f-tema").value = r.titulos[0];
      $("#f-roteiro").dispatchEvent(new Event("input", { bubbles: true }));
    } catch (e) {
      metadadosChat = null;
      saida.textContent = e.message;
      toast(e.message, true);
    }
  }
  const revisaoAbertura = $("#f-revisar-abertura");
  let estiloRevisao, preferenciaRevisao = false;
  let reserva, audioEnviado, material = "";
  function reservar() {
    if (!reserva) {
      $("#f-canal").disabled=true;
      reserva=api("reservar",{canal:$("#f-canal").value,tema:$("#f-tema").value}).then(r=>{
        $("#f-nome").value=r.episodio;
        $("#f-nome").readOnly=true;
        return r;
      }).catch(err=>{reserva=null;$("#f-canal").disabled=false;throw err;});
    }
    return reserva;
  }
  const restaurar = (salva) => {
    if (reserva) return;
    reserva=Promise.resolve(salva);
    $("#f-canal").disabled=true;
    $("#f-nome").value=salva.episodio;
    $("#f-nome").readOnly=true;
  };
  function sincronizar() {
    for (const el of $$("[data-modo]",form)) el.hidden = el.dataset.modo !== modo() && !(el.dataset.modo==="texto" && ["audio","chat"].includes(modo()));
    $("#f-dur").disabled = $("#f-voz").disabled = modo()==="audio";
    $("#f-tema").required=modo()==="ia";
    $("#f-roteiro").required=modo()!=="ia";
    $("#f-ref").disabled=modo()!=="ia";
    $("#f-audio").required=modo()==="audio";
    const producaoCompleta = $("#f-ate").value === "";
    revisaoAbertura.checked = producaoCompleta && preferenciaRevisao;
    revisaoAbertura.disabled = !producaoCompleta;
    $("#f-revisar-abertura-ajuda").textContent = producaoCompleta
      ? "A exportação começa depois da sua aprovação no detalhe do vídeo."
      : "Disponível quando “Parar depois de” estiver em “tudo”.";
    const texto=$("#f-roteiro").value.trim();
    $("#o-roteiro").textContent=texto ? texto.split(/\n\s*\n/).length+" parágrafos · ≈ "+Math.ceil(texto.split(/\s+/).length/150)+" min" : "";
    const audio=$("#o-audio");
    $("#resumo").textContent=[$("#f-canal").value,form.elements.estilo.selectedOptions[0].textContent,modo()==="audio" ? (Number.isFinite(audio.duration)?fmtDur(audio.duration):"Duração do áudio") : $("#f-dur").value+" min",form.elements.motor.selectedOptions[0].textContent,revisaoAbertura.checked ? "Aprovação antes da exportação" : "",$("#f-revisar-cenas")?.checked && $("#f-ate")?.value === "" ? "Revisão das cenas" : "",material].filter(Boolean).join(" · ");
    $("#estimativa").textContent=form.elements.autorizar_ia.checked ? "Até "+form.elements.teto_chamadas.value+" chamadas autorizadas." : "Chamadas do diretor IA desautorizadas.";
  }
  form.addEventListener("input", (ev) => {
    if (ev.target === revisaoAbertura) preferenciaRevisao = revisaoAbertura.checked;
    sincronizar();
  });
  $("#o-audio").onloadedmetadata=sincronizar;
  $("#f-audio").onchange=() => {
    const player=$("#o-audio"), file=$("#f-audio").files[0];
    if (player.src) URL.revokeObjectURL(player.src);
    player.hidden=!file;
    if(file) player.src=URL.createObjectURL(file);
  };
  $("#b-chat").onclick = separarChat;
  $("#f-doc").onchange=async e => {
    const input=e.target, file=input.files[0]; if(!file)return;
    input.setCustomValidity("Importação em andamento.");
    try {$("#f-roteiro").value=/\.docx$/i.test(file.name)?(await StudioUI.arquivo("roteiro-docx",file)).texto:await file.text(); sincronizar();}
    catch(err){toast(err.message,true);} finally {input.setCustomValidity("");input.value="";}
  };
  if(window.StudioLote?.montar) window.StudioLote.montar($("#novo-lote"),{reservar, restaurar, chaveContexto:()=>$("#f-canal").value, obterEpisodio:async()=>(await reservar()).episodio, aoAtualizar:msg=>{material=String(msg);sincronizar();}});
  else $("#novo-lote").textContent="Envio em lote indisponível.";
  const mostrarDuracao = () => {
    const c = canais.find((x) => x.nome === $("#f-canal").value);
    const min = Number($("#f-dur").value);
    $("#o-dur").textContent = `${num(min)} min`;
    sincronizar();
  };
  let misturaManual = false;
  for (const seletor of ["#f-mist", "#f-orig"]) $(seletor).addEventListener("change", () => { misturaManual = true; });
  const trocarCanal = () => {
    const c = canais.find((x) => x.nome === $("#f-canal").value);
    localStorage.setItem("fv-canal", c.nome);
    $("#f-dur").value = c.estudio.duracao_alvo_min || 8;
    mostrarDuracao();
    aplicarEstilo();
  };
  function aplicarEstilo() {
    const estilo=form.elements.estilo.value;
    const perfil=estilo==="canal" ? canais.find(c=>c.nome===$("#f-canal").value)?.estilo_video : null;
    const estiloEfetivo = perfil?.id || estilo;
    if (estiloRevisao !== estiloEfetivo) {
      estiloRevisao = estiloEfetivo;
      preferenciaRevisao = ["explicador-visual", "documentario-arquivo", "documentario-vox"].includes(estiloEfetivo);
    }
    form.elements.motor.value=perfil?.motor || (estilo==="documentario-vox"?"claude-code":"algoritmo");
    form.elements.legenda.value=perfil?.legenda || StudioUI.presets[estilo]?.legenda || "canal";
    form.elements.autorizar_ia.checked=false;
    form.elements.teto_chamadas.value=perfil?.teto_chamadas ?? 0;
    if (!misturaManual) {
      const hibrido = ["explicador-visual", "documentario-arquivo", "documentario-vox"].includes(estiloEfetivo) && cfg.ia_imagens &&
        (cfg.chaves.PIXABAY_API_KEY || cfg.chaves.PEXELS_API_KEY || cfg.acervo_videos > 0);
      $("#f-mist").value = hibrido ? "30" : "";
      $("#f-orig").value = estiloEfetivo === "montagem-propria" ? "usuario" : hibrido ? "ia" : "usuario_e_ia";
    }
    sincronizar();
  }
  form.elements.estilo.onchange=aplicarEstilo;
  const marcarGaleria = StudioUI.ligarGaleria(form);
  $("#f-canal").addEventListener("change", trocarCanal);
  $("#f-canal").addEventListener("change", () => StudioUI.capaCanal(form, $("#f-canal").value));
  StudioUI.capaCanal(form, $("#f-canal").value);
  $("#f-dur").addEventListener("input", mostrarDuracao);
  if (!estiloInicial && cfg.codex_status === "chatgpt" && !atual.estilo_video?.id
    && Array.from(form.elements.estilo.options).some(o => o.value === "explicador-visual")) {
    form.elements.estilo.value = "explicador-visual";
  }
  marcarGaleria();
  trocarCanal();
  const idIdeia = escolhaEstilo ? "" : ideiaId || "";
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

  const misturaEnviada = () => $("#f-mist").value ? { imagens_pct: $("#f-mist").value, origem_imagens: $("#f-orig").value } : {};
  const dadosPrevisao = () => ({ canal: $("#f-canal").value, duracao: Number($("#f-dur").value),
    roteiro: modo()==="ia" ? "" : $("#f-roteiro").value, ...misturaEnviada() });
  const formNovo = $("#form-novo");
  async function produzir(aposReset = false) {
    const b = $("#b-rec");
    if (b.disabled || !formNovo.reportValidity()) return;
    if ($("#novo-lote").dataset.enviando) { toast("Aguarde o processamento do material.", true); return; }
    const ate = $("#f-ate").value;
    const revisar = ate === "" && revisaoAbertura.checked;
    window.StudioQualidade?.prepararProducao();
    b.disabled = true;
    try {
      if(modo()==="audio") {
        const ep=await reservar(), file=$("#f-audio").files[0];
        if(audioEnviado!==file){await StudioUI.arquivo("episodio/"+encodeURIComponent(ep.episodio)+"/narracao-arquivo",file); audioEnviado=file;}
      }
      const destino=reserva ? await reserva : null;
      const r = await api("produzir", {
        ...StudioUI.valores(form),
        ...dadosPrevisao(), tema: modo()==="ia" ? $("#f-tema").value : "", referencia: modo()==="ia" ? $("#f-ref").value : "", llm: $("#f-llm").value,
        voz: $("#f-voz").value, ate, revisar_abertura: revisar, revisar_cenas: ate === "" && !!$("#f-revisar-cenas")?.checked, nome: destino?.episodio || $("#f-nome").value, reserva: destino?.reserva, ideia: idIdeia, apos_reset: aposReset,
        trilha_clima: formNovo.elements.trilha_clima?.value,
        metadados: modo()==="chat" ? metadadosChat : undefined,
      });
      window.StudioQualidade?.registrar(r);
      toast(r.iniciar_em ? "Produção agendada após o reset da cota" : estado.ocupado ? "Entrou na fila" : "Gravando");
      location.hash = `#/${revisar ? "video" : "producao"}/${encodeURIComponent(r.episodio)}`;
    } catch (e) {
      toast(e.message, true);
      b.disabled = false;
    }
  }
  formNovo.addEventListener("submit", (ev) => { ev.preventDefault(); void produzir(); });
  window.StudioQualidade?.montarPrevisao($("#novo-previsao"), {
    obterDados: dadosPrevisao, observarEm: formNovo, aoProduzirAgora: () => produzir(), aoPlanejar: () => produzir(true),
  });
}

