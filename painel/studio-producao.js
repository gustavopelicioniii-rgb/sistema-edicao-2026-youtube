/* Acompanhamento da produção (#/producao/<episódio>): lista "Produzindo" à esquerda e, à direita, as etapas do
   vídeo em tempo real, com cronômetro, contador da etapa ("Nesta etapa 3 de 10"), barra e prévia ao vivo. */
(() => {
  "use strict";
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const $ = (sel, raiz = document) => raiz.querySelector(sel);
  const $$ = (sel, raiz = document) => [...raiz.querySelectorAll(sel)];

  // etapas do motor agrupadas nos passos que aparecem na tela
  const PASSOS = [
    { id: "roteiro", nome: "Roteiro", etapas: ["roteiro"], titulo: "Roteiro em andamento", desc: "Escrevendo o texto e a busca de imagem de cada parágrafo." },
    { id: "narracao", nome: "Narração", etapas: ["narracao"], titulo: "Narração em andamento", desc: "Gerando a voz parágrafo por parágrafo." },
    { id: "midia", nome: "Imagens", etapas: ["midia"], titulo: "Buscando imagens e vídeos", desc: "Vídeos de banco, suas imagens e imagens geradas por IA para cada parágrafo." },
    { id: "cenas", nome: "Cenas", etapas: ["analisar"], titulo: "Lendo as cenas", desc: "Detectando os cortes e entendendo o que aparece em cada cena." },
    { id: "selecao", nome: "Seleção", etapas: ["timeline"], titulo: "Seleção dos takes", desc: "Escolhendo o melhor trecho para cada frase da narração." },
    { id: "montagem", nome: "Montagem", etapas: ["render"], titulo: "Montagem em andamento", desc: "Unindo imagem, voz e trilha no vídeo final." },
    { id: "entrega", nome: "Entrega", etapas: ["thumbnail", "publicacao", "verificar", "shorts"], titulo: "Preparando a entrega", desc: "Thumbnail, título, descrição, verificação do arquivo e Shorts." },
  ];
  const passoDe = (etapa) => PASSOS.findIndex((p) => p.etapas.includes(etapa));
  const STATUS = { rodando: ["Produzindo", "rec"], na_fila: ["Na fila", "fila"], ok: ["Concluído", "ok"], erro: ["Parou com erro", "erro"], cancelado: ["Cancelado", "fila"] };

  const data = (s) => s ? new Date(String(s).replace(" ", "T")) : null;
  const hora = (s) => { const d = data(s); return d ? d.toLocaleTimeString("pt-BR") : "—"; };
  const diaHora = (s) => { const d = data(s); return d ? d.toLocaleDateString("pt-BR", { day: "2-digit", month: "short" }) + ", " + d.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" }) : "—"; };
  function duracao(seg) {
    if (seg == null || !isFinite(seg)) return "—";
    seg = Math.max(0, Math.round(seg));
    const h = Math.floor(seg / 3600), m = Math.floor((seg % 3600) / 60), s = seg % 60;
    return h ? `${h}h ${String(m).padStart(2, "0")}min` : m ? `${m}min ${String(s).padStart(2, "0")}s` : `${s}s`;
  }
  function tempoVideo(seg) {
    if (seg == null || !Number.isFinite(Number(seg))) return "—";
    const s = Math.max(0, Math.floor(seg));
    return String(Math.floor(s / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0");
  }
  const decorrido = (t) => {
    if (!t?.inicio) return null;
    const fim = t.fim && !["rodando", "na_fila"].includes(t.status) ? data(t.fim) : new Date();
    return (fim - data(t.inicio)) / 1000;
  };
  const pctEtapa = (t) => {
    if (!t) return 0;
    if (t.status === "ok") return 100;
    const p = t.progresso;
    return p && p.total ? Math.min(100, Math.round((100 * p.atual) / p.total)) : 0;
  };
  const nomeEtapa = (t) => {
    const i = passoDe(t?.etapa);
    return i >= 0 ? PASSOS[i].nome.toLowerCase() : t?.status === "na_fila" ? "aguardando" : "início";
  };

  let ciclo = null, relogio = null, aba = "acompanhamento";

  function cartao(t, ativo) {
    const [rot, cls] = STATUS[t.status] || [t.status, "fila"];
    const pct = t.status === "ok" ? 100 : pctEtapa(t);
    return `<a class="pp-card ${ativo ? "ativo" : ""}" href="#/producao/${encodeURIComponent(t.episodio)}">
      <div class="pp-card-topo"><span class="pp-selo ${cls}">${t.status === "rodando" ? "<i></i>" : ""}${esc(rot)}</span><small>${esc(diaHora(t.criado))}</small></div>
      <b>${esc(t.titulo || t.episodio)}</b>
      <small class="pp-dim">${esc(t.episodio)} · Atividade ${esc(hora(t.fim || t.inicio || t.criado))}</small>
      <div class="pp-card-pe"><span>${esc(t.status === "ok" ? "entregue" : nomeEtapa(t))}</span><b>${pct}%</b></div>
      <div class="pp-barra fina"><i style="width:${pct}%"></i></div></a>`;
  }

  function lista(trabalhos, atual) {
    const prods = trabalhos.filter((t) => t.tipo === "produzir" && t.episodio);
    const vistos = new Set(), unicos = [];
    for (const t of [...prods].reverse()) if (!vistos.has(t.episodio)) { vistos.add(t.episodio); unicos.push(t); }
    const ativos = unicos.filter((t) => ["rodando", "na_fila"].includes(t.status));
    const recentes = unicos.filter((t) => !["rodando", "na_fila"].includes(t.status)).slice(0, 8);
    return `<div class="pp-grupo"><h2>Produzindo</h2><span class="pp-contagem">${ativos.length}</span></div>
      ${ativos.length ? ativos.map((t) => cartao(t, t.episodio === atual)).join("") : '<p class="pp-dim pp-vazio">Nada em produção agora. <a href="#/novo">Produzir um vídeo</a></p>'}
      ${recentes.length ? `<div class="pp-grupo"><h2>Recentes</h2></div>${recentes.map((t) => cartao(t, t.episodio === atual)).join("")}` : ""}`;
  }

  function stepper(d) {
    const t = d.trabalho, rodando = t && ["rodando", "na_fila"].includes(t.status);
    const atual = rodando ? passoDe(t.etapa) : -1;
    const passos = PASSOS.map((p, i) => {
      const feitas = p.etapas.filter((e) => d.etapas[e]?.status === "ok").length;
      const erro = p.etapas.some((e) => d.etapas[e]?.status === "erro") && !(rodando && i === atual);
      let cls = "", sub = "Pendente";
      if (i === atual) { cls = "agora"; sub = "Em andamento"; }
      else if (rodando && atual >= 0 && i > atual) { sub = "A seguir"; }
      else if (erro) { cls = "erro"; sub = "Parou aqui"; }
      else if (feitas && (feitas === p.etapas.length || i < atual || !rodando)) {
        cls = "feito";
        const seg = p.etapas.reduce((a, e) => a + (d.etapas[e]?.segundos || 0), 0);
        sub = "Concluída · " + duracao(seg);
      } else if (atual > i) { cls = "feito"; sub = "Etapa anterior"; }
      const marca = cls === "feito" ? "✓" : cls === "erro" ? "!" : String(i + 1);
      return `<li class="${cls}"><span class="pp-bola">${marca}</span><b>${p.nome}</b><small>${sub}</small></li>`;
    }).join("");
    const yt = d.youtube;
    const fase = yt?.progresso?.fase;
    const publicar = d.video && yt?.ok && window.StudioPublicar
      ? `<li class="${fase === "erro" ? "erro" : yt.progresso?.ativo || fase === "processando" ? "agora" : fase === "concluido" ? "feito" : ""}"><span class="pp-bola">8</span><b>Publicação</b><small>${esc(StudioPublicar.textoProgresso(yt))}</small></li>` : "";
    return '<ol class="pp-passos">' + passos + publicar + "</ol>";
  }

  function painel(d) {
    const t = d.trabalho, rodando = t && ["rodando", "na_fila"].includes(t.status);
    const i = rodando ? passoDe(t.etapa) : -1;
    const passo = PASSOS[i];
    let titulo, desc;
    if (!t) { titulo = "Sem produção registrada"; desc = "Este episódio não passou pela fila do painel nesta sessão."; }
    else if (t.status === "na_fila") {
      titulo = t.iniciar_em ? "Produção agendada" : "Na fila";
      const horario = t.iniciar_em && new Date(t.iniciar_em).toLocaleString("pt-BR", { timeZone: "America/Sao_Paulo", dateStyle: "short", timeStyle: "short" });
      desc = horario ? "A fila libera esta produção em " + horario + " (horário de Brasília)." : "Começa assim que o trabalho atual terminar.";
    }
    else if (rodando && passo) { titulo = passo.titulo; desc = passo.desc; }
    else if (rodando) { titulo = "Preparando"; desc = "Abrindo o episódio e conferindo o que já está pronto."; }
    else if (t.status === "ok") { titulo = "Vídeo entregue"; desc = "Tudo pronto: assista, escolha a thumbnail e copie título, descrição e tags."; }
    else if (t.status === "erro") { titulo = "A produção parou"; desc = "Veja o motivo na aba Diagnóstico. Dá para continuar de onde parou."; }
    else { titulo = "Produção cancelada"; desc = "Os arquivos já feitos continuam na pasta do episódio."; }
    let p = rodando ? t?.progresso : null;
    if (!p && rodando && passo && passo.etapas.length > 1) {  // entrega: conta as sub-etapas
      const k = passo.etapas.indexOf(t.etapa) + 1;
      const fazendo = { thumbnail: "criando as thumbnails", publicacao: "escrevendo título, descrição e tags",
        verificar: "conferindo o arquivo final", shorts: "cortando os Shorts" }[t.etapa];
      p = { atual: k, total: passo.etapas.length, msg: fazendo };
    }
    const pct = p && p.total ? Math.round((100 * p.atual) / p.total) : pctEtapa(t);
    const exportando = p?.fase === "exportacao";
    const contador = p ? (exportando ? tempoVideo(p.atual) + " de " + tempoVideo(p.total) : `${p.atual} de ${p.total}`) : rodando ? "…" : t?.status === "ok" ? "concluído" : "—";
    if (exportando) {
      titulo = "Exportação em andamento";
      desc = "O FFmpeg está codificando imagem, som e legendas.";
    } else if (p?.fase === "takes") {
      titulo = "Renderizando takes";
    }
    const previa = d.previa
      ? (d.previa.tipo === "imagem" ? `<img src="${esc(d.previa.url)}" alt="Prévia">`
        : `<video src="${esc(d.previa.url)}" ${rodando ? "autoplay muted loop" : "controls"} playsinline preload="metadata"></video>`)
      : `<div class="pp-previa-vazia">${exportando ? "Exportando vídeo" : rodando ? "A prévia aparece quando as primeiras imagens chegarem" : "Sem prévia"}</div>`;
    return `<h2 class="pp-h">${esc(titulo)}</h2><p class="pp-dim">${esc(desc)}</p>
      ${stepper(d)}
      <div class="pp-meio">
        <div class="pp-numeros">
          <div><small>Tempo de produção</small><b data-pp-relogio>${duracao(decorrido(t))}</b></div>
          <div><small>Duração do vídeo</small><b>${tempoVideo(d.duracao_video_s)}</b></div>
          <div><small>Nesta etapa</small><b>${esc(contador)}</b></div>
          ${d.mistura?.clipes_s ? `<div><small>Imagens × vídeo</small><b>${Math.round(d.mistura.imagens_pct)}% · ${Math.round(100 - d.mistura.imagens_pct)}%</b></div>` : ""}
        </div>
        <div class="pp-previa" data-rotulo="${exportando ? "EXPORTANDO" : rodando ? "● AO VIVO" : "PRÉVIA"}">${previa}</div>
      </div>
      <div class="pp-linha-prog"><span>${esc(p?.msg || (rodando ? "trabalhando…" : ""))}</span><b>${p ? (exportando ? pct + "%" : `${p.atual} / ${p.total}`) : ""}</b></div>
      <div class="pp-barra ${rodando && !p ? "indeterminada" : ""}"><i style="width:${rodando && !p ? 30 : pct}%"></i></div>
      <p class="pp-dim pp-nota">${rodando ? "Pode deixar esta página aberta. Quando o vídeo for entregue, os arquivos aparecem aqui." :
        t?.status === "ok" ? `<a href="#/video/${encodeURIComponent(d.nome)}">Abrir o vídeo, thumbnails, título e descrição →</a>` : ""}</p>`;
  }

  function diagnostico(d) {
    const erros = Object.entries(d.etapas).filter(([, e]) => e.status === "erro");
    return (erros.length ? erros.map(([k, e]) => `<div class="pp-erro"><b>${esc(k)}</b><span>${esc(e.erro)}</span></div>`).join("") : "") +
      `<pre class="pp-log">${esc(d.linhas.join("\n") || "Sem log nesta sessão.")}</pre>`;
  }

  function arquivos(d) {
    if (!d.arquivos.length) return '<p class="pp-dim">Os arquivos aparecem aqui quando a produção entregar.</p>';
    return `<ul class="pp-arquivos">${d.arquivos.map((a) => `<li><a href="${esc(a.url)}" target="_blank" rel="noopener">${esc(a.nome)}</a><small>${a.mb} MB</small></li>`).join("")}</ul>${d.video ? '<div data-pp-publicar></div>' : ""}`;
  }

  function corpo(d) {
    const t = d.trabalho, rodando = t && ["rodando", "na_fila"].includes(t.status);
    const abas = [["acompanhamento", "Acompanhamento"], ["diagnostico", "Diagnóstico"], ["arquivos", "Arquivos"]];
    const conteudo = aba === "diagnostico" ? diagnostico(d) : aba === "arquivos" ? arquivos(d) : painel(d);
    return `<header class="pp-cabeca"><div>
        <h1>${esc(d.titulo)}</h1>
        <p class="pp-dim">${esc(d.perfil || "")} · Pedido ${esc(diaHora(t?.criado || d.criado))} · ID ${esc(t?.id || "—")}</p></div>
        ${d.thumbnail ? `<img class="pp-thumb" src="${esc(d.thumbnail)}" alt="">` : ""}</header>
      <div class="pp-caixa">
        <nav class="pp-abas">${abas.map(([k, r]) => `<button type="button" data-pp-aba="${k}" class="${aba === k ? "ativa" : ""}">${r}</button>`).join("")}
          ${d.tem_timeline ? `<a href="#/edicao/${encodeURIComponent(d.nome)}">Editar timeline</a>` : ""}
          <a href="#/video/${encodeURIComponent(d.nome)}">Tags e descrição</a></nav>
        <div class="pp-conteudo">${conteudo}</div>
      </div>
      <footer class="pp-rodape"><span class="pp-dim">A produção continua mesmo com esta página fechada.</span>
        ${rodando ? `<button type="button" class="pp-parar" data-pp-parar="${esc(t.id)}">Parar produção</button>` : ""}</footer>`;
  }

  async function producao(alvo, param) {
    clearTimeout(ciclo); clearInterval(relogio);
    alvo.innerHTML = `<div class="pp"><aside class="pp-lista" data-pp-lista><p class="pp-dim">Carregando…</p></aside>
      <section class="pp-detalhe" data-pp-detalhe aria-live="polite"><p class="pp-dim">Carregando…</p></section></div>`;
    const raiz = $(".pp", alvo);
    let nome = param || "";
    let ultimo = "";
    async function passo() {
      if (!raiz.isConnected) return;
      let estado;
      try { estado = await api("estado"); } catch { ciclo = setTimeout(passo, 3000); return; }
      if (!nome) {  // sem episódio na rota: o que está rodando, ou o mais recente
        const prods = estado.trabalhos.filter((t) => t.tipo === "produzir" && t.episodio);
        const alvoT = prods.find((t) => t.status === "rodando") || prods.find((t) => t.status === "na_fila") || prods[prods.length - 1];
        if (alvoT) nome = alvoT.episodio;
      }
      $("[data-pp-lista]", raiz).innerHTML = lista(estado.trabalhos, nome);
      const det = $("[data-pp-detalhe]", raiz);
      if (!nome) {
        det.innerHTML = '<div class="pp-caixa pp-conteudo"><h2 class="pp-h">Nenhuma produção ainda</h2><p class="pp-dim">Quando você clicar em Produzir, o vídeo aparece aqui com cada etapa em tempo real.</p><p><a class="os-button primary" href="#/novo">Novo vídeo</a></p></div>';
      } else {
        try {
          const d = await api("acompanhar/" + encodeURIComponent(nome));
          if (aba === "acompanhamento" && d.youtube && window.StudioPublicar) {
            d.youtube = await StudioPublicar.consultarProcessamento(nome, d.youtube);
          }
          // só redesenha se algo mudou (evita reiniciar a prévia de vídeo a cada segundo)
          const assinatura = JSON.stringify([aba, d.trabalho?.status, d.trabalho?.etapa, d.trabalho?.progresso, d.previa?.url,
            Object.keys(d.etapas).length, d.duracao_video_s, aba === "diagnostico" ? d.linhas.length : 0, d.arquivos.length,
            aba === "acompanhamento" ? d.youtube : null]);
          if (assinatura !== ultimo) {
            ultimo = assinatura;
            det.innerHTML = corpo(d);
            const publicar = $("[data-pp-publicar]", det);
            if (publicar && window.StudioPublicar) StudioPublicar.montar(publicar, nome, {
              entregue: !["na_fila", "rodando", "erro", "cancelado"].includes(d.trabalho?.status),
            }).catch((e) => { publicar.textContent = e.message; });
            $$("[data-pp-aba]", det).forEach((b) => b.addEventListener("click", () => { aba = b.dataset.ppAba; ultimo = ""; passo(); }));
            $("[data-pp-parar]", det)?.addEventListener("click", async (e) => {
              if (!confirm("Parar esta produção? O que já foi feito fica salvo e dá para continuar depois.")) return;
              try { await api(`trabalho/${encodeURIComponent(e.currentTarget.dataset.ppParar)}/cancelar`, {}); toast("Produção parada"); }
              catch (err) { toast(err.message, true); }
            });
          }
          clearInterval(relogio);
          if (d.trabalho && ["rodando", "na_fila"].includes(d.trabalho.status)) {
            relogio = setInterval(() => {
              const r = $("[data-pp-relogio]", det);
              if (!r || !raiz.isConnected) return clearInterval(relogio);
              r.textContent = duracao(decorrido(d.trabalho));
            }, 1000);
          }
        } catch (e) {
          det.innerHTML = `<div class="pp-caixa pp-conteudo"><p class="pp-dim">${esc(e.message)}</p></div>`;
        }
      }
      ciclo = setTimeout(passo, estado.ocupado ? 1500 : 4000);
    }
    await passo();
  }

  window.StudioProducao = { producao };
})();
