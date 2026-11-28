/* Story 2.7 — avisos de produção e previsão de imagens. */
"use strict";

(() => {
  const chaves = {
    som: "studio-qualidade-som",
    permissao: "studio-qualidade-permissao-pedida",
    alerta: "studio-qualidade-ultimo-alerta",
  };
  const etapas = {
    roteiro: "Roteiro", narracao: "Narração", midia: "Mídia", analisar: "Análise",
    timeline: "Montagem", render: "Renderização", thumbnail: "Thumbnail",
    publicacao: "Pacote de publicação", verificar: "Verificação", shorts: "Shorts",
  };
  const parciais = new Set(["roteiro", "narracao", "midia", "analisar", "timeline", "thumbnail", "publicacao"]);
  const fila = new Map();
  const memoria = new Map();
  const tituloBase = document.title;
  let contexto;
  let pedindo = false;

  function lerChave(chave) {
    try { return localStorage.getItem(chave) ?? memoria.get(chave); }
    catch { return memoria.get(chave); }
  }

  function gravarChave(chave, valor) {
    memoria.set(chave, valor);
    try { localStorage.setItem(chave, valor); } catch { /* armazenamento indisponível */ }
  }

  function somHabilitado() { return lerChave(chaves.som) !== "0"; }

  function prepararSom() {
    if (!somHabilitado() || !window.AudioContext) return;
    try {
      contexto ||= new window.AudioContext();
      if (contexto.state === "suspended") contexto.resume().catch(() => {});
    } catch { /* dispositivo sem saída de áudio */ }
  }

  function tocarSom(erro) {
    if (!somHabilitado() || !contexto || contexto.state !== "running") return;
    try {
      const inicio = contexto.currentTime;
      const ganho = contexto.createGain();
      const nota = contexto.createOscillator();
      nota.type = "sine";
      nota.frequency.setValueAtTime(erro ? 440 : 660, inicio);
      nota.frequency.setValueAtTime(erro ? 330 : 880, inicio + 0.12);
      ganho.gain.setValueAtTime(0.001, inicio);
      ganho.gain.exponentialRampToValueAtTime(0.12, inicio + 0.03);
      ganho.gain.exponentialRampToValueAtTime(0.001, inicio + 0.29);
      nota.connect(ganho).connect(contexto.destination);
      nota.onended = () => { nota.disconnect(); ganho.disconnect(); };
      nota.start(inicio);
      nota.stop(inicio + 0.3);
    } catch { /* falha do dispositivo sem efeito na produção */ }
  }

  async function solicitarPermissao() {
    const apiNotificacao = window.Notification;
    if (!apiNotificacao || apiNotificacao.permission !== "default" || pedindo) return;
    pedindo = true;
    gravarChave(chaves.permissao, "1");
    try { return await apiNotificacao.requestPermission(); }
    catch { return undefined; }
    finally { pedindo = false; }
  }

  function prepararProducao() {
    prepararSom();
    if (lerChave(chaves.permissao) !== "1") void solicitarPermissao();
  }

  function registrar(trabalho) {
    if (!trabalho?.id || trabalho.tipo !== "produzir" || !trabalho.episodio) return;
    fila.set(String(trabalho.id), { ativo: true, terminado: false });
    document.title = tituloBase;
  }

  function mensagem(trabalho) {
    const nome = String(trabalho.titulo || trabalho.episodio).replace(/\s+/g, " ").trim().slice(0, 180);
    const etapa = Object.hasOwn(etapas, trabalho.etapa) ? etapas[trabalho.etapa] : null;
    if (trabalho.status === "erro") return ["✕ Erro — Studio OS", etapa ? "A produção parou em " + etapa : "A produção parou", nome];
    const parada = /\s--ate\s+([a-z]+)/.exec(trabalho.comando || "")?.[1];
    if (trabalho.status !== "ok" || parciais.has(trabalho.etapa) || parciais.has(parada)) return null;
    return ["✓ Pronto — Studio OS", "Vídeo pronto: " + nome, ""];
  }

  function avisar(trabalho, msg) {
    const [tituloAba, titulo, corpo] = msg;
    document.title = tituloAba;
    const apiNotificacao = window.Notification;
    if (!apiNotificacao || apiNotificacao.permission !== "granted") return;
    const identificador = String(trabalho.id) + ":" + trabalho.status;
    let recentes;
    try { recentes = JSON.parse(lerChave(chaves.alerta)) || []; } catch { recentes = []; }
    if (!Array.isArray(recentes)) recentes = [];
    if (recentes.includes(identificador)) return;
    gravarChave(chaves.alerta, JSON.stringify([...recentes.slice(-39), identificador]));
    const acompanhar = () => {
      location.hash = "#/producao/" + encodeURIComponent(trabalho.episodio);
      window.focus();
    };
    try {
      const n = new apiNotificacao(titulo, { body: corpo, tag: "studio-" + identificador });
      n.onclick = () => { n.close(); acompanhar(); };
      tocarSom(trabalho.status === "erro");
    } catch { /* permissão ou suporte pode mudar entre a consulta e a exibição */ }
  }

  function observar(trabalhos) {
    if (!Array.isArray(trabalhos)) return;
    const presentes = new Set();
    for (const t of trabalhos) {
      if (!t?.id || t.tipo !== "produzir" || !t.episodio) continue;
      const id = String(t.id);
      presentes.add(id);
      const anterior = fila.get(id);
      if (anterior?.terminado) continue;
      if (t.status === "na_fila" || t.status === "rodando") {
        fila.set(id, { ativo: true, terminado: false });
        continue;
      }
      if (t.status !== "ok" && t.status !== "erro" && t.status !== "cancelado") continue;
      fila.set(id, { ativo: false, terminado: true });
      const msg = anterior?.ativo ? mensagem(t) : null;
      if (msg) avisar(t, msg);
    }
    for (const [id, anterior] of fila.entries()) {
      if (!presentes.has(id) && anterior.terminado) fila.delete(id);
    }
  }

  function renderPreferencias(alvo) {
    if (!alvo) return;
    alvo.innerHTML = '<section class="sq-caixa"><h3>Avisos de produção</h3>' +
      '<label class="sq-check"><input type="checkbox" data-sq-som> Tocar um som ao concluir ou falhar</label>' +
      '<div class="sq-acoes"><button type="button" class="os-button" data-sq-permitir>Permitir notificações</button>' +
      '<span role="status" data-sq-status></span></div></section>';
    const som = alvo.querySelector("[data-sq-som]");
    const permitir = alvo.querySelector("[data-sq-permitir]");
    const status = alvo.querySelector("[data-sq-status]");
    som.checked = somHabilitado();
    const atualizar = () => {
      const p = window.Notification?.permission;
      permitir.hidden = p !== "default";
      status.textContent = p === "granted" ? "Notificações permitidas." : p === "denied" ?
        "Permissão bloqueada no navegador. Os avisos aparecem no título da aba." :
        p === "default" ? "A permissão é solicitada ao iniciar uma produção." : "Notificações indisponíveis neste navegador.";
    };
    som.addEventListener("change", () => {
      gravarChave(chaves.som, som.checked ? "1" : "0");
      prepararSom();
    });
    permitir.addEventListener("click", async () => { prepararSom(); await solicitarPermissao(); atualizar(); });
    atualizar();
  }

  function comTexto(tag, texto, classe) {
    const elemento = document.createElement(tag);
    elemento.textContent = texto;
    if (classe) elemento.className = classe;
    return elemento;
  }

  function montarPrevisao(alvo, { obterDados, observarEm = null, aoProduzirAgora, aoPlanejar } = {}) {
    if (!alvo || typeof obterDados !== "function") return null;
    alvo.classList.add("sq-previsao");
    alvo.setAttribute("aria-live", "polite");
    const fuso = new Intl.DateTimeFormat("pt-BR", {
      timeZone: "America/Sao_Paulo", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit",
    });
    const numeros = new Intl.NumberFormat("pt-BR");
    let ultima = 0;
    let timeout;
    let destruido = false;

    function botao(rotulo, fn) {
      const b = comTexto("button", rotulo, "os-button");
      b.type = "button";
      b.addEventListener("click", async () => {
        b.disabled = true;
        try { await fn(); }
        catch (e) {
          const msg = e?.message || "A ação falhou.";
          if (typeof toast === "function") toast(msg, true);
        } finally { b.disabled = false; }
      });
      return b;
    }

    function desenhar(r, dados) {
      const demanda = r.imagens_estimadas;
      const saldo = r.cabem_hoje;
      alvo.dataset.estado = r.excede ? "ambar" : r.estado;
      let mensagem;
      if (r.estado === "somente_usuario") mensagem = "A seleção usa imagens próprias, com demanda estimada de 0 imagens de IA.";
      else if (r.estado === "ia_indisponivel") mensagem = "Configure o Cloudflare Workers AI para consultar a capacidade do dia.";
      else if (r.estado === "automatico") mensagem = "A demanda de IA depende da cobertura do banco de vídeos" +
        (saldo == null ? "." : " · cabem ~" + numeros.format(saldo) + " imagens hoje.");
      else if (demanda != null) mensagem = "Este vídeo deve usar ~" + numeros.format(demanda) + " imagens de IA · " +
        (saldo == null ? "saldo indisponível." : "cabem ~" + numeros.format(saldo) + " hoje.");
      else mensagem = "Previsão indisponível para esta mistura.";
      alvo.replaceChildren(comTexto("p", mensagem, "sq-resumo"));
      if (!r.excede) return;

      const horario = r.sugerido_em ? new Date(r.sugerido_em) : null;
      const temHorario = horario && Number.isFinite(horario.valueOf());
      const depois = temHorario ? fuso.format(horario) + " (horário de Brasília)" : "o próximo reset da cota";
      const capacidade = r.capacidade_diaria;
      const cabeAposReset = capacidade == null || demanda <= capacidade;
      alvo.append(comTexto("p", "A cota de hoje pode acabar. O estúdio tentará completar a mídia com os bancos disponíveis."));
      if (temHorario) alvo.append(comTexto("p", cabeAposReset ? "Próximo reset da cota: " + depois + "." :
        "O reset em " + depois + " repõe capacidade para ~" + numeros.format(capacidade) + " imagens."));
      const acoes = comTexto("div", "", "sq-acoes");
      if (typeof aoProduzirAgora === "function") acoes.append(botao("Produzir mesmo assim", () => aoProduzirAgora(dados)));
      if (temHorario && typeof aoPlanejar === "function") {
        acoes.append(botao("Planejar produção após o reset", () => aoPlanejar({ ...dados, data: r.sugerido_em, fuso: r.fuso })));
      }
      if (acoes.childElementCount) alvo.append(acoes);
    }

    async function consultar() {
      if (destruido) return;
      const rodada = ++ultima;
      let dados;
      try {
        dados = obterDados();
        if (!dados?.canal && !dados?.episodio) {
          alvo.replaceChildren();
          return;
        }
        if (!alvo.firstChild) alvo.append(comTexto("p", "Calculando a previsão de imagens…"));
        alvo.setAttribute("aria-busy", "true");
        const r = await api("studio/qualidade", dados);
        if (rodada === ultima && !destruido && alvo.isConnected) desenhar(r, dados);
      } catch (e) {
        if (rodada === ultima && !destruido && alvo.isConnected) {
          delete alvo.dataset.estado;
          alvo.replaceChildren(comTexto("p", "Previsão de imagens indisponível. " + (e?.message || "")));
        }
      } finally {
        if (rodada === ultima && !destruido) alvo.removeAttribute("aria-busy");
      }
    }

    function atualizar() {
      clearTimeout(timeout);
      ultima++;
      timeout = setTimeout(consultar, 250);
    }

    observarEm?.addEventListener("input", atualizar);
    observarEm?.addEventListener("change", atualizar);
    void consultar();
    return {
      atualizar,
      destruir() {
        destruido = true;
        clearTimeout(timeout);
        observarEm?.removeEventListener("input", atualizar);
        observarEm?.removeEventListener("change", atualizar);
        alvo.removeAttribute("aria-busy");
      },
    };
  }

  window.StudioQualidade = { prepararProducao, registrar, observar, renderPreferencias, montarPrevisao };
})();
