"use strict";

(() => {
  // próprio deste módulo: ele carrega antes do app.js, e alguns links são montados já no carregamento
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const estados = {
    pronto: ["Pronto", "verde"], ok: ["Concluído", "verde"], concluido: ["Concluído", "verde"],
    aprovado: ["Aprovado", "verde"], aprovada: ["Aprovada", "verde"], publicado: ["Publicado", "verde"],
    agendado: ["Agendamento confirmado", "verde"], agendamento_confirmado: ["Agendamento confirmado", "verde"],
    rodando: ["Em execução", "azul"], produzindo: ["Em produção", "azul"], na_fila: ["Na fila", "azul"],
    enviado: ["Envio realizado", "azul"], processando: ["Processando", "azul"],
    planejado: ["Plano local", "ambar"], plano: ["Plano local", "ambar"], plano_local: ["Plano local", "ambar"],
    rascunho: ["Rascunho", "ambar"], pendente: ["Pendente", "ambar"], revisao: ["Em revisão", "ambar"],
    aguardando_revisao: ["Aguardando revisão", "ambar"], desatualizado: ["Desatualizado", "ambar"],
    erro: ["Erro", "vermelho"], falhou: ["Falhou", "vermelho"], cancelado: ["Cancelado", ""],
    incompleto: ["Incompleto", ""], editado: ["Edição manual", ""], vazio: ["Sem produção", ""],
    rejeitado: ["Rejeitado", "vermelho"], interrompido: ["Interrompido", "ambar"],
    proposto: ["Proposto", "ambar"], em_execucao: ["Em execução", "azul"], em_producao: ["Em produção", "azul"],
  };
  const provedores = { piper: "Piper", windows: "Windows", elevenlabs: "ElevenLabs", importado: "Importado",
    cloudflare: "Cloudflare", pexels: "Pexels", pixabay: "Pixabay", local: "Local" };
  const tons = { calendario: "vermelho", tendencias: "azul", nichos: "azul", roteiros: "azul", narracoes: "roxo",
    midia: "ambar", thumbnails: "roxo", analytics: "verde", custos: "ambar", automacoes: "ambar" };
  const icones = { calendario: "calendar", tendencias: "trend", nichos: "compass", roteiros: "file", narracoes: "mic",
    midia: "image", thumbnails: "image", analytics: "chart", custos: "database", automacoes: "bolt" };
  const icone = (rota) => window.StudioHome?.icon?.(icones[rota]) || "";
  const etapas = { pesquisa: "Pesquisa de tendências", tendencias: "Pesquisa de tendências", roteiro: "Agente de roteiro",
    midia: "Imagens e vídeos", imagens: "Geração de imagens", narracao: "Narração IA", analisar: "Análise", edicao: "Edição", thumb: "Thumbnail",
    timeline: "Montagem", render: "Renderização", thumbnail: "Thumbnail", publicacao: "Publicação YouTube",
    midia_final: "Seleção final de mídia",
    publicar: "Publicação YouTube", verificar: "Verificação", shorts: "Shorts" };
  const nomes = { roteiro: "Roteiros", narracao: "Narrações", midia: "Imagens e vídeos", thumbnail: "Thumbnail Studio" };
  const rotaEtapa = { roteiro: "roteiros", narracao: "narracoes", midia: "midia", thumbnail: "thumbnails" };
  const lista = (d, ...campos) => Array.isArray(d) ? d : campos.map((c) => d?.[c]).find(Array.isArray) || [];
  const titulo = (x) => x?.titulo || x?.tema || x?.nome || x?.slug || "";
  const slug = (x) => x?.nome || x?.slug || x?.episodio || "";
  const texto = (v) => esc(v ?? "—");
  const numeral = (v) => v == null || v === "" ? "—" : num(v);
  const etapaNome = (v) => Object.hasOwn(etapas, v) ? etapas[v] : v;
  const provedor = (v) => Object.hasOwn(provedores, v) ? provedores[v] : v;
  const semConfig = (s) => s?.configurado === false || s?.status === "nao_configurado" || s?.status === "sem_configuracao" ||
    s?.status === "sem_conexao" || s?.status === "sem_credencial" || s?.status === "desconectado";
  const busca = (p, q = {}) => {
    const params = new URLSearchParams();
    for (const [k, v] of Object.entries(q)) if (v != null && v !== "") params.set(k, v);
    return params.size ? p + "?" + params : p;
  };
  const dadosForm = (f) => Object.fromEntries(new FormData(f));
  const carregar = async (p) => {
    try { return { dados: await api(p) }; } catch (erro) { return { erro }; }
  };
  const detalhe = (nome) => "#/video/" + encodeURIComponent(nome);
  const caminhoEp = (nome) => "episodio/" + encodeURIComponent(nome);
  const situacao = (v, padrao = "Pendente") => {
    const [rotulo, cor] = Object.hasOwn(estados, v) ? estados[v] : [v || padrao, ""];
    return '<span class="sp-situacao" data-cor="' + cor + '">' + esc(rotulo) + '</span>';
  };
  function urlSegura(valor) {
    if (typeof valor !== "string" || !valor.trim()) return "";
    try {
      const u = new URL(valor, location.origin);
      if (!["https:", "http:"].includes(u.protocol) || u.username || u.password) return "";
      return u.origin === location.origin ? u.pathname + u.search + u.hash : u.href;
    } catch { return ""; }
  }
  function link(rotulo, href, classe = "", externo = false) {
    const url = urlSegura(href);
    if (!url) return "";
    const interno = href.startsWith("#/");
    return '<a class="sp-link ' + classe + '" href="' + esc(interno ? href : url) + '"' +
      (externo ? ' target="_blank" rel="noopener noreferrer"' : "") + '>' + esc(rotulo) + '</a>';
  }
  function arquivo(rotulo, href) {
    const url = urlSegura(href);
    return url ? '<a class="sp-botao" href="' + esc(url) + '" download>' + esc(rotulo) + '</a>' : "";
  }
  function botao(rotulo, attrs = "", principal = false) {
    return '<button type="button" class="sp-botao' + (principal ? ' sp-primario' : '') + '" ' + attrs + '>' + esc(rotulo) + '</button>';
  }
  const enviar = (rotulo) => '<button type="submit" class="sp-botao sp-primario">' + esc(rotulo) + '</button>';
  const acoes = (...items) => '<div class="sp-acoes">' + items.join("") + '</div>';
  function card(t, conteudo, controle = "") {
    return '<section class="sp-card"><header class="sp-card-topo"><h2>' + esc(t) + '</h2>' + controle + '</header>' + conteudo + '</section>';
  }
  function aviso(t, msg = "", acao = "", cor = "") {
    return '<div class="sp-aviso" data-cor="' + cor + '"><div><strong>' + esc(t) + '</strong>' +
      (msg ? '<p>' + esc(msg) + '</p>' : "") + '</div>' + acao + '</div>';
  }
  function resposta(r, vazio, msg = "", acao = "") {
    if (r.erro) return aviso("Falha ao carregar", r.erro.message, acao, "vermelho");
    if (semConfig(r.dados)) return aviso("Configuração necessária", r.dados?.mensagem || msg, acao, "ambar");
    return aviso(vazio, r.dados?.mensagem || msg, acao);
  }
  function tabela(cabecalhos, linhas) {
    return '<div class="sp-rolagem" role="region" aria-label="' + esc(cabecalhos.join(", ")) + '" tabindex="0"><table class="sp-tabela"><thead><tr>' +
      cabecalhos.map((c) => '<th scope="col">' + esc(c) + '</th>').join("") + '</tr></thead><tbody>' +
      linhas.map((l) => '<tr>' + l.map((v) => '<td>' + v + '</td>').join("") + '</tr>').join("") + '</tbody></table></div>';
  }
  function campos(camposLista) {
    return '<dl class="sp-dados">' + camposLista.filter(([, v]) => v != null && v !== "").map(([c, v]) =>
      '<div><dt>' + esc(c) + '</dt><dd>' + esc(v) + '</dd></div>').join("") + '</dl>';
  }
  function opcao(v, label, atual) {
    return '<option value="' + esc(v) + '"' + (String(atual ?? "") === String(v) ? " selected" : "") + '>' + esc(label) + '</option>';
  }
  function canaisOpcoes(canais, atual, rotulo = "Todos os canais") {
    return opcao("", rotulo, atual) + canais.map((c) => opcao(slug(c), c.nome_exibicao || c.titulo || slug(c), atual)).join("");
  }
  function tela(alvo, rota, nome, descricao, controles = "") {
    const s = document.createElement("section");
    s.className = "sp-tela";
    s.dataset.tom = tons[rota];
    s.innerHTML = '<header class="sp-topo"><div class="sp-titulo"><span class="sp-icone" aria-hidden="true">' + icone(rota) +
      '</span><div><h1>' + esc(nome) + '</h1><p>' + esc(descricao) + '</p></div></div>' + controles +
      '</header><div class="sp-corpo" aria-busy="true"><p class="sp-carregando" role="status">Carregando…</p></div>';
    alvo.replaceChildren(s);
    return $(".sp-corpo", s);
  }
  function exibir(s, html) {
    if (!s.isConnected) return false;
    s.innerHTML = html;
    s.setAttribute("aria-busy", "false");
    return true;
  }
  function ligacao(s, seletor, f, evento = "click") {
    $$(seletor, s).forEach((el, i) => el.addEventListener(evento, (e) => f(el, e, i)));
  }
  function recarregar(bot, f) {
    bot.disabled = true;
    Promise.resolve().then(f).catch((e) => toast(e.message, true)).finally(() => { bot.disabled = false; });
  }
  function agir(form, fn, sucesso) {
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      const bot = $("button[type=submit]", form);
      if (!bot || bot.disabled) return;
      const status = $(".sp-form-status", form);
      const dados = dadosForm(form);
      recarregar(bot, async () => {
        if (status) status.textContent = "Processando…";
        try {
          const r = await fn(dados, form);
          if (r?.ok === false || r?.status === "erro") throw new Error(r.erro?.mensagem || r.erro || r.mensagem || "A ação falhou.");
          if (status) status.textContent = "";
          await sucesso(r, form);
        } catch (erro) {
          if (status) status.textContent = erro.message;
          throw erro;
        }
      });
    });
  }
  const statusForm = '<p class="sp-form-status" role="status"></p>';
  const cfgLink = link("Abrir configurações", "#/config", "sp-botao");
  const novoLink = link("+ Novo vídeo", "#/novo", "sp-botao sp-primario");
  const bibliotecasLink = link("Abrir bibliotecas", "#/bibliotecas", "sp-botao");

  function filtroParam(param) {
    if (!param) return {};
    if (/(?:^|[?&])(?:canal|episodio|dias|periodo|de|ate)=/.test(param)) return Object.fromEntries(new URLSearchParams(param.replace(/^\?/, "")));
    return { param };
  }
  function data(valor, fuso, incluirHora = true) {
    if (!valor) return "—";
    const str = String(valor);
    if (/^\d{4}-\d{2}-\d{2}$/.test(str)) return str.split("-").reverse().join("/");
    const d = new Date(str.replace(" ", "T"));
    if (!Number.isFinite(d.valueOf())) return str;
    return new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", ...(incluirHora ? { timeStyle: "short" } : {}), timeZone: fuso }).format(d);
  }
  function duracao(seg) {
    if (seg == null || seg === "" || !Number.isFinite(Number(seg))) return "—";
    const n = Math.max(0, Math.round(Number(seg)));
    return n >= 60 ? Math.floor(n / 60) + " min " + (n % 60) + " s" : n + " s";
  }
  function moeda(valor, codigo) {
    if (valor == null || valor === "" || !Number.isFinite(Number(valor))) return "—";
    if (!/^[A-Z]{3}$/.test(codigo || "")) return numeral(valor);
    return new Intl.NumberFormat("pt-BR", { style: "currency", currency: codigo }).format(Number(valor));
  }
  function img(src, alt) {
    const u = urlSegura(src);
    return u ? '<img src="' + esc(u) + '" alt="' + esc(alt) + '" loading="lazy">' : "";
  }
  function midiaPlayer(src, categoria, alt = "") {
    const u = urlSegura(src);
    if (!u) return "";
    if (categoria === "imagem" || /\.(png|webp|jpe?g|gif)(?:[?#]|$)/i.test(u)) return img(u, alt);
    const tag = categoria === "audio" ? "audio" : "video";
    return '<' + tag + ' controls preload="metadata" src="' + esc(u) + '" aria-label="' + esc(alt) + '"></' + tag + '>';
  }

  async function producao(alvo, param, etapa, descricao, renderizar) {
    const rota = rotaEtapa[etapa];
    const extra = etapa === "midia" ? acoes(bibliotecasLink, novoLink) : novoLink;
    const s = tela(alvo, rota, nomes[etapa], descricao, extra);
    const [result, canalResult] = await Promise.all([carregar("episodios"), carregar("canais")]);
    const ep = lista(result.dados, "episodios");
    const canais = lista(canalResult.dados, "canais");
    if (!ep.length) {
      exibir(s, resposta(result, "Nenhum episódio disponível", "Crie um vídeo para começar.", novoLink));
      return;
    }
    const filtros = filtroParam(param);
    const epParam = ep.find((e) => slug(e) === (filtros.episodio || filtros.param));
    let canal = filtros.canal || (!epParam && ep.some((e) => e.perfil === filtros.param) ? filtros.param : "");
    let escolhido = epParam ? slug(epParam) : "";
    if (!exibir(s, '<div class="sp-grade-producao"><aside class="sp-card sp-seletor"><header class="sp-card-topo"><h2>Episódios</h2></header>' +
      '<div class="sp-filtros"><label>Canal<select name="canal">' +
      canaisOpcoes(canais.length ? canais : [...new Set(ep.map((e) => e.perfil).filter(Boolean))].map((nome) => ({ nome })), canal) +
      '</select></label><label>Buscar<input type="search" placeholder="Título do episódio"></label></div><div class="sp-episodios" aria-label="Episódios"></div></aside>' +
      '<div class="sp-entrega" aria-live="polite"></div></div>')) return;
    const box = $(".sp-entrega", s);
    const nav = $(".sp-episodios", s);
    const input = $("input[type=search]", s);
    let requisicao = 0;

    async function abrir(nome) {
      escolhido = nome;
      desenharLista(false);
      const versao = ++requisicao;
      if (!nome) {
        box.innerHTML = aviso("Selecione um episódio", "Use a lista ao lado para abrir a entrega.");
        return;
      }
      box.innerHTML = '<p class="sp-carregando" role="status">Carregando episódio…</p>';
      const atual = ep.find((e) => slug(e) === nome);
      try {
        const d = await api(caminhoEp(nome));
        if (versao !== requisicao || !box.isConnected) return;
        const ativa = ["rodando", "na_fila"].includes(d.trabalho?.status) || ["produzindo", "na_fila"].includes(d.status);
        const sub = document.createElement("div");
        sub.className = "sp-pilha";
        box.innerHTML = '<div class="sp-entrega-topo"><div><h2>' + esc(titulo(atual) || nome) + '</h2>' +
          acoes(d.perfil ? '<span class="sp-nota">' + esc(d.perfil) + '</span>' : "", situacao(d.trabalho?.status || d.status),
            botao("Atualizar", 'data-sp-recarregar'), link("Abrir episódio ↗", detalhe(nome), "sp-botao"),
            etapa === "midia" && !ativa ? '<button class="botao perigo" type="button" data-sp-excluir>Excluir vídeo</button>' : "") + '</div></div>';
        box.append(sub);
        ligacao(box, "[data-sp-recarregar]", () => abrir(nome));
        $("[data-sp-excluir]", box)?.addEventListener("click", (ev) => {
          StudioUI.excluirVideo(ev.currentTarget, nome, titulo(atual), () => {
            if (s.isConnected) return producao(alvo, param, etapa, descricao, renderizar);
          });
        });
        if (d.etapas?.[etapa]?.erro) sub.insertAdjacentHTML("afterbegin", aviso("Erro na etapa", d.etapas[etapa].erro, "", "vermelho"));
        const saida = document.createElement("div");
        saida.className = "sp-pilha";
        sub.append(saida);
        await renderizar(saida, d, nome, ativa, () => {
          if (saida.isConnected && versao === requisicao) return abrir(nome);
        }, canais.find((c) => slug(c) === d.perfil));
      } catch (e) {
        if (versao === requisicao && box.isConnected) box.innerHTML = aviso("Falha ao abrir episódio", e.message, link("Abrir episódio", detalhe(nome), "sp-botao"), "vermelho");
      }
    }

    function desenharLista(atualizarSelecao = true) {
      const termo = input.value.trim().toLocaleLowerCase("pt-BR");
      const visiveis = ep.filter((e) => (!canal || e.perfil === canal) &&
        (titulo(e) + " " + slug(e)).toLocaleLowerCase("pt-BR").includes(termo));
      nav.innerHTML = visiveis.map((e) => {
        const nome = slug(e);
        return '<button class="sp-ep" type="button" data-ep="' + esc(nome) + '" aria-pressed="' + (nome === escolhido) + '">' +
          (img(e.capa, "") || '<span class="sp-ep-marca" aria-hidden="true">' + icone(rota) + '</span>') +
          '<span><strong>' + esc(titulo(e)) + '</strong><small>' + esc(e.perfil || "Canal indefinido") + '</small></span></button>';
      }).join("") || '<p class="sp-nota sp-lista-vazia">Nenhum episódio encontrado.</p>';
      ligacao(nav, "[data-ep]", (el) => {
        abrir(el.dataset.ep);
        $$("[data-ep]", nav).find((b) => b.dataset.ep === escolhido)?.focus();
      });
      if (atualizarSelecao && !visiveis.some((e) => slug(e) === escolhido)) abrir(slug(visiveis[0]));
    }
    ligacao(s, "select[name=canal]", (el) => { canal = el.value; desenharLista(); }, "change");
    input.addEventListener("input", () => desenharLista());
    desenharLista(false);
    const primeiro = $("[data-ep]", nav);
    await abrir(escolhido || primeiro?.dataset.ep || "");
  }

  function acoesEtapa(s, nome, etapa, atualizar) {
    ligacao(s, "[data-sp-retomar]", (bot) => recarregar(bot, async () => {
      await api(caminhoEp(nome) + "/retomar", { de: etapa, ate: etapa, refazer: [etapa] });
      toast("Etapa adicionada à fila");
      await atualizar();
    }));
  }
  function painelRevisao(rev, etapa) {
    const r = lista(rev, "items").find((x) => x.etapa === etapa) || rev?.[etapa] || rev?.atual || rev;
    if (!r || !(r.status || r.estado || r.versao || r.atualizado || r.acao)) return "";
    const status = r.status || r.estado || r.acao;
    return acoes(situacao(status), r.versao ? '<span class="sp-nota">Versão ' + esc(r.versao) + '</span>' : "",
      r.quando || r.atualizado ? '<span class="sp-nota">' + esc(data(r.quando || r.atualizado)) + '</span>' : "",
      r.observacao ? '<span class="sp-nota">' + esc(r.observacao) + '</span>' : "");
  }
  function formAprovar() {
    return '<form class="sp-acoes" data-sp-aprovar><label>Nota de revisão<input name="nota" placeholder="Opcional"></label>' +
      enviar("Aprovar") + statusForm + '</form>';
  }
  function ligarAprovacao(s, nome, etapa, atualizar) {
    const f = $("[data-sp-aprovar]", s);
    if (!f) return;
    agir(f, (d) => api("studio/revisoes", { episodio: nome, etapa, acao: "aprovar", observacao: d.nota }), async () => {
      toast("Aprovação registrada");
      await atualizar();
    });
  }

  function roteiros(alvo, param) {
    return producao(alvo, param, "roteiro", "Revise o texto e aprove a versão que segue para narração.", async (s, d, nome, ativo, atualizar, canal) => {
      const [r, revisoes] = await Promise.all([carregar(busca("studio/roteiro", { episodio: nome })),
        carregar(busca("studio/revisoes", { episodio: nome }))]);
      if (!s.isConnected) return;
      const item = r.dados?.roteiro || r.dados || {};
      const original = typeof item.texto === "string" ? item.texto : "";
      let legado = "";
      if (!original && d.arquivos?.roteiro_txt && r.erro) {
        try {
          const res = await fetch(urlSegura(d.arquivos.roteiro_txt));
          if (res.ok) legado = await res.text();
        } catch { /* o link do arquivo continua disponível */ }
      }
      if (!s.isConnected) return;
      const historico = lista(item, "versoes", "historico", "revisoes");
      const sugestoes = [...new Set([...(d.roteiro?.titulos || []), ...(d.publicacao?.titulos_alternativos || [])])];
      const g = item.gancho || d.publicacao?.gancho;
      const ganchos = lista(item, "ganchos");
      const dependentes = lista(revisoes.dados, "items").filter((x) => x.etapa !== "roteiro" && x.status === "desatualizado");
      const notas = r.erro ? resposta(r, "", "", link("Abrir roteiro.txt", d.arquivos?.roteiro_txt, "sp-botao", true))
        : dependentes.length ? aviso("Entregas desatualizadas", dependentes.map((x) => etapaNome(x.etapa)).join(" · "), "", "ambar") : "";
      const editor = '<form class="sp-form" data-sp-roteiro><label>Texto do roteiro<textarea name="texto" rows="16" required spellcheck="true"' +
        (r.erro || ativo ? " readonly" : "") + '>' + esc(original || legado) + '</textarea></label><div class="sp-acoes"><span class="sp-nota" data-sp-contagem></span>' +
        (!r.erro && !ativo ? enviar("Salvar nova versão") : "") + '</div>' + statusForm + '</form>';
      const hooks = g || ganchos.length || sugestoes.length ? card("Ganchos e títulos",
        campos([["Fórmula", g?.formula], ["Nota do gancho", g?.nota != null ? numeral(g.nota) + "/100" : null],
          ["Nota anterior", g?.nota_original != null ? numeral(g.nota_original) + "/100" : null], ["Como melhorar", g?.como_melhorar]]) +
        ganchos.map((h) => '<blockquote>' + esc(h.texto || h.gancho || h) + '</blockquote>').join("") +
        (sugestoes.length ? '<ul class="sp-lista">' + sugestoes.map((t) => '<li>' + esc(t) + '</li>').join("") + '</ul>' : "")) : "";
      const fonte = item.fonte || item.origem || d.roteiro?.gerado?.provedor ||
        (item.versao > 0 ? "Revisões do Studio OS" : original || legado ? "Arquivo do episódio" : "");
      const versaoBase = !item.alterado_externamente && Number.isInteger(item.versao) ? { versao_base: item.versao } : {};
      exibir(s, card("Editor de roteiro",
        notas + campos([["Fonte", typeof fonte === "string" ? fonte : fonte?.nome], ["Versão", item.versao > 0 ? item.versao : null]]) + editor,
        botao(original || legado ? "Gerar outro roteiro" : "Gerar roteiro", 'data-sp-retomar' + (ativo ? ' disabled' : ''))) +
        '<div class="sp-divisao">' + card("Revisões",
          painelRevisao(revisoes.dados, "roteiro") + (!revisoes.erro && (original || legado) && !ativo ? formAprovar() : "") +
          (historico.length ? '<div class="sp-versoes">' + historico.map((v, i) =>
            '<details><summary>' + esc([v.versao != null ? "Versão " + v.versao : v.nome || "Revisão", v.criado || v.quando || v.criado_em].filter(Boolean).join(" · ")) +
            '</summary><pre>' + esc(v.texto || v.fonte || "") + '</pre>' +
            (!ativo && v.texto !== original && v.versao != null ?
              botao("Restaurar esta versão", 'data-sp-restaurar="' + i + '"') : "") + '</details>').join("") + '</div>' :
            aviso("Sem versões anteriores")) + (revisoes.erro ? resposta(revisoes, "") : "")) + hooks + '</div>');
      const form = $("[data-sp-roteiro]", s);
      const update = () => {
        const textoAtual = form.elements.texto.value.trim();
        const palavras = textoAtual ? textoAtual.split(/\s+/).length : 0;
        const ppm = Number(canal?.estudio?.palavras_por_minuto || item.palavras_por_minuto);
        $(".sp-contagem, [data-sp-contagem]", form).textContent = numeral(palavras) + " palavras" +
          (ppm > 0 && palavras ? " · aproximadamente " + duracao(palavras * 60 / ppm) : "");
      };
      form.elements.texto.addEventListener("input", update);
      update();
      agir(form, (v) => api("studio/roteiro", { episodio: nome, texto: v.texto, ...versaoBase }), async () => {
        toast("Versão de roteiro salva");
        await atualizar();
      });
      ligacao(s, "[data-sp-restaurar]", (bot) => recarregar(bot, async () => {
        await api("studio/roteiro", { episodio: nome, acao: "restaurar",
          versao: historico[Number(bot.dataset.spRestaurar)].versao, ...versaoBase });
        toast("Versão restaurada");
        await atualizar();
      }));
      acoesEtapa(s, nome, "roteiro", atualizar);
      ligarAprovacao(s, nome, "roteiro", atualizar);
    });
  }

  function narracoes(alvo, param) {
    return producao(alvo, param, "narracao", "Ouça a entrega, escolha a voz e acompanhe a aprovação do áudio.", async (s, d, nome, ativo, atualizar, canal) => {
      const [rr, cfg, rev] = await Promise.all([carregar(busca("studio/narracao", { episodio: nome })),
        carregar("config"), carregar(busca("studio/revisoes", { episodio: nome, etapa: "narracao" }))]);
      let meta = {};
      if (rr.erro && d.arquivos?.narracao) {
        try {
          const res = await fetch("/arquivo/" + encodeURIComponent(nome) + "/trabalho/narracao.json");
          if (res.ok) meta = await res.json();
        } catch { /* episódios importados podem ter só o WAV */ }
      }
      if (!s.isConnected) return;
      const n = { ...(d.etapas?.narracao || {}), ...meta, ...(rr.dados?.narracao || rr.dados || d.narracao || {}) };
      const audio = n.url || n.audio || d.arquivos?.narracao || d.arquivos?.audio || (n.status === "ok" ? "/arquivo/" + encodeURIComponent(nome) + "/narracao.wav" : "");
      const voz = n.voz?.voz || n.voz?.nome || (typeof n.voz === "string" ? n.voz : "");
      const chaves = cfg.dados?.chaves || {};
      const player = midiaPlayer(audio, "audio", "Prévia da narração");
      const provisionadas = lista(cfg.dados?.vozes_piper);
      const form = '<form class="sp-form" data-sp-narrar><div class="sp-filtros"><label>Provedor de voz<select name="provedor">' +
        opcao("", "Padrão do perfil") + opcao("piper", "Piper") + opcao("windows", "Windows") +
        (chaves.ELEVENLABS_API_KEY ? opcao("elevenlabs", "ElevenLabs") : "") + '</select></label>' +
        (!rr.erro && provisionadas.length ? '<label data-sp-modelos hidden>Voz Piper<select name="voz">' + opcao("", "Voz do perfil") +
          provisionadas.map((v) => opcao(v, v)).join("") + '</select></label>' : "") +
        '</div><div class="sp-acoes">' + (ativo ? situacao("rodando") : enviar(player ? "Regerar narração" : "Gerar narração")) +
        statusForm + '</div></form>';
      const importar = !ativo ? '<form class="sp-form" data-sp-audio><label>Arquivo de áudio (WAV ou MP3)<input name="audio" type="file" accept=".wav,.mp3,.m4a,audio/*" required></label>' +
        acoes(enviar("Importar áudio")) + statusForm + '</form>' : "";
      exibir(s, card("Prévia da narração", player || aviso("Sem áudio", "Gere uma narração para ouvir a prévia."), arquivo("Baixar áudio", audio)) +
        '<div class="sp-divisao">' + card("Voz e geração",
          campos([["Provedor", provedor(n.provedor)], ["Voz", voz], ["Idioma", n.idioma || d.estudio?.idioma || canal?.idioma],
            ["Duração", (n.duracao_s ?? n.duracao) == null ? null : duracao(n.duracao_s ?? n.duracao)], ["Consumo", n.consumo == null ? "Indisponível" : n.consumo]]) +
          form + (cfg.erro ? resposta(cfg, "", "", cfgLink) : !chaves.ELEVENLABS_API_KEY ?
            aviso("ElevenLabs", "Adicione a credencial para usar este provedor.", cfgLink) : "")) +
        card("Importação e revisão", importar + painelRevisao(rev.dados, "narracao") +
          (!rev.erro && player && !ativo ? formAprovar() : "") +
          (rr.erro && !importar ? aviso("Importação de áudio indisponível", "A geração pelo perfil pode ser iniciada nesta tela.") : "") +
          (rev.erro ? resposta(rev, "") : "")) + '</div>');
      const gerar = $("[data-sp-narrar]", s);
      const vozes = $("[data-sp-modelos]", gerar);
      if (vozes) gerar.elements.provedor.addEventListener("change", () => {
        vozes.hidden = gerar.elements.provedor.value !== "piper";
        if (vozes.hidden) gerar.elements.voz.value = "";
      });
      agir(gerar, (v) => rr.erro ? api(caminhoEp(nome) + "/retomar", { de: "narracao", ate: "narracao", refazer: ["narracao"], voz: v.provedor }) :
        api("studio/narracao", { episodio: nome, acao: "gerar", provedor: v.provedor, voz: v.voz || "" }), async () => {
        toast("Narração adicionada à fila");
        await atualizar();
      });
      const f = $("[data-sp-audio]", s);
      if (f) agir(f, async (v) => {
        // o arquivo vai inteiro no corpo do pedido (narrações têm dezenas de MB; JSON/base64 não cabe)
        const tipo = v.audio.type || (/\.mp3$/i.test(v.audio.name) ? "audio/mpeg" : "audio/wav");
        const r = await fetch("/api/episodio/" + encodeURIComponent(nome) + "/narracao-arquivo", {
          method: "POST", headers: { "X-FV-Token": TOKEN, "Content-Type": tipo }, body: v.audio });
        const dados = await r.json().catch(() => ({}));
        if (!r.ok) throw new Error(dados.erro || "Falha ao importar o áudio.");
        return dados;
      }, async () => { toast("Narração importada — rode de novo a partir de Análise"); await atualizar(); });
      ligarAprovacao(s, nome, "narracao", atualizar);
    });
  }


  // ---- mistura vídeo × imagem (mesmo formulário no vídeo e no canal)
  const ORIGENS_IMG = [["usuario_e_ia", "Suas imagens + IA (Cloudflare completa)"], ["usuario", "Só as suas imagens"],
    ["ia", "Só imagens geradas por IA"]];
  function formMistura(mi, ativo, cfg, rotulo = "Aplicar neste vídeo") {
    const auto = mi.imagens_pct == null;
    const pct = auto ? 50 : Number(mi.imagens_pct);
    const real = mi.real && mi.real.clipes_s ? '<p class="sp-nota">No vídeo atual: <b>' + Number(mi.real.imagens_pct).toFixed(0) +
      '% imagens</b> · ' + (100 - Number(mi.real.imagens_pct)).toFixed(0) + '% vídeo' +
      (mi.real.alvo_imagens_pct != null ? ' (alvo ' + mi.real.alvo_imagens_pct + '%)' : ' (automático)') + '</p>' : "";
    const semIa = cfg && !cfg.ia_imagens ? '<p class="sp-nota">Sem chaves da Cloudflare: só as suas imagens entram na mistura.</p>' : "";
    return '<p class="sp-nota">Quanto do tempo de tela vai para imagens. O resto é vídeo de banco (Pexels, Pixabay, acervo). ' +
      'Se faltar um tipo, o outro completa.' + (mi.do_video ? ' <b>Este vídeo tem mistura própria.</b>' : '') + '</p>' + real + semIa +
      '<form class="sp-form sp-mistura" data-sp-mistura>' +
      '<label class="sp-check"><input type="checkbox" name="auto"' + (auto ? " checked" : "") + (ativo ? " disabled" : "") +
      '> Automático (vídeo primeiro; IA só completa o que faltar)</label>' +
      '<label>Imagens: <output name="saida">' + pct + '% imagens · ' + (100 - pct) + '% vídeo</output>' +
      '<input name="pct" type="range" min="0" max="100" step="5" value="' + pct + '"' + (auto || ativo ? " disabled" : "") + '></label>' +
      '<label>De onde vêm as imagens<select name="origem"' + (auto || ativo ? " disabled" : "") + '>' +
      ORIGENS_IMG.map(([v, t]) => '<option value="' + v + '"' + ((mi.origem_imagens || "usuario_e_ia") === v ? " selected" : "") + '>' + esc(t) + '</option>').join("") +
      '</select></label><div data-sp-previsao></div>' + (ativo ? "" : enviar(rotulo)) + statusForm + '</form>';
  }
  function ligarMistura(f, salvar, contexto = null) {
    const ativo = f.elements.auto.disabled;
    const dados = () => ({ imagens_pct: f.elements.auto.checked ? null : Number(f.elements.pct.value),
      origem_imagens: f.elements.origem.value });
    const atualizarCampos = () => {
      const auto = f.elements.auto.checked, pct = Number(f.elements.pct.value);
      f.elements.pct.disabled = auto || ativo; f.elements.origem.disabled = auto || ativo;
      f.elements.saida.value = auto ? "automático" : pct + "% imagens · " + (100 - pct) + "% vídeo";
    };
    f.elements.auto.addEventListener("change", atualizarCampos);
    f.elements.pct.addEventListener("input", atualizarCampos);
    atualizarCampos();
    agir(f, async () => salvar(dados()), () => {});
    if (contexto) window.StudioQualidade?.montarPrevisao($("[data-sp-previsao]", f), {
      obterDados: () => ({ ...contexto, ...dados() }), observarEm: f,
      aoProduzirAgora: contexto.episodio && !ativo ? () => f.requestSubmit() : undefined,
      aoPlanejar: contexto.episodio && !ativo ? () => salvar({ ...dados(), apos_reset: true }) : undefined,
    });
  }
  window.StudioMistura = { formMistura, ligarMistura };

  function midia(alvo, param) {
    return producao(alvo, param, "midia", "Confira a procedência e a seleção de takes usados no episódio.", async (s, d, nome, ativo, atualizar) => {
      const [rr, cfg, rev] = await Promise.all([carregar(busca("studio/midia", { episodio: nome })),
        carregar("config"), carregar(busca("studio/revisoes", { episodio: nome, etapa: "midia" }))]);
      if (!s.isConnected) return;
      const m = rr.dados;
      const cenas = lista(m, "cenas");
      const itens = lista(m, "items");
      const porId = new Map(itens.map((x) => [x.id, x]));
      const c = cfg.dados;
      const fontes = [c?.acervo_videos > 0 ? "Acervo local" : "", c?.chaves?.PEXELS_API_KEY ? "Pexels" : "",
        c?.chaves?.PIXABAY_API_KEY ? "Pixabay" : "", c?.ia_imagens ? "Imagens por IA" : ""].filter(Boolean);
      const selecao = cenas.length ? cenas : itens;
      function caminhoMidia(arquivoRel) {
        const partes = typeof arquivoRel === "string" ? arquivoRel.split("/") : [];
        if (!partes.length || partes.some((x) => !x || x === "." || x === ".." || /[:%\\\\]/.test(x))) return "";
        return "/arquivo/" + encodeURIComponent(nome) + "/" + partes.map(encodeURIComponent).join("/");
      }
      const corpo = selecao.length ? '<div class="sp-cenas">' + selecao.map((cena, i) => {
        const principal = cenas.length ? (cena.selecionado || porId.get(cena.fonte) || {}) : cena;
        const candidatos = lista(cena, "candidatos");
        const origem = principal.gerada_por_ia ? "Imagem gerada por IA" : principal.origem || provedor(principal.provedor);
        const src = principal.arquivo_url || caminhoMidia(principal.arquivo || cena.arquivo);
        const nomeCena = cenas.length ? cena.titulo || "Cena " + (i + 1) : principal.titulo || principal.id || "Mídia";
        const dur = principal.duracao_s ?? principal.duracao ?? cena.duracao;
        // a prévia toca só o trecho que entra no vídeo (fragmento #t=início,fim), não o clipe de origem inteiro
        const ini = Number(cena.entrada) || 0, fimTake = ini + Math.max(0.1, (Number(cena.fim) || 0) - (Number(cena.inicio) || 0));
        const previa = src && cenas.length
          ? '<video controls preload="metadata" src="' + esc(src) + '#t=' + ini.toFixed(2) + ',' + fimTake.toFixed(2) + '" aria-label="' + esc(nomeCena) + '"></video>'
          : midiaPlayer(src, principal.tipo, nomeCena);
        const rotulo = (x) => { const md = porId.get(x.fonte); return md?.autor || md?.titulo || x.fonte; };
        const outros = [...new Set(itens.map((x) => x.id))];
        const editor = !ativo && cenas.length ? '<form class="sp-take-form" data-sp-take="' + i + '">' +
          '<label>Novo take<select name="escolha">' + opcao("", "Manter este clipe (só ajustar o início)") +
          (candidatos.length ? '<optgroup label="Sugestões do CLIP">' + candidatos.map((x, j) =>
            opcao("c:" + (x.id || j + 1), "Sugestão " + (j + 1) + " — " + rotulo(x) + " a partir de " +
              Number(x.entrada || 0).toFixed(1) + " s" + (x.score != null ? " · nota " + Number(x.score).toFixed(2) : ""))).join("") + '</optgroup>' : "") +
          '<optgroup label="Qualquer clipe do episódio">' + outros.map((id) => {
            const md = porId.get(id) || {};
            return opcao("f:" + id, (md.autor || md.titulo || id) + " · " + id + (md.duracao ? " · " + Math.round(md.duracao) + " s" : ""));
          }).join("") + '</optgroup></select></label>' +
          '<label>Início no clipe (s)<input name="entrada" type="number" min="0" step="0.1" value="' + ini.toFixed(1) + '"></label>' +
          enviar("Aplicar no vídeo") + statusForm + '</form>' : "";
        return '<article class="sp-cena"><div class="sp-midia-previa">' +
          (previa || '<span class="sp-nota">Prévia indisponível</span>') +
          '</div><div><h3>' + esc(nomeCena) + '</h3>' +
          (cenas.length ? '<p class="sp-nota">No vídeo: ' + Number(cena.inicio || 0).toFixed(1) + '–' + Number(cena.fim || 0).toFixed(1) +
            ' s · parágrafo ' + esc(cena.paragrafo ?? "—") + (cena.busca ? ' · busca “' + esc(cena.busca) + '”' : "") +
            (cena.revisar ? ' · <b>revisar</b>' : "") + '</p>' : "") +
          (cena.texto ? '<p>' + esc(cena.texto) + '</p>' : "") +
          campos([["Origem", origem || "Indisponível"], ["Provedor", provedor(principal.provedor)],
            ["Licença", principal.licenca || "Indisponível"], ["Crédito", principal.autor || principal.credito],
            ["Clipe", dur == null ? null : duracao(dur)]]) +
          acoes(link("Abrir fonte ↗", principal.pagina || principal.fonte_url, "", true)) +
          editor + '</div></article>';
      }).join("") + '</div>' : resposta(rr, "Sem mídia", "Selecione a mídia do episódio ou importe arquivos pelas bibliotecas.", bibliotecasLink);
      const creditos = lista(m, "creditos");
      exibir(s, card(cenas.length ? "Cenas e takes" : "Mídia selecionada", corpo,
        botao(selecao.length ? "Refazer seleção" : c?.ia_imagens ? "Selecionar mídia e gerar imagens" : "Selecionar mídia",
          'data-sp-selecionar' + (ativo || rr.erro ? ' disabled' : ''))) +
        card("Vídeo × imagens", formMistura(m?.mistura || {}, ativo, c)) +
        card("Suas imagens", '<div data-sp-suas><p class="sp-nota">Carregando…</p></div>') +
        '<div data-sp-trilha></div>' +
        '<div class="sp-divisao">' + card("Fontes e acervo",
          (fontes.length ? '<p class="sp-nota">' + esc(fontes.join(" · ")) + '</p>' :
            resposta(cfg, "Sem fontes configuradas", "Configure bancos ou importe clipes, trilhas e efeitos.", cfgLink)) +
          acoes(bibliotecasLink, fontes.length && !c?.ia_imagens ? cfgLink : "") +
          (creditos.length ? '<details><summary>Créditos registrados</summary><ul class="sp-lista">' +
            creditos.map((x) => '<li>' + esc([x.origem, x.autor].filter(Boolean).join(" · ")) + ' ' +
              link("Fonte ↗", x.pagina || x.site, "", true) + '</li>').join("") + '</ul></details>' : "")) +
        card("Revisão de mídia", painelRevisao(rev.dados, "midia") +
          (!rev.erro && selecao.length && !ativo ? formAprovar() : "") + (rev.erro ? resposta(rev, "") : "") +
          (!selecao.length ? aviso("Aguardando mídia") : "")) + '</div>');
      const fm = $("[data-sp-mistura]", s);
      if (fm) ligarMistura(fm, async (v) => {
        const resposta = await api("episodio/" + encodeURIComponent(nome) + "/mistura", v);
        toast(resposta.iniciar_em ? "Produção agendada após o reset da cota" : "Mistura salva neste vídeo — refazendo mídia, montagem e render");
        await atualizar();
      }, { episodio: nome });
      if (!ativo) window.StudioTrilhas?.episodio($("[data-sp-trilha]", s), nome);
      ligacao(s, "[data-sp-selecionar]", (bot) => recarregar(bot, async () => {
        const r = await api("studio/midia", { episodio: nome, acao: "gerar" });
        if (!r?.trabalho && r?.comando?.[0] === "produzir") {
          await api(caminhoEp(nome) + "/retomar", { de: "midia", ate: "midia", refazer: ["midia"] });
        }
        toast("Seleção de mídia adicionada à fila");
        await atualizar();
      }));
      // ---- imagens enviadas pelo usuário: viram takes com movimento no parágrafo escolhido (ou no mais parecido)
      const caixaSuas = $("[data-sp-suas]", s);
      async function desenharSuas() {
        let r;
        try { r = await api("episodio/" + encodeURIComponent(nome) + "/imagens"); }
        catch (e) { caixaSuas.innerHTML = aviso("Indisponível", esc(e.message)); return; }
        if (!s.isConnected) return;
        const pars = r.paragrafos || [], suas = r.itens || [];
        caixaSuas.innerHTML =
          '<p class="sp-nota">Envie imagens suas (JPG, PNG ou WebP, até 25 MB). Cada uma vira um take com movimento suave e entra no parágrafo que você escolher, ou no mais parecido com ela. Na montagem, as suas imagens têm preferência sobre o banco de vídeos.</p>' +
          (ativo ? "" : '<form class="sp-form" data-sp-imgs><label>Imagens<input name="arquivos" type="file" accept="image/*" multiple required></label>' +
            '<label>Parágrafo<select name="paragrafo">' + opcao("", "Automático — o mais parecido com a imagem") +
            pars.map((p) => opcao(String(p.i), p.i + ". " + p.resumo + "…")).join("") + '</select></label>' +
            acoes(enviar("Enviar imagens")) + statusForm + '</form>') +
          (suas.length ? '<div class="sp-suas-grade" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px;margin-top:12px">' +
            suas.map((x) => '<figure style="margin:0"><img src="' + esc(caminhoMidia(x.imagem)) + '" alt="" loading="lazy" style="width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:6px">' +
              '<figcaption class="sp-nota">Parágrafo ' + esc(x.paragrafo) + (x.automatico ? " (automático)" : "") +
              (ativo ? "" : ' · <button type="button" class="sp-link" data-sp-remover-img="' + esc(x.id) + '">remover</button>') +
              '</figcaption></figure>').join("") + '</div>' +
            (ativo ? "" : acoes(botao("Remontar o vídeo com estas imagens", "data-sp-remontar", true))) : "");
        const f = $("[data-sp-imgs]", caixaSuas);
        if (f) f.addEventListener("submit", async (ev) => {
          ev.preventDefault();
          const status = $(".sp-form-status", f), arquivos = [...f.elements.arquivos.files];
          const btn = $("button[type=submit]", f);
          btn.disabled = true;
          try {
            for (const [k, arq] of arquivos.entries()) {
              status.textContent = "Enviando " + (k + 1) + " de " + arquivos.length + "…";
              const resp = await fetch("/api/episodio/" + encodeURIComponent(nome) + "/imagens", {
                method: "POST", body: arq,
                headers: { "X-FV-Token": TOKEN, "Content-Type": arq.type || "image/jpeg",
                  "X-Nome-Arquivo": encodeURIComponent(arq.name), "X-Paragrafo": f.elements.paragrafo.value } });
              const dados = await resp.json().catch(() => ({}));
              if (!resp.ok) throw new Error(arq.name + ": " + (dados.erro || "falha no envio"));
            }
            toast(arquivos.length + " imagem(ns) adicionada(s) — clique em Remontar para ver no vídeo");
            await desenharSuas();
          } catch (e) { status.textContent = e.message; toast(e.message, true); btn.disabled = false; }
        });
        $$("[data-sp-remover-img]", caixaSuas).forEach((b) => b.addEventListener("click", async () => {
          try {
            await api("episodio/" + encodeURIComponent(nome) + "/imagens-remover", { id: b.dataset.spRemoverImg });
            toast("Imagem removida");
            await desenharSuas();
          } catch (e) { toast(e.message, true); }
        }));
        const rem = $("[data-sp-remontar]", caixaSuas);
        if (rem) rem.addEventListener("click", async () => {
          rem.disabled = true;
          try {
            await api(caminhoEp(nome) + "/retomar", { de: "analisar" });
            toast("Remontagem na fila: análise, montagem, render e o resto");
            await atualizar();
          } catch (e) { toast(e.message, true); rem.disabled = false; }
        });
      }
      if (caixaSuas) desenharSuas();
      // cada formulário é ligado UMA vez ao envio (antes era ligado a cada clique, e o envio às vezes recarregava a página)
      $$("[data-sp-take]", s).forEach((f) => {
        const i = Number(f.dataset.spTake);
        const cena = cenas[i];
        const durTake = Math.max(0.1, (Number(cena.fim) || 0) - (Number(cena.inicio) || 0));
        const video = f.closest(".sp-cena")?.querySelector("video");
        const fonteDe = (esc_) => esc_.startsWith("c:") ? lista(cena, "candidatos").find((x, j) => String(x.id || j + 1) === esc_.slice(2))
          : esc_.startsWith("f:") ? { fonte: esc_.slice(2), entrada: 0 } : { fonte: cena.fonte, entrada: Number(cena.entrada) || 0 };
        const previa = () => {  // mostra o trecho do take escolhido antes de aplicar
          const alvo = fonteDe(f.elements.escolha.value);
          const md = porId.get(alvo?.fonte);
          const src = md && caminhoMidia(md.arquivo);
          const e = Number(f.elements.entrada.value) || 0;
          if (video && src) { video.src = src + "#t=" + e.toFixed(2) + "," + (e + durTake).toFixed(2); video.load(); }
        };
        f.elements.escolha.addEventListener("change", () => {
          const alvo = fonteDe(f.elements.escolha.value);
          f.elements.entrada.value = Number(alvo?.entrada || 0).toFixed(1);
          previa();
        });
        f.elements.entrada.addEventListener("change", previa);
        agir(f, async (v) => {
          const alvo = fonteDe(v.escolha || "");
          const entrada = Number(v.entrada);
          const corpo = { episodio: nome, acao: "trocar", cena: cena.id };
          if (v.escolha?.startsWith("c:") && Math.abs(entrada - Number(alvo?.entrada || 0)) < 0.05) corpo.candidato = Number(v.escolha.slice(2));
          else Object.assign(corpo, { fonte: alvo.fonte, entrada });
          const r = await api("studio/midia", corpo);
          if (r?.comando && !r.trabalho) throw new Error("O painel não conseguiu enfileirar a troca.");
          return r;
        }, async () => { toast("Take aplicado: a fila vai renderizar o vídeo de novo"); await atualizar(); });
      });
      ligarAprovacao(s, nome, "midia", atualizar);
    });
  }

  function thumbnails(alvo, param) {
    return producao(alvo, param, "thumbnail", "Compare títulos e capas e exporte a variação principal.", async (s, d, nome, ativo, atualizar) => {
      const [rr, rev] = await Promise.all([carregar(busca("studio/thumb", { episodio: nome })),
        carregar(busca("studio/revisoes", { episodio: nome, etapa: "thumb" }))]);
      if (!s.isConnected) return;
      const item = rr.dados?.thumb || rr.dados || {};
      const variacoes = lista(item, "variantes", "thumbnails", "variacoes", "itens");
      const thumbs = variacoes.length ? variacoes : d.arquivos?.thumbnails || [];
      const pub = d.publicacao || {};
      const tAtual = item.titulo || pub.titulo || d.roteiro?.titulos?.[0] || "";
      const titulos = [...new Set([tAtual, ...(pub.titulos_alternativos || [])].filter(Boolean))];
      const principal = thumbs.find((x) => x.principal || x.nome === item.principal) || thumbs[0];
      const foto = (x) => x?.url || x?.arquivo_url;
      const nomeThumb = (x) => x?.nome || x?.id;
      const opcoes = thumbs.length ? '<div class="sp-thumbs">' + thumbs.map((x, i) => {
        const sel = nomeThumb(x) === nomeThumb(principal);
        return '<article class="sp-thumb' + (sel ? ' selecionada' : '') + '">' +
          (img(foto(x), "Thumbnail " + (i + 1)) || '<div class="sp-thumb-vazia">Sem prévia</div>') +
          '<div><h3>' + (sel ? "Principal" : "Variação " + (i + 1)) + '</h3>' + acoes(
            !sel && pub.titulo && !ativo && nomeThumb(x) ? botao("Tornar principal", 'data-sp-thumb="' + i + '"') : "",
            !sel ? link("Abrir", foto(x), "", true) : "") + '</div></article>';
      }).join("") + '</div>' : aviso("Sem variações", "Gere as capas do episódio para compará-las.");
      const nota = (item.analise_titulos || pub.analise_titulos || []).find((x) => x.titulo === tAtual) || item.analise;
      const textoAtual = item.texto ?? d.roteiro?.thumbnail?.texto ?? "";
      exibir(s, card("Variações", opcoes, acoes(
        botao(thumbs.length ? "Gerar novas capas" : "Gerar capas", 'data-sp-retomar' + (ativo ? ' disabled' : '')),
        arquivo("Exportar principal", foto(principal)))) +
        '<div class="sp-divisao">' + card("Título e capa", '<h3>' + esc(tAtual || "Sem título") + '</h3>' +
          (nota?.nota != null ? campos([["Nota heurística", numeral(nota.nota) + "/100"]]) : aviso("Sem nota heurística")) +
          (nota ? '<ul class="sp-lista">' + [...(nota.problemas || []), ...(nota.bons || []), ...(nota.motivos || [])]
            .map((x) => '<li>' + esc(x) + '</li>').join("") + '</ul>' : "") +
          (titulos.length > 1 && pub.titulo && !ativo ? '<form class="sp-form" data-sp-titulo><label>Título da publicação<select name="titulo">' +
            titulos.map((t) => opcao(t, t, tAtual)).join("") + '</select></label>' + acoes(enviar("Aplicar título")) + statusForm + '</form>' : "")) +
        card("Texto da capa", rr.erro ? resposta(rr, "") : '<form class="sp-form" data-sp-texto-thumb><label>Texto<input name="texto" value="' +
          esc(textoAtual) + '" maxlength="160"' + (ativo ? " readonly" : "") + '></label>'  +
          (!ativo ? acoes(enviar("Salvar texto")) : "") + statusForm + '</form>' +
          aviso("Prévia da capa", "Gere novas capas para conferir o resultado depois de salvar.") +
          (d.arquivos?.comparacao ? link("Abrir imagem comparativa", d.arquivos.comparacao, "sp-botao", true) : "")) + '</div>' +
        card("Revisão da capa", painelRevisao(rev.dados, "thumb") +
          (!rev.erro && thumbs.length && !ativo ? formAprovar() : "") + (rev.erro ? resposta(rev, "") : "")));
      ligarAprovacao(s, nome, "thumb", atualizar);
      acoesEtapa(s, nome, "thumbnail", atualizar);
      ligacao(s, "[data-sp-thumb]", (bot) => recarregar(bot, async () => {
        await api(caminhoEp(nome) + "/escolher", { thumbnail: nomeThumb(thumbs[Number(bot.dataset.spThumb)]) });
        toast("Thumbnail principal salva");
        await atualizar();
      }));
      const f = $("[data-sp-texto-thumb]", s);
      if (f) agir(f, (v) => api("studio/thumb", { episodio: nome, acao: "salvar", texto: v.texto,
        ...(!item.alterado_externamente && Number.isInteger(item.versao) ? { versao_base: item.versao } : {}) }),
        async () => { toast("Texto salvo"); await atualizar(); });
      const t = $("[data-sp-titulo]", s);
      if (t) agir(t, (v) => api(caminhoEp(nome) + "/escolher", { titulo: v.titulo }),
        async () => { toast("Título salvo"); await atualizar(); });
    });
  }

  const fusoPadrao = "America/Sao_Paulo";
  const fusos = [fusoPadrao, "America/Manaus", "America/Recife", "America/New_York", "Europe/Lisbon", "UTC"];
  const tempoCivil = (v, fuso) => {
    const d = new Date(String(v).replace(" ", "T"));
    if (Number.isNaN(d.valueOf())) return "";
    const p = new Intl.DateTimeFormat("sv-SE", { timeZone: fuso, dateStyle: "short", timeStyle: "short" }).format(d);
    return p.replace(" ", "T").slice(0, 16);
  };
  const diaISO = (d) => d.toISOString().slice(0, 10);
  const somaDias = (d, n) => new Date(d.valueOf() + n * 86400000);
  const bonitinho = new Intl.DateTimeFormat("pt-BR", { month: "long", year: "numeric", timeZone: "UTC" });

  async function calendario(alvo, param) {
    const s = tela(alvo, "calendario", "Calendário editorial", "Planeje pautas e acompanhe as confirmações de publicação.");
    const [cr, er] = await Promise.all([carregar("studio/canais"), carregar("episodios")]);
    const canais = lista(cr.dados, "items", "canais", "itens");
    const eps = lista(er.dados, "episodios", "itens");
    const filtros = filtroParam(param);
    const ep = eps.find((e) => slug(e) === (filtros.episodio || filtros.param));
    let canal = filtros.canal || ep?.perfil || (canais.some((c) => (c.perfil || slug(c)) === filtros.param) ? filtros.param : "");
    let fuso = fusoPadrao;
    let vista = "mes";
    let itens = [];
    let rs = {};
    let agendaInc = 0;
    let dia = new Date(tempoCivil(new Date().toISOString(), fuso).slice(0, 10) + "T00:00Z");
    const observacao = '<p class="sp-nota">Os horários são exibidos no fuso selecionado. A previsão local indica a data planejada pela equipe.</p>';
    if (!exibir(s, '<div class="sp-pilha"><div class="sp-barra sp-card"><div class="sp-grupo" role="group" aria-label="Visualização">' +
      ['Mês', 'Semana', 'Lista'].map((x, i) => botao(x, 'data-vista="' + ["mes", "semana", "lista"][i] + '"')).join("") +
      '</div><div class="sp-filtros"><label>Canal<select name="perfil">' +
      canaisOpcoes(canais.map((c) => ({ ...c, nome_exibicao: c.nome, nome: c.perfil || slug(c) })), canal) +
      '</select></label><label>Fuso<select name="fuso">' + fusos.map((x) => opcao(x, x.replaceAll("_", " "), fuso)).join("") +
      '</select></label>' + botao("+ Nova pauta", 'data-sp-nova' + (!canais.length ? ' disabled' : ''), true) +
      '</div></div>' + (!canais.length ? (cr.erro ? resposta(cr, "", "", link("Abrir canais", "#/canais", "sp-botao"))
      : aviso("Nenhum canal disponível", "Crie um canal para cadastrar uma pauta.", link("Abrir canais", "#/canais", "sp-botao"))) : "") +
      '<div data-sp-form-agenda></div><div data-sp-agenda aria-live="polite"></div>' + observacao + '</div>')) return;
    const agenda = $("[data-sp-agenda]", s);
    const formBox = $("[data-sp-form-agenda]", s);

    function formAgenda(item = null, diaPadrao = "") {
      const atual = item ? item.episodio || "" : ep?.nome || "";
      const perfil = item?.perfil || ep?.perfil || canal;
      formBox.innerHTML = card(item ? "Alterar previsão" : "Nova pauta",
        '<form class="sp-form"><div class="sp-filtros"><label>Canal<select name="perfil" required>' +
        canaisOpcoes(canais.map((c) => ({ ...c, nome_exibicao: c.nome, nome: c.perfil || slug(c) })), perfil, "Selecione") +
        '</select></label><label>Data prevista (' + esc(fuso.replaceAll("_", " ")) + ')<input type="datetime-local" name="data" required value="' +
        esc(item ? tempoCivil(item.data, fuso) : (diaPadrao ? diaPadrao + "T18:00" : "")) + '"></label></div>' +
        '<label>Título da pauta<input name="titulo" required maxlength="240" value="' + esc(item?.titulo || (ep ? titulo(ep) : "")) +
        '"></label><label>Episódio<select name="episodio"' + (item?.episodio ? " disabled" : "") + '></select></label>' +
        '<label>Referências, um endereço por linha<textarea name="referencias" rows="2">' +
        esc(lista(item?.referencias).map((r) => typeof r === "string" ? r : r.url).join("\n")) +
        '</textarea></label><label>Observações<textarea name="descricao" rows="2" maxlength="8000">' + esc(item?.descricao || "") +
        '</textarea></label>' + acoes(enviar(item ? "Salvar previsão" : "Criar pauta"), botao("Cancelar", 'data-sp-fechar')) + statusForm + '</form>');
      const f = $("form", formBox);
      const popular = (atualizado = "") => {
        f.elements.episodio.innerHTML = opcao("", "Sem episódio vinculado", atualizado) +
          eps.filter((e) => e.perfil === f.elements.perfil.value).map((e) => opcao(slug(e), titulo(e), atualizado)).join("");
      };
      popular(atual);
      f.elements.perfil.disabled = Boolean(item?.episodio);
      f.elements.perfil.addEventListener("change", () => popular());
      $("[data-sp-fechar]", formBox).addEventListener("click", () => {
        formBox.replaceChildren();
        $("[data-sp-nova]", s).focus();
      });
      f.elements.titulo.focus();
      agir(f, (v) => {
        const refs = v.referencias.split(/\n/).map((x) => x.trim()).filter(Boolean).map((url) =>
          lista(item?.referencias).find((r) => typeof r === "object" && r.url === url) || url);
        return api("studio/agenda", { acao: item ? "atualizar" : "criar", ...(item ? { id: item.id } : {}),
          perfil: v.perfil || perfil, titulo: v.titulo.trim(), data: v.data, fuso, referencias: refs,
          descricao: v.descricao, ...((v.episodio || item?.episodio) ? { episodio: v.episodio || item.episodio } : {}) });
      }, async (r) => {
        toast(item ? "Previsão salva" : "Pauta criada");
        if (!s.isConnected) return;
        formBox.replaceChildren();
        if (r?.item?.data) dia = new Date(tempoCivil(r.item.data, fuso).slice(0, 10) + "T00:00Z");
        if (canal && r?.item?.perfil && r.item.perfil !== canal) {
          canal = r.item.perfil;
          $("select[name=perfil]", s).value = canal;
        }
        await consultar();
      });
    }

    function itemAgenda(item, i) {
      const confirmado = ["agendado", "publicado", "agendamento_confirmado"].includes(item.status);
      return '<article class="sp-agenda-item"><strong>' + esc(titulo(item)) + '</strong>' +
        '<span class="sp-nota">' + esc(data(item.data, fuso)) + (item.perfil ? ' · ' + esc(item.perfil) : "") + '</span>' +
        situacao(item.status, "Plano local") + (confirmado && item.youtube_video_id ? '<span class="sp-nota">YouTube · ' + esc(item.youtube_video_id) + '</span>' : "") +
        acoes(item.episodio ? link("Abrir episódio", detalhe(item.episodio)) : "",
          confirmado ? link("YouTube ↗", item.youtube_url, "", true) : "",
          item.id && item.status === "planejado" ? botao("Alterar previsão", 'data-editar="' + i + '"') : "",
          item.id && item.status === "planejado" && !item.episodio ? botao("Iniciar produção", 'data-promover="' + i + '"') : "") + '</article>';
    }

    function render() {
      if (!agenda.isConnected) return;
      ligacaoEstado();
      const hoje = tempoCivil(new Date().toISOString(), fuso).slice(0, 10);
      const mes = new Date(Date.UTC(dia.getUTCFullYear(), dia.getUTCMonth(), 1));
      const proximoMes = new Date(Date.UTC(dia.getUTCFullYear(), dia.getUTCMonth() + 1, 1));
      const inicio = vista === "semana" ? somaDias(dia, -dia.getUTCDay()) : somaDias(mes, -mes.getUTCDay());
      const tamanho = vista === "semana" ? 7 : Math.ceil((proximoMes - inicio) / (7 * 86400000)) * 7;
      const dataTitulo = vista === "semana" ? data(diaISO(inicio)) + " a " + data(diaISO(somaDias(inicio, 6))) : bonitinho.format(dia);
      let conteudo = "";
      if (rs.erro) conteudo = resposta(rs, "", "", botao("Tentar novamente", 'data-sp-agenda-retry'));
      else if (vista === "lista") {
        conteudo = itens.length ? '<div class="sp-agenda-lista">' + itens.map(itemAgenda).join("") + '</div>' :
          aviso("Sem pautas neste mês", "Escolha outro mês ou crie uma pauta.");
      } else {
        const dias = Array.from({ length: tamanho }, (_, i) => {
          const chave = diaISO(somaDias(inicio, i));
          const linhas = itens.flatMap((x, j) => tempoCivil(x.data, fuso).slice(0, 10) === chave ? [itemAgenda(x, j)] : []);
          return '<div class="sp-dia' + (chave === hoje ? ' hoje' : '') +
            (vista === "mes" && !chave.startsWith(diaISO(mes).slice(0, 7)) ? ' outro' : '') + '"><header><time datetime="' + chave + '">' +
            Number(chave.slice(-2)) + '</time>' + (canais.length ? botao("+", 'data-dia="' + chave + '" aria-label="Nova pauta em ' + esc(data(chave)) + '"') : "") +
            '</header>' + linhas.join("") + '</div>';
        }).join("");
        conteudo = '<div class="sp-cal-rolagem" tabindex="0" role="region" aria-label="Grade do calendário"><div class="sp-cal-grade">' +
          ["Dom", "Seg", "Ter", "Qua", "Qui", "Sex", "Sáb"].map((x) => '<b class="sp-dia-semana">' + x + '</b>').join("") + dias + '</div></div>' +
          (itens.length ? "" : '<p class="sp-nota sp-lista-vazia">Sem pautas neste período.</p>');
      }
      agenda.innerHTML = card(dataTitulo, conteudo, acoes(botao("‹", 'data-passo="-1" aria-label="Período anterior"'),
        botao("Hoje", 'data-passo="0"'), botao("›", 'data-passo="1" aria-label="Próximo período"')));
      ligacao(agenda, "[data-dia]", (bot) => formAgenda(null, bot.dataset.dia));
      ligacao(agenda, "[data-editar]", (bot) => formAgenda(itens[Number(bot.dataset.editar)]));
      ligacao(agenda, "[data-promover]", (bot) => recarregar(bot, async () => {
        const r = await api("studio/agenda", { acao: "promover", id: itens[Number(bot.dataset.promover)].id });
        if (r?.item?.episodio && s.isConnected) location.hash = detalhe(r.item.episodio);
        else if (s.isConnected) await consultar();
      }));
      ligacao(agenda, "[data-sp-agenda-retry]", consultar);
      ligacao(agenda, "[data-passo]", (bot) => {
        const p = Number(bot.dataset.passo);
        dia = !p ? new Date(hoje + "T00:00Z") : vista === "semana" ? somaDias(dia, p * 7) :
          new Date(Date.UTC(dia.getUTCFullYear(), dia.getUTCMonth() + p, 1));
        consultar();
      });
    }

    function ligacaoEstado() {
      $$("[data-vista]", s).forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.vista === vista)));
    }

    async function consultar() {
      const rodada = ++agendaInc;
      ligacaoEstado();
      agenda.setAttribute("aria-busy", "true");
      const inicioMes = new Date(Date.UTC(dia.getUTCFullYear(), dia.getUTCMonth(), 1));
      const fimMes = new Date(Date.UTC(dia.getUTCFullYear(), dia.getUTCMonth() + 1, 0));
      const inicio = vista === "semana" ? somaDias(dia, -dia.getUTCDay()) : vista === "mes" ? somaDias(inicioMes, -inicioMes.getUTCDay()) : inicioMes;
      const fim = vista === "semana" ? somaDias(inicio, 6) : vista === "mes" ? somaDias(fimMes, 6 - fimMes.getUTCDay()) : fimMes;
      const de = diaISO(inicio);
      const ate = diaISO(fim);
      const r = await carregar(busca("studio/agenda", { perfil: canal, inicio: de, fim: ate, fuso }));
      if (rodada !== agendaInc || !agenda.isConnected) return;
      rs = r;
      itens = lista(r.dados, "items", "itens", "agenda").filter((x) => {
        const diaEvento = tempoCivil(x.data, fuso).slice(0, 10);
        return diaEvento >= de && diaEvento <= ate && (!canal || x.perfil === canal);
      }).sort((a, b) => new Date(a.data) - new Date(b.data));
      render();
      agenda.setAttribute("aria-busy", "false");
    }

    ligacao(s, "[data-vista]", (b) => { vista = b.dataset.vista; consultar(); });
    ligacao(s, "select[name=perfil]", (el) => { canal = el.value; consultar(); }, "change");
    ligacao(s, "select[name=fuso]", (el) => {
      fuso = el.value;
      formBox.replaceChildren();
      consultar();
    }, "change");
    ligacao(s, "[data-sp-nova]", () => formAgenda());
    await consultar();
  }


  const metricasAnalytics = [
    ["impression_ctr", "CTR de impressões", "%"],
    ["average_view_percentage", "Percentual médio assistido", "%"],
    ["rpm", "RPM", "monetaria"],
    ["estimated_revenue", "Receita estimada", "monetaria"],
    ["views", "Visualizações", "visualizações"],
    ["impressions", "Impressões", "impressões"],
  ];
  const valorMetrica = (v, unidade, codigo) => v == null ? "Sem dados" : unidade === "monetaria" ? moeda(v, codigo) :
    unidade === "%" ? numeral(v) + "%" : numeral(v);
  const periodoTexto = (p) => p?.inicio && p?.fim ? data(p.inicio) + " – " + data(p.fim) : "";

  function grafico(s, dados, { xis, ipsilon, rotuloX, rotuloY, tipoValor, pintarX, codigo }) {
    const canvas = $("canvas", s);
    if (!canvas) return;
    const pontos = dados.filter((p) => p[ipsilon] != null && Number.isFinite(Number(p[ipsilon])));
    if (!pontos.length) return;
    const g = canvas.getContext("2d");
    if (!g) return;
    const largura = 880, altura = 222, margem = { x: 68, y: 16, direita: 27, baixo: 32 };
    canvas.width = largura;
    canvas.height = altura;
    const px = dados.map((p) => typeof p[xis] === "number" ? p[xis] : Date.parse(p[xis]));
    const minX = Math.min(...px), maxX = Math.max(...px);
    const sx = (x) => margem.x + (maxX > minX ? (x - minX) / (maxX - minX) : 0.5) * (largura - margem.x - margem.direita);
    const valores = pontos.map((p) => Number(p[ipsilon]));
    const min = Math.min(0, ...valores);
    const max = Math.max(...valores, min + 1);
    const base = altura - margem.baixo;
    const sy = (n) => base - (Number(n) - min) / (max - min) * (base - margem.y);
    g.font = "12px Segoe UI, sans-serif";
    g.textAlign = "right";
    g.textBaseline = "middle";
    for (let i = 0; i < 5; i++) {
      const n = min + (max - min) * i / 4;
      const y = sy(n);
      g.strokeStyle = "#2b2d34";
      g.beginPath();
      g.moveTo(margem.x, y);
      g.lineTo(largura - margem.direita, y);
      g.stroke();
      g.fillStyle = "#c1c1c7";
      g.fillText(valorMetrica(n, tipoValor, codigo), margem.x - 8, y, margem.x - 9);
    }
    g.strokeStyle = "#ff5148";
    g.fillStyle = "#ff5148";
    g.lineWidth = 2;
    let anterior = null;
    for (const [i, p] of dados.entries()) {
      if (p[ipsilon] == null || !Number.isFinite(px[i])) { anterior = null; continue; }
      const x = sx(px[i]), y = sy(p[ipsilon]);
      if (anterior) {
        g.beginPath();
        g.moveTo(...anterior);
        g.lineTo(x, y);
        g.stroke();
      }
      g.beginPath();
      g.arc(x, y, 2.5, 0, Math.PI * 2);
      g.fill();
      anterior = [x, y];
    }
    g.fillStyle = "#c1c1c7";
    g.textAlign = "center";
    const ticks = [...new Set([0, Math.floor((dados.length - 1) / 2), dados.length - 1])];
    for (const i of ticks) g.fillText(pintarX(dados[i][xis]), sx(px[i]), base + 16);
    const tabelaBox = $("[data-sp-tabela-grafico]", s);
    tabelaBox.innerHTML = tabela([rotuloX, rotuloY], pontos.map((p) =>
      [esc(pintarX(p[xis])), esc(valorMetrica(p[ipsilon], tipoValor, codigo))]));
  }
  const baseGrafico = (rotulo) => '<div class="sp-grafico"><canvas role="img" aria-label="' + esc(rotulo) +
    '"></canvas></div><details class="sp-detalhes"><summary>Ver dados do gráfico</summary><div data-sp-tabela-grafico></div></details>';

  async function analytics(alvo, param) {
    const s = tela(alvo, "analytics", "Analytics", "Acompanhe desempenho, receita e retenção dos canais.");
    const [canalResp, epsResp, ytr] = await Promise.all([carregar("studio/canais"), carregar("episodios"),
      carregar(busca("studio/integracoes", { provedor: "youtube" }))]);
    const canais = lista(canalResp.dados, "canais", "itens", "items").filter((x) => x.youtube_id);
    const infos = ytr.dados?.youtube || ytr.dados;
    if (infos?.canal?.id && !canais.some((x) => x.youtube_id === infos.canal.id)) {
      canais.push({ youtube_id: infos.canal.id, nome: infos.canal.titulo || infos.canal.id });
    }
    const eps = lista(epsResp.dados, "episodios");
    const p = filtroParam(param);
    const dias = [7, 28, 90, 365].includes(Number(p.dias || p.param)) ? Number(p.dias || p.param) : 28;
    const c = canais.find((x) => [x.perfil, x.youtube_id].includes(p.canal || p.param));
    const videoInicial = /^[A-Za-z0-9_-]{11}$/.test(p.episodio || "") ? p.episodio : "";
    let filtro = { dias, canal_id: c?.youtube_id || "", video_id: videoInicial };
    let rp = 0;
    if (!exibir(s, '<form class="sp-card sp-barra sp-filtros" data-sp-filtro><label>Canal<select name="canal_id">' +
      opcao("", "Canal conectado", filtro.canal_id) + canais.map((x) => opcao(x.youtube_id, x.nome || x.perfil, filtro.canal_id)).join("") +
      '</select></label><label>Vídeo<input name="video_id" type="text" list="sp-videos-youtube" maxlength="11" pattern="[A-Za-z0-9_\\-]{11}"' +
      ' placeholder="Todos os vídeos" title="ID do vídeo no YouTube, com 11 caracteres" value="' + esc(videoInicial) +
      '"><datalist id="sp-videos-youtube">' +
      eps.filter((e) => e.youtube_video_id).map((e) => opcao(e.youtube_video_id, titulo(e))).join("") + '</datalist></label>' +
      '<label>Período<select name="dias">' + [7, 28, 90, 365].map((x) => opcao(x, "Últimos " + x + " dias", dias)).join("") +
      '</select></label>' + enviar("Aplicar filtros") + botao("Sincronizar", 'data-sp-sync') + statusForm +
      '</form><div class="sp-pilha" data-sp-analytics aria-live="polite"></div>')) return;
    const form = $("[data-sp-filtro]", s);
    const sync = $("[data-sp-sync]", form);
    const out = $("[data-sp-analytics]", s);

    function render(resultado) {
      if (!out.isConnected) return;
      const a = resultado.dados;
      const pronto = a?.estado !== "conectar_canal" && infos?.recursos?.analytics !== false;
      sync.disabled = !a || !pronto;
      if (resultado.erro || !pronto || !a) {
        out.innerHTML = resposta(resultado, "Conectar canal", "Autorize o YouTube Analytics nas configurações.",
          link("Conectar canal", "#/config", "sp-botao sp-primario"));
        return;
      }
      const dinheiro = a.filtros?.moeda;
      const valores = a.atual?.metricas || {};
      const comparacao = a.anterior?.metricas || {};
      const serie = lista(a.atual, "serie");
      const comSerie = metricasAnalytics.filter(([k]) => serie.some((ponto) => ponto[k] != null));
      const viewMetric = comSerie.find(([k]) => k === "views") || comSerie[0];
      const retencao = a.retencao;
      const temRetencao = lista(retencao, "pontos").length > 0;
      out.innerHTML = (a.estado === "sem_dados" ? aviso("Sem dados para este filtro", "Sincronize o canal ou selecione outro vídeo ou período.") : "") +
        (a.desatualizado ? aviso("Dados desatualizados", "Última sincronização: " + data(a.atualizado_em), "", "ambar") : "") +
        '<div class="sp-metricas">' + metricasAnalytics.slice(0, 4).map(([ch, rot, un]) => {
          const delta = valores[ch] != null && comparacao[ch] != null ? valores[ch] - comparacao[ch] : null;
          return '<section class="sp-card sp-kpi"><h2>' + esc(rot) + '</h2><b>' + esc(valorMetrica(valores[ch], un, dinheiro)) +
            '</b><span class="sp-nota">Anterior · ' + esc(valorMetrica(comparacao[ch], un, dinheiro)) + '</span>' +
            (delta == null ? "" : '<span class="sp-delta" data-cor="' + (delta > 0 ? "verde" : delta < 0 ? "vermelho" : "") + '">' +
              esc((delta > 0 ? "+" : "") + (un === "%" ? numeral(delta) + " p.p." : valorMetrica(delta, un, dinheiro))) + '</span>') +
            '<span class="sp-nota">' + esc(a.metricas_info?.[ch]?.fonte || a.fonte || "") + '</span></section>';
        }).join("") + '</div>' +
        card("Série temporal", viewMetric ? '<div data-sp-chart>' + baseGrafico(rotuloGrafico(viewMetric)) + '</div>' : aviso("Sem série para este período"),
          viewMetric ? '<label>Métrica<select name="metrica">' + comSerie.map(([k, r]) => opcao(k, r, viewMetric[0])).join("") + '</select></label>' : "") +
        card("Retenção do vídeo", temRetencao ? '<p class="sp-nota">' + esc(retencao.regra || retencao.fonte || "") +
          '</p><div data-sp-retencao>' + baseGrafico("Retenção por posição no vídeo") + '</div>' :
          aviso("Sem dados de retenção", "Selecione o ID de um vídeo do canal para consultar a curva.")) +
        card("Período e origem", campos([["Atual", periodoTexto(a.atual)], ["Anterior", periodoTexto(a.anterior)], ["Fonte", a.fonte],
          ["Atualizado em", a.atualizado_em ? data(a.atualizado_em) : null], ["Moeda", dinheiro]]) +
          lista(a, "avisos").map((v) => aviso(v.origem || "Cobertura", v.mensagem || v.codigo, "", "ambar")).join(""));
      function rotuloGrafico(m) {
        return m[1] + " por dia · " + (m[2] === "monetaria" ? dinheiro || "moeda" : m[2]);
      }
      function desenhar(m) {
        const box = $("[data-sp-chart]", out);
        $("canvas", box).setAttribute("aria-label", rotuloGrafico(m));
        grafico(box, serie, { xis: "data", ipsilon: m[0], rotuloX: "Data", rotuloY: rotuloGrafico(m), tipoValor: m[2], pintarX: (x) => data(x), codigo: dinheiro });
      }
      if (viewMetric) {
        desenhar(viewMetric);
        ligacao(out, "select[name=metrica]", (b) => desenhar(comSerie.find(([k]) => k === b.value)), "change");
      }
      if (temRetencao) grafico($("[data-sp-retencao]", out), retencao.pontos,
        { xis: "posicao_pct", ipsilon: "assistido_pct", rotuloX: "Posição no vídeo", rotuloY: "Retenção (%)", tipoValor: "%", pintarX: (x) => numeral(x) + "%" });
    }
    async function consultar() {
      const n = ++rp;
      out.setAttribute("aria-busy", "true");
      sync.disabled = true;
      const r = await carregar(busca("studio/analytics", filtro));
      if (n !== rp || !out.isConnected) return;
      out.setAttribute("aria-busy", "false");
      render(r);
    }
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      filtro = { ...dadosForm(form), dias: Number(form.elements.dias.value) };
      consultar();
    });
    sync.addEventListener("click", () => recarregar(sync, async () => {
      if (!form.reportValidity()) return;
      filtro = { ...dadosForm(form), dias: Number(form.elements.dias.value) };
      const n = ++rp;
      const status = $(".sp-form-status", form);
      status.textContent = "Sincronizando…";
      try {
        const r = await api("studio/analytics", { ...filtro, acao: "sincronizar" });
        if (n !== rp || !out.isConnected) return;
        if (r?.ok === false) {
          if (r.dados) render({ dados: r.dados });
          throw new Error(r.erro?.mensagem || r.erro || "Sincronização indisponível.");
        }
        render({ dados: r });
        status.textContent = "";
        toast("Analytics atualizado");
      } catch (e) {
        if (n === rp && out.isConnected) status.textContent = e.message;
        throw e;
      }
    }));
    await consultar();
  }


  function tendencias(alvo, param) { return pesquisa(alvo, param, false); }
  function nichos(alvo, param) { return pesquisa(alvo, param, true); }

  async function pesquisa(alvo, param, nicho) {
    const recurso = nicho ? "nichos" : "tendencias";
    const s = tela(alvo, recurso, nicho ? "Explorar nichos" : "Radar de tendências",
      nicho ? "Compare temas, amostras e referências coletados pelo Garimpo." : "Pesquise vídeos e transforme achados em pautas.");
    const [cr, ir] = await Promise.all([carregar("canais"), carregar("studio/integracoes")]);
    const canais = lista(cr.dados, "canais");
    let ideias = [];
    const statusGarimpo = ir.dados?.garimpo;
    const p = filtroParam(param);
    const dias = [7, 30, 90, 365].includes(Number(p.dias)) ? Number(p.dias) : 30;
    const canalInicial = String(p.canal || p.param || "");
    if (!exibir(s, '<div class="sp-pilha"><form class="sp-card sp-barra sp-filtros" data-sp-pesquisa>' +
      '<label>Buscar<input type="search" name="q" maxlength="150" placeholder="Tema ou palavra-chave"></label>' +
      '<label>Período<select name="dias">' + [7, 30, 90, 365].map((d) => opcao(d, "Últimos " + d + " dias", dias)).join("") + '</select></label>' +
      '<label>Idioma<input name="idioma" pattern="[A-Za-z]{2,3}([\\-_][A-Za-z0-9]{2,8})*" maxlength="12" placeholder="Todos"></label>' +
      '<label>Canal do YouTube<input name="canal_id" pattern="UC[A-Za-z0-9_\\-]{22}" maxlength="24" placeholder="ID do canal" value="' +
      esc(/^UC[A-Za-z0-9_-]{22}$/.test(canalInicial) ? canalInicial : "") + '"></label>' +
      '<label>Nicho<input name="nicho" maxlength="150" placeholder="Todos"></label>' + enviar("Aplicar filtros") +
      botao("Sincronizar Garimpo", 'data-sp-sync') + statusForm + '</form>' +
      '<details class="sp-card sp-import"><summary>Importar resultado do Garimpo</summary><form class="sp-form" data-sp-import>' +
      '<label>Resultado JSON<input name="arquivo" type="file" accept=".json,application/json" required></label>' + acoes(enviar("Importar JSON")) + statusForm +
      '</form></details><div data-sp-achado></div><div class="sp-pilha" data-sp-resultados aria-live="polite"></div><div data-sp-salvos></div></div>')) return;
    const form = $("[data-sp-pesquisa]", s);
    const out = $("[data-sp-resultados]", s);
    const achado = $("[data-sp-achado]", s);
    const salvos = $("[data-sp-salvos]", s);
    let rodada = 0;

    function exibirSalvos() {
      if (!nicho || !salvos.isConnected) return;
      const filtrados = ideias.filter((i) => i.descricao?.startsWith("Garimpo · Nicho: "));
      if (!filtrados.length) { salvos.replaceChildren(); return; }
      salvos.innerHTML = card("Nichos salvos", tabela(["Nicho", "Canal de destino", "Episódio"], filtrados.map((i) =>
        [esc(titulo(i)), esc(i.perfil), i.episodio ? link("Abrir episódio", detalhe(i.episodio)) : "Pauta salva"])));
    }
    async function abrirAchado(x, promover) {
      const refs = nicho ? lista(x.referencias) : [x];
      const chave = x.id;
      const atual = ideias.find((i) => lista(i.referencias).some((v) => v?.achado === chave && i.perfil === (p.canal || p.param)));
      achado.innerHTML = card(promover ? "Enviar pauta à produção" : nicho ? "Salvar nicho como pauta" : "Salvar ideia",
        '<form class="sp-form"><label>Título<input name="titulo" required maxlength="240" value="' + esc(titulo(x).slice(0, 240)) + '"></label>' +
        '<label>Canal de destino<select name="perfil" required>' + canaisOpcoes(canais, atual?.perfil || p.canal || p.param, "Selecione") +
        '</select></label><p class="sp-nota">' + esc(refs.length ? refs.length + " referência(s) do Garimpo vinculada(s)." : "O Garimpo não forneceu referências para este tema.") +
        '</p>' + acoes(enviar(promover ? "Criar ou abrir episódio" : "Salvar"), botao("Fechar", 'data-sp-fechar')) + statusForm + '</form>');
      const f = $("form", achado);
      f.elements.titulo.focus();
      ligacao(achado, "[data-sp-fechar]", () => achado.replaceChildren());
      agir(f, async (v) => {
        const ref = refs.filter((r) => urlSegura(r.url)).map((r) => ({
          url: r.url, fonte: r.fonte || "Garimpo", coletado_em: r.coletado_em, achado: chave, tipo: nicho ? "nicho" : "video",
        }));
        const origem = ["Garimpo", nicho ? "Nicho: " + (chave || titulo(x)) : "Vídeo: " + chave].join(" · ");
        const descricao = [origem, x.coletado_em].filter(Boolean).join(" · ");
        let item = ideias.find((i) => i.perfil === v.perfil && (i.descricao === origem || i.descricao?.startsWith(origem + " · ") ||
          lista(i.referencias).some((r) => r?.achado === chave)));
        if (!item) {
          const r = await api("studio/ideias", { acao: "criar", titulo: v.titulo.trim(), perfil: v.perfil, descricao, referencias: ref });
          item = r.item;
          ideias.unshift(item);
        }
        if (promover && !item.episodio) {
          const r = await api("studio/ideias", { acao: "promover", id: item.id });
          Object.assign(item, r.item);
        }
        return item;
      }, (item) => {
        toast(promover ? "Pauta encaminhada" : nicho ? "Nicho salvo" : "Ideia salva");
        if (!achado.isConnected) return;
        if (promover && item.episodio) location.hash = detalhe(item.episodio);
        else { achado.replaceChildren(); exibirSalvos(); }
      });
    }

    function renderResultado(r, falha = "") {
      const d = r.dados || {};
      const itens = lista(d, "items");
      if (r.erro) { out.innerHTML = resposta(r, "", "", cfgLink); return; }
      const faltando = statusGarimpo?.configurado === false;
      const fonte = campos([["Fonte", d.fonte || statusGarimpo?.fonte], ["Atualizado em", d.atualizado_em ? data(d.atualizado_em) : null],
        ["Amostra", d.amostra?.itens != null ? numeral(d.amostra.itens) + " registros" : null],
        ["Resultados do filtro", d.total_filtrado != null ? numeral(d.total_filtrado) : null]]);
      const amostra = (x) => nicho ? (x.amostra?.canais == null ? "—" : numeral(x.amostra.canais) + " canais") +
        " · " + (x.amostra?.videos == null ? "—" : numeral(x.amostra.videos) + " vídeos") : numeral(x.amostra);
      const resultados = itens.length ? tabela([nicho ? "Tema" : "Vídeo de origem", "Amostra", nicho ? "Mediana de views" : "Visualizações",
        "Outlier", "Coleta", "Pauta"], itens.map((x, i) => [
        '<div class="sp-achado-titulo"><strong>' + esc(titulo(x)) + '</strong><small>' +
          esc([x.canal, x.idioma, x.nicho, x.sustentacao].filter(Boolean).join(" · ")) + '</small>' +
          link("Vídeo de origem ↗", x.url, "", true) + (nicho && lista(x.referencias).length ? '<details><summary>Referências</summary><ul class="sp-lista">' +
            x.referencias.map((v) => '<li>' + link(titulo(v) || "Vídeo", v.url, "", true) +
              '<small>' + esc([v.canal, v.coletado_em ? data(v.coletado_em) : ""].filter(Boolean).join(" · ")) + '</small></li>').join("") +
            '</ul></details>' : "") + '</div>',
        esc(amostra(x)), numeral(nicho ? x.views_mediana : x.views),
        x.outlier == null ? "—" : numeral(x.outlier) + "×", esc(data(x.coletado_em)),
        acoes(canais.length ? botao(nicho ? "Salvar nicho" : "Salvar ideia", 'data-sp-achado-index="' + i + '"') : "",
          canais.length && nicho ? botao("Enviar à produção", 'data-sp-promover-index="' + i + '"') : "",
          !nicho && x.url ? botao("Usar como referência", 'data-sp-referencia-index="' + i + '"') : ""),
      ])) : aviso(faltando && !d.atualizado_em ? "Garimpo sem configuração" : "Sem resultados",
        faltando && !d.atualizado_em ? "Configure o painel local do Garimpo ou importe um resultado JSON." : "Sincronize os dados ou ajuste os filtros.",
        faltando ? cfgLink : "");
      out.innerHTML = (falha ? aviso("Falha na sincronização", falha, "", "vermelho") : "") +
        (d.desatualizado ? aviso("Dados anteriores do Garimpo", "Os resultados precisam de atualização.", "", "ambar") : "") +
        (!canais.length && itens.length ? aviso("Canal de destino necessário", "Crie um canal para salvar as pautas.", link("Abrir canais", "#/canais", "sp-botao")) : "") +
        card(nicho ? "Temas e evidências" : "Resultados do Garimpo", fonte + resultados);
      ligacao(out, "[data-sp-achado-index]", (b) => abrirAchado(itens[Number(b.dataset.spAchadoIndex)], false));
      ligacao(out, "[data-sp-promover-index]", (b) => abrirAchado(itens[Number(b.dataset.spPromoverIndex)], true));
      ligacao(out, "[data-sp-referencia-index]", (b) => {
        const x = itens[Number(b.dataset.spReferenciaIndex)];
        achado.innerHTML = card("Criar perfil a partir da referência",
          '<form class="sp-form" data-sp-aprender><label>Nome do novo perfil<input name="nome" required maxlength="80"></label>' +
          campos([["Referência", titulo(x)], ["Coleta", data(x.coletado_em)]]) +
          acoes(enviar("Analisar referência e criar perfil"), botao("Fechar", "data-sp-fechar")) + statusForm + '</form>');
        const f = $("[data-sp-aprender]", achado);
        f.elements.nome.focus();
        ligacao(achado, "[data-sp-fechar]", () => achado.replaceChildren());
        agir(f, async (v) => {
          const nome = v.nome.trim().toLowerCase().replaceAll(" ", "-");
          if (canais.some((c) => slug(c) === nome)) throw new Error("Já existe um perfil com esse nome.");
          return api("canal", { nome, referencias: [x.url], ...(x.idioma ? { idioma: x.idioma } : {}),
            ...(x.nicho ? { nicho: x.nicho } : {}) });
        }, () => {
          toast("Análise do perfil adicionada à fila");
          if (s.isConnected) location.hash = "#/canais";
        });
      });
    }
    async function consultar(metodo, dados = {}) {
      const n = ++rodada;
      const filtros = Object.fromEntries(Object.entries(dadosForm(form)).filter(([, v]) => v.trim() !== ""));
      out.setAttribute("aria-busy", "true");
      let r;
      let falha = "";
      if (metodo) {
        try {
          const d = await api("studio/" + recurso, { ...filtros, ...dados, acao: metodo });
          if (d?.ok === false) {
            falha = d.erro?.mensagem || d.erro || "Falha ao consultar o Garimpo.";
            r = d.dados ? { dados: d.dados } : await carregar(busca("studio/" + recurso, filtros));
          } else r = { dados: d };
        } catch (e) {
          falha = e.message;
          r = await carregar(busca("studio/" + recurso, filtros));
        }
      } else r = await carregar(busca("studio/" + recurso, filtros));
      if (n !== rodada || !out.isConnected) return;
      renderResultado(r, falha);
      out.setAttribute("aria-busy", "false");
      if (metodo && falha) throw new Error(falha);
    }
    form.addEventListener("submit", (e) => { e.preventDefault(); consultar(); });
    ligacao(form, "[data-sp-sync]", (b) => {
      if (form.reportValidity()) recarregar(b, () => consultar("sincronizar"));
    });
    const importar = $("[data-sp-import]", s);
    agir(importar, async (v) => {
      if (v.arquivo.size > 950000) throw new Error("Use um JSON de até 950 KB.");
      let dados;
      try { dados = JSON.parse(await v.arquivo.text()); } catch { throw new Error("O arquivo não contém JSON válido."); }
      await consultar("importar", { dados });
    }, () => toast("Resultado do Garimpo importado"));
    await Promise.all([consultar(), carregar("studio/ideias").then((r) => {
      ideias = lista(r.dados, "items");
      exibirSalvos();
    })]);
  }


  const categoriaCusto = { imagens: "Imagens e vídeos", narracao: "Narração", edicao: "Edição e render", outros: "Outros" };
  const origemCusto = { real: "Reportado", estimado: "Estimado", desconhecido: "Indisponível", local: "Local" };
  const coresCusto = ["#ff5148", "#ffc44c", "#679eff", "#47d586"];

  async function custos(alvo, param) {
    const s = tela(alvo, "custos", "Cotas e créditos", "Valores lançados, uso dos provedores e as cotas de cada conta do Google Flow.");
    const [cr, er] = await Promise.all([carregar("config"), carregar("episodios")]);
    const eps = lista(er.dados, "episodios");
    const p = filtroParam(param);
    const hoje = tempoCivil(new Date().toISOString(), fusoPadrao).slice(0, 10);
    const dias = [7, 28, 30, 90, 365].includes(Number(p.dias || p.param)) ? Number(p.dias || p.param) : 1;
    const dataInicial = diaISO(somaDias(new Date(hoje + "T00:00Z"), 1 - dias));
    const epi = eps.find((e) => slug(e) === (p.episodio || p.param));
    if (!exibir(s, '<form class="sp-card sp-barra sp-filtros" data-sp-filtro>' +
      '<label>Início<input name="inicio" type="date" required value="' + esc(p.de || dataInicial) + '"></label>' +
      '<label>Fim<input name="fim" type="date" required value="' + esc(p.ate || hoje) + '"></label>' +
      '<label>Moeda<input name="moeda" value="BRL" pattern="[A-Z]{3}" maxlength="3" required></label>' +
      '<label>Provedor<input name="provedor" placeholder="Todos" list="sp-provedores"></label><datalist id="sp-provedores"></datalist>' +
      '<label>Episódio<select name="episodio">' + opcao("", "Todos os episódios") + eps.map((e) => opcao(slug(e), titulo(e), slug(epi))).join("") +
      '</select></label>' + enviar("Aplicar filtros") + statusForm + '</form><div data-sp-flow-contas></div><div data-sp-custos class="sp-pilha" aria-live="polite"></div>')) return;
    if (window.StudioFlow) void window.StudioFlow.contas($("[data-sp-flow-contas]", s));
    const form = $("[data-sp-filtro]", s);
    const out = $("[data-sp-custos]", s);
    const opcoesProvedor = new Set();
    let rodada = 0;

    async function consultar() {
      const n = ++rodada;
      out.setAttribute("aria-busy", "true");
      const filtros = { ...dadosForm(form), fuso: fusoPadrao };
      const r = await carregar(busca("studio/custos", filtros));
      if (n !== rodada || !out.isConnected) return;
      out.setAttribute("aria-busy", "false");
      if (r.erro) { out.innerHTML = resposta(r, ""); return; }
      const d = r.dados || {};
      const itens = lista(d, "items");
      const listaCategorias = lista(d, "categorias").map((x, i) => ({ ...x, cor: coresCusto[i % coresCusto.length] }));
      const moedaAtual = d.moeda || filtros.moeda;
      const total = moeda(d.total, moedaAtual);
      const soma = listaCategorias.reduce((a, x) => a + (Number(x.total) || 0), 0);
      let acumulado = 0;
      const gradiente = listaCategorias.filter((x) => x.total > 0).map((x) => {
        const anterior = acumulado;
        acumulado += 100 * x.total / soma;
        return x.cor + " " + anterior.toFixed(4) + "% " + acumulado.toFixed(4) + "%";
      }).join(",");
      const uso = lista(d, "uso");
      const usoCloudflare = cr.dados?.ia_uso;
      const titulos = new Map(eps.map((e) => [slug(e), titulo(e)]));
      itens.forEach((i) => { if (i.provedor) opcoesProvedor.add(i.provedor); });
      $("#sp-provedores", s).innerHTML = [...opcoesProvedor].sort().map((x) => opcao(x, provedor(x))).join("");
      const indicadores = [["Custo hoje", moeda(d.total_hoje, moedaAtual)], ["Ontem, até a mesma hora", moeda(d.total_ontem_equivalente, moedaAtual)], ["Total no período", total]];
      const comp = d.total_hoje != null && d.total_ontem_equivalente != null ? d.total_hoje - d.total_ontem_equivalente : null;
      out.innerHTML = '<div class="sp-metricas">' + indicadores.map(([t, v], i) => '<section class="sp-card sp-kpi"><h2>' +
        esc(t) + '</h2><b>' + esc(v === "—" ? "Sem dados" : v) + '</b>' + (i === 0 && comp != null ? '<span class="sp-delta" data-cor="' +
          (comp > 0 ? "vermelho" : "verde") + '">' + esc((comp > 0 ? "+" : "") + moeda(comp, moedaAtual)) + '</span>' : "") + '</section>').join("") + '</div>' +
        '<div class="sp-divisao">' + card("Distribuição no período", d.total == null ? aviso("Sem valores na moeda selecionada") :
          '<div class="sp-custo-grafico">' + (gradiente ? '<div class="sp-donut" aria-hidden="true" style="--sp-segmentos:' + gradiente +
            '"><b>' + esc(total) + '</b></div>' : "") + '<ul class="sp-legenda">' +
          listaCategorias.map((x) => '<li><i style="--sp-cor:' + x.cor + '" aria-hidden="true"></i><div><strong>' +
            esc(categoriaCusto[x.categoria] || x.categoria) + '</strong><small>' + esc(moeda(x.real, moedaAtual)) + ' reportado · ' +
            esc(moeda(x.estimado, moedaAtual)) + ' estimado</small></div><b>' + esc(moeda(x.total, moedaAtual)) + '</b></li>').join("") + '</ul></div>',
          '<span class="sp-nota">' + esc(periodoTexto(d)) + '</span>') +
        card("Consumo e saldo de créditos", (uso.length ? tabela(["Provedor", "Quantidade", "Unidade"], uso.map((x) =>
          [texto(provedor(x.provedor)), numeral(x.quantidade), texto(x.unidade)])) : aviso("Sem uso registrado")) +
          (typeof usoCloudflare === "string" && usoCloudflare ? campos([["Cloudflare", usoCloudflare]]) :
            '<p class="sp-nota">Saldo de créditos indisponível.</p>')) + '</div>' +
        card("Lançamentos por episódio e provedor", itens.length ? tabela(["Data", "Episódio", "Provedor", "Operação", "Uso", "Valor", "Origem"], itens.map((x) =>
          [esc(data(x.quando, fusoPadrao)), x.episodio ? link(titulos.get(x.episodio) || x.episodio, detalhe(x.episodio)) : "—",
            texto(provedor(x.provedor)), texto(x.operacao), numeral(x.quantidade) + " " + texto(x.unidade),
            esc(moeda(x.valor, x.moeda)), texto(origemCusto[x.origem] || x.origem) +
              (x.tarifa != null ? '<small>Tarifa ' + numeral(x.tarifa) + ' · ' + esc(data(x.tarifa_vigencia)) + '</small>' : '') +
              (x.taxa_conversao != null ? '<small>Conversão ' + numeral(x.taxa_conversao) + ' · ' + esc(data(x.data_conversao)) + '</small>' : '')])) :
          aviso("Sem lançamentos para o filtro", "Os valores aparecem quando o estúdio registra uma medição de uso ou custo."));
    }
    form.addEventListener("submit", (e) => { e.preventDefault(); consultar(); });
    await consultar();
  }

  async function automacoes(alvo, param) {
    const s = tela(alvo, "automacoes", "Automações", "Configure a ordem das etapas e acompanhe as execuções do fluxo.");
    const [ar, er] = await Promise.all([carregar("studio/automacoes"), carregar("episodios")]);
    let flows = lista(ar.dados, "items");
    const eps = lista(er.dados, "episodios");
    if (!flows.length) {
      exibir(s, resposta(ar, "Sem automações disponíveis"));
      return;
    }
    let fluxoID = flows.some((x) => x.id === param) ? param : flows[0].id;
    let rodada = 0;
    const gatilhos = { manual: "Manual", agenda: "Agenda", ideia: "Ideia" };
    if (!exibir(s, '<div class="sp-card sp-barra sp-filtros"><label>Fluxo<select name="fluxo"></select></label>' +
      botao("+ Novo fluxo", 'data-sp-novo-fluxo') + '</div><div class="sp-pilha" data-sp-fluxo aria-live="polite"></div>')) return;
    const out = $("[data-sp-fluxo]", s);
    const selecionar = $("select[name=fluxo]", s);
    function opcoesFluxo() {
      selecionar.innerHTML = flows.map((x) => opcao(x.id, x.nome, fluxoID)).join("");
    }
    function nosHTML(nos) {
      return '<ol class="sp-nos">' + nos.map((no) => '<li data-no="' + esc(no.id) + '"><div><strong>' +
        esc(no.nome || etapaNome(no.id)) + '</strong><div class="sp-acoes">' +
        [['ativo', 'Ativa'], ['opcional', 'Opcional'], ['aprovacao', 'Exige aprovação']].map(([k, t]) =>
          '<label class="sp-check"><input type="checkbox" name="' + k + '"' + (no[k] ? " checked" : "") + '>' + t + '</label>').join("") +
        '</div></div>' + acoes(botao("↑", 'data-ordem="-1" aria-label="Mover ' + esc(no.nome) + ' para cima"'),
          botao("↓", 'data-ordem="1" aria-label="Mover ' + esc(no.nome) + ' para baixo"')) + '</li>').join("") + '</ol>';
    }
    const nosDoForm = (f) => $$("[data-no]", f).map((n) => ({
      id: n.dataset.no, ativo: $("[name=ativo]", n).checked, opcional: $("[name=opcional]", n).checked,
      aprovacao: $("[name=aprovacao]", n).checked,
    }));
    async function render(novo = false) {
      const n = ++rodada;
      const fluxo = flows.find((x) => x.id === fluxoID) || flows[0];
      const base = novo ? { ...(flows.find((x) => x.id === "padrao") || fluxo), nome: "", ativo: true, gatilho: "manual" } : fluxo;
      const nos = lista(base.nos);
      const editor = card(novo ? "Novo fluxo" : fluxo.nome, '<form class="sp-form" data-sp-editar-fluxo><div class="sp-filtros">' +
        '<label>Nome<input name="nome" required maxlength="160" value="' + esc(base.nome) + '"></label>' +
        '<label>Gatilho<select name="gatilho">' + Object.entries(gatilhos).map(([k, v]) => opcao(k, v, base.gatilho)).join("") + '</select></label>' +
        '<label>Tentativas por etapa<input type="number" name="tentativas" min="1" max="20" value="' + esc(base.tentativas) + '" required></label>' +
        '<label>Limite de custo<input type="number" name="limite_custo" min="0" step="0.01" value="' + esc(base.limite_custo ?? "") +
        '" placeholder="Sem limite"></label><label>Moeda<input name="moeda" pattern="[A-Z]{3}" maxlength="3" value="' + esc(base.moeda) + '" required></label>' +
        '<label class="sp-check"><input type="checkbox" name="fluxo_ativo"' + (base.ativo ? " checked" : "") + '>Fluxo ativo</label></div>' +
        nosHTML(nos) + acoes(enviar(novo ? "Criar fluxo" : "Salvar versão"), novo ? botao("Cancelar", 'data-sp-cancelar-editor') : "") +
        statusForm + '</form>', novo ? "" : '<span class="sp-nota">Versão ' + esc(fluxo.versao) + '</span>');
      const caminho = card("Sequência do fluxo", '<ol class="sp-sequencia">' + nos.filter((x) => x.ativo).map((x) =>
        '<li><span>' + esc(x.nome || etapaNome(x.id)) + '</span>' +
        (x.aprovacao ? '<small>Aprovação</small>' : "") + '</li>').join("") + '</ol>');
      out.innerHTML = caminho + editor + (novo ? "" : '<div data-sp-disparo></div><div data-sp-historico class="sp-pilha"></div>');
      const f = $("[data-sp-editar-fluxo]", out);
      function atualizarOrdem() {
        const itens = $$("[data-no]", f);
        itens.forEach((li, i) => {
          $("[data-ordem='-1']", li).disabled = i === 0;
          $("[data-ordem='1']", li).disabled = i === itens.length - 1;
        });
      }
      atualizarOrdem();
      ligacao(f, "[data-ordem]", (b) => {
        const li = b.closest("[data-no]");
        if (Number(b.dataset.ordem) < 0) li.previousElementSibling?.before(li);
        else li.nextElementSibling?.after(li);
        atualizarOrdem();
        if (b.disabled) $("[data-ordem]:enabled", li)?.focus();
        else b.focus();
      });
      ligacao(f, "[data-sp-cancelar-editor]", () => render());
      agir(f, (v) => api("studio/automacoes", { acao: novo ? "criar" : "salvar",
        ...(novo ? {} : { id: fluxo.id, versao_base: fluxo.versao }), nome: v.nome.trim(), ativo: v.fluxo_ativo === "on",
        gatilho: v.gatilho, tentativas: Number(v.tentativas), limite_custo: v.limite_custo === "" ? null : Number(v.limite_custo),
        moeda: v.moeda, nos: nosDoForm(f) }), async (r) => {
        if (!s.isConnected) return;
        const item = r.item;
        fluxoID = item.id;
        flows = flows.some((x) => x.id === item.id) ? flows.map((x) => x.id === item.id ? item : x) : [...flows, item];
        opcoesFluxo();
        toast("Versão salva");
        await render();
      });
      if (novo) { f.elements.nome.focus(); return; }
      const [vr, hr, sr] = await Promise.all([carregar(busca("studio/automacoes", { id: fluxo.id, versoes: 1 })),
        carregar(busca("studio/automacoes", { id: fluxo.id, historico: 1 })),
        fluxo.gatilho === "manual" ? Promise.resolve({}) : carregar("studio/" + (fluxo.gatilho === "agenda" ? "agenda" : "ideias"))]);
      if (n !== rodada || !out.isConnected) return;
      const historico = lista(hr.dados, "items").sort((a, b) => String(b.atualizado).localeCompare(String(a.atualizado)));
      const versoes = lista(vr.dados, "items");
      const origem = new Set(lista(sr.dados, "items").map((x) => x.episodio).filter(Boolean));
      const episodiosAtivos = eps.filter((e) => fluxo.gatilho === "manual" || origem.has(slug(e)));
      const exec = $("[data-sp-disparo]", out);
      exec.innerHTML = card("Iniciar execução", fluxo.ativo && episodiosAtivos.length ? '<form class="sp-acoes" data-sp-disparar><label>Episódio<select name="episodio" required>' +
        opcao("", "Selecione") + episodiosAtivos.map((e) => opcao(slug(e), titulo(e))).join("") + '</select></label>' +
        enviar("Iniciar fluxo") + statusForm + '</form>' :
        (sr.erro ? resposta(sr, "") : aviso(fluxo.ativo ? "Nenhum episódio elegível" : "Fluxo inativo",
          fluxo.ativo ? "Vincule um episódio ao gatilho configurado." : "Ative e salve o fluxo para iniciar uma execução.")));
      const disparar = $("[data-sp-disparar]", exec);
      if (disparar) agir(disparar, (v) => api("studio/automacoes", { acao: "disparar", id: fluxo.id, episodio: v.episodio, gatilho: fluxo.gatilho }),
        async (r) => { toast(r.trabalho ? "Execução adicionada à fila" : "Execução registrada"); if (out.isConnected && n === rodada) await render(); });
      const hist = $("[data-sp-historico]", out);
      const controle = (x, i) => acoes(
        ["erro", "interrompido", "aguardando_revisao", "proposto"].includes(x.status) ? botao("Retomar", 'data-exec="' + i + '" data-acao="retomar"') : "",
        x.plano?.[x.indice]?.opcional && ["erro", "proposto", "aguardando_revisao", "interrompido"].includes(x.status) ?
          botao("Ignorar etapa", 'data-exec="' + i + '" data-acao="ignorar"') : "",
        ["erro", "interrompido", "aguardando_revisao", "proposto"].includes(x.status) ?
          botao("Encerrar fluxo", 'data-exec="' + i + '" data-acao="cancelar"') : "");
      hist.innerHTML = '<div class="sp-divisao">' + card("Histórico de execuções",
        historico.length ? tabela(["Episódio", "Etapa", "Estado", "Atualizado", "Controles"], historico.map((x, i) => [
          x.episodio ? link(titulo(eps.find((e) => slug(e) === x.episodio)) || x.episodio, detalhe(x.episodio)) : "—",
          texto(etapaNome(x.no)), situacao(x.status) + (x.erro ? '<small>' + esc(x.erro) + '</small>' : ""),
          esc(data(x.atualizado)), controle(x, i)])) : resposta(hr, "Nenhuma execução registrada")) +
        card("Versões anteriores", versoes.length ? '<div class="sp-versoes">' + versoes.map((v) =>
          '<details><summary>Versão ' + esc(v.versao) + '</summary>' + campos([["Gatilho", gatilhos[v.gatilho]],
            ["Tentativas", v.tentativas], ["Limite", v.limite_custo == null ? "Sem limite" : moeda(v.limite_custo, v.moeda)]]) +
          '<ol class="sp-lista">' + lista(v.nos).map((x) => '<li>' + esc(x.nome || etapaNome(x.id)) + (x.ativo ? "" : " · Inativa") +
            (x.aprovacao ? " · Aprovação" : "") + (x.opcional ? " · Opcional" : "") + '</li>').join("") +
          '</ol></details>').join("") + '</div>' : resposta(vr, "Sem versões")) + '</div>';
      ligacao(hist, "[data-exec]", (b) => recarregar(b, async () => {
        await api("studio/automacoes", { acao: b.dataset.acao, execucao: historico[Number(b.dataset.exec)].id });
        toast("Execução atualizada");
        if (s.isConnected && n === rodada) await render();
      }));
    }
    opcoesFluxo();
    ligacao(s, "[data-sp-novo-fluxo]", () => render(true));
    selecionar.addEventListener("change", () => { fluxoID = selecionar.value; render(); });
    await render();
  }

  window.StudioPaginas = { calendario, tendencias, nichos, roteiros, narracoes, midia, thumbnails, analytics, custos, automacoes };
})();

