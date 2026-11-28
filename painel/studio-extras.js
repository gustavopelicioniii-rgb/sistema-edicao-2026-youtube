(function studioExtras() {
  const bloco = (titulo, corpo) => '<section class="caixa form-linhas os-integration"><h2>' + titulo + "</h2>" + corpo + "</section>";
  const fuso = "America/Sao_Paulo";
  const formatoBrasilia = new Intl.DateTimeFormat("pt-BR", {dateStyle: "short", timeStyle: "short", timeZone: fuso});
  const dataBrasilia = (data) => formatoBrasilia.format(new Date(data));
  const endpoint = (episodio, acao = "status") => "studio/publicar?" + new URLSearchParams({episodio, acao});
  const html = (valor) => esc(String(valor ?? ""));
  const linkExterno = (url, texto) => '<a target="_blank" rel="noopener noreferrer" href="' + url + '">' + texto + "</a>";
  const mensagem = (r) => r?.erro?.mensagem || r?.erro || "A operação não foi concluída.";

  function exigirOk(r) {
    if (!r || r.ok === false) throw new Error(mensagem(r));
    return r;
  }

  function avatarCanal(canal) {
    const nome = html(canal?.titulo || canal?.id || "Canal sem conexão");
    const avatar = canal?.avatar_url;
    const imagem = typeof avatar === "string" && /^https:\/\/(?:[a-z0-9-]+\.)*(?:googleusercontent\.com|ggpht\.com|ytimg\.com)\//.test(avatar)
      ? '<img src="' + html(avatar) + '" alt="" width="40" height="40" referrerpolicy="no-referrer" style="border-radius:50%;object-fit:cover">'
      : "";
    return '<span style="display:inline-flex;align-items:center;gap:10px">' + imagem + "<b>" + nome + "</b></span>";
  }

  async function config(alvo) {
    const dados = exigirOk(await api("studio/integracoes"));
    if (estado.rota !== "config") return;
    const area = document.createElement("div");
    const yt = dados.youtube || {};
    const ga = dados.garimpo || {};
    area.innerHTML = bloco("YouTube", '<div id="studio-guia-youtube" class="form-linhas">'
      + '<p>Use a conta do canal que vai receber os vídeos. O Studio OS guarda a autorização no computador.</p>'
      + '<ol class="studio-passos-youtube"><li>Crie ou selecione um projeto em '
      + linkExterno("https://console.cloud.google.com/projectcreate", "Google Cloud")
      + " e ative a " + linkExterno("https://console.cloud.google.com/apis/library/youtube.googleapis.com", "YouTube Data API v3")
      + ". Para métricas, ative também " + linkExterno("https://console.cloud.google.com/apis/library/youtubeanalytics.googleapis.com", "YouTube Analytics")
      + " e " + linkExterno("https://console.cloud.google.com/apis/library/youtubereporting.googleapis.com", "YouTube Reporting") + ".</li>"
      + "<li>Em " + linkExterno("https://console.cloud.google.com/auth/audience", "Público-alvo")
      + ", escolha Externo, mantenha Em teste e adicione seu e-mail como usuário de teste.</li>"
      + "<li>Em " + linkExterno("https://console.cloud.google.com/auth/clients", "Clientes")
      + ', crie um cliente OAuth do tipo App para computador. Preencha <code>STUDIO_YOUTUBE_CLIENT_ID</code> e '
      + '<code>STUDIO_YOUTUBE_CLIENT_SECRET</code> no <code>.env</code> local e recarregue o painel.</li>'
      + "<li>Escolha as permissões abaixo, autorize no Google e use <b>Testar conexão</b> para conferir nome e avatar.</li></ol>"
      + '<p class="dim">O token de atualização de um app externo em teste dura sete dias com permissões do YouTube. '
      + 'Reconecte ao expirar. Ao colocar o app em produção, o Google pode exigir verificação OAuth.</p>'
      + '<div data-canal-youtube aria-live="polite"></div>'
      + (yt.configurado ? '<form class="form-linhas" data-youtube>'
        + '<label class="marcar"><input type="checkbox" name="analytics" checked> Consultar métricas</label>'
        + '<label class="marcar"><input type="checkbox" name="monetario"' + (yt.recursos?.receita ? " checked" : "") + "> Incluir receita</label>"
        + '<label class="marcar"><input type="checkbox" name="upload"' + (yt.recursos?.publicar ? " checked" : "") + "> Autorizar envio de vídeo e capa</label>"
        + '<label class="marcar"><input type="checkbox" name="agendar"' + (yt.recursos?.agendar ? " checked" : "") + "> Autorizar agendamento e mudança de privacidade</label>"
        + '<div class="barra-acoes"><button class="os-button primary">' + (yt.conectado ? "Reconectar canal" : "Conectar canal") + "</button>"
        + '<button class="os-button" data-youtube-test type="button" ' + (yt.conectado ? "" : "disabled") + ">Testar conexão</button>"
        + (yt.conectado ? '<button class="os-button" data-youtube-disconnect type="button">Desconectar</button>' : "")
        + "</div></form>" : '<p class="dim">Adicione as credenciais do app para habilitar a conexão.</p>')
      + '<div data-oauth-result aria-live="polite"></div></div>')
      + bloco("Garimpo", '<p>' + (ga.configurado ? "Conector local configurado." : "Configure GARIMPO_PANEL_URL no .env para buscar a partir do painel local do Garimpo. O Radar oferece importação de um resultado JSON.")
        + '</p><a class="os-button" href="#/tendencias">Abrir Radar de tendências</a>')
      + bloco("Painel clássico", '<p>Acesse o painel anterior para retomar o fluxo que você já usa.</p><a class="os-button" href="/classico">Abrir painel clássico</a>');
    alvo.querySelector(".entrada")?.append(area);
    const output = area.querySelector("[data-oauth-result]");
    const canal = area.querySelector("[data-canal-youtube]");
    function mostrarCanal(info) {
      canal.innerHTML = info.canal ? avatarCanal(info.canal) : '<p class="dim">Nenhum canal conectado.</p>';
    }
    mostrarCanal(yt);
    area.querySelector("[data-youtube]")?.addEventListener("submit", async (event) => {
      event.preventDefault();
      const campos = event.currentTarget.elements;
      const botao = event.submitter;
      if (botao) botao.disabled = true;
      output.textContent = "Preparando autorização...";
      try {
        const r = exigirOk(await api("studio/youtube", {acao: "conectar", analytics: campos.analytics.checked,
          monetario: campos.monetario.checked, upload: campos.upload.checked, agendar: campos.agendar.checked}));
        const u = new URL(r.url_autorizacao);
        if (u.origin !== "https://accounts.google.com") throw new Error("Endereço de autorização inesperado.");
        output.innerHTML = '<a class="os-button" href="' + html(u.href) + '" target="_blank" rel="noopener noreferrer">Autorizar no Google ↗</a> '
          + '<button class="os-button" type="button">Já autorizei</button>';
        output.querySelector("button").onclick = async () => {
          try {
            const atual = exigirOk(await api("studio/youtube"));
            if (atual.estado === "autorizando") {
              output.querySelector("button").textContent = "Aguardando Google. Conferir novamente";
            } else if (atual.ultimo_erro) {
              output.textContent = atual.ultimo_erro.mensagem;
            } else {
              await telaConfig(alvo);
            }
          } catch (err) { output.textContent = err.message; }
        };
      } catch (err) { output.textContent = err.message; }
      finally { if (botao) botao.disabled = false; }
    });
    area.querySelector("[data-youtube-test]")?.addEventListener("click", async (event) => {
      const botao = event.currentTarget;
      botao.disabled = true;
      output.textContent = "Consultando o canal no YouTube...";
      try {
        const r = exigirOk(await api("studio/youtube", {acao: "verificar", canal_id: yt.canal.id}));
        mostrarCanal(r);
        output.textContent = "Conexão confirmada.";
      } catch (err) { output.textContent = err.message; }
      finally { botao.disabled = false; }
    });
    area.querySelector("[data-youtube-disconnect]")?.addEventListener("click", async () => {
      try { exigirOk(await api("studio/youtube", {acao: "desconectar", canal_id: yt.canal.id})); await telaConfig(alvo); }
      catch (err) { output.textContent = err.message; }
    });
  }

  const tagsDoCampo = (texto) => texto.split(",").map((tag) => tag.trim()).filter(Boolean);
  const bytes = (texto) => new TextEncoder().encode(texto).length;
  const caracteres = (texto) => Array.from(texto).length;
  function custoTags(tags) {
    return tags.reduce((n, tag) => n + caracteres(tag) + (tag.includes(" ") ? 2 : 0), Math.max(0, tags.length - 1));
  }

  function validarRevisao({titulo, descricao, tags, modo, agendarEm, confirmado, confirmarPublico}, agora = Date.now()) {
    if (!titulo.trim() || caracteres(titulo) > 100 || /[<>\x00-\x1f\x7f]/.test(titulo)) {
      return "Use um título de até 100 caracteres, sem < ou >.";
    }
    if (bytes(descricao) > 5000 || /[<>\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/.test(descricao)) {
      return "Use uma descrição de até 5000 bytes UTF-8, sem < ou >.";
    }
    if (custoTags(tags) > 500 || tags.some((tag) => /[<>\x00-\x1f\x7f]/.test(tag))) {
      return "Use tags de texto com tamanho combinado de até 500 caracteres.";
    }
    if (modo === "agendado") {
      const instante = Date.parse(agendarEm);
      if (!Number.isFinite(instante) || instante <= agora + 60000) return "Escolha um horário pelo menos um minuto no futuro.";
    }
    if (!confirmado) return "Confirme o canal, os metadados e a visibilidade.";
    if (modo === "public" && !confirmarPublico) return "Confirme separadamente que o vídeo ficará público.";
    return null;
  }

  function textoProgresso({recibo, progresso} = {}) {
    const fase = progresso?.fase;
    if (fase === "erro") return progresso.erro?.mensagem || "A publicação encontrou um erro.";
    if (fase === "interrompido") return "Envio interrompido. Retome a mesma tentativa.";
    if (fase === "enviando") return "Enviando ao YouTube · " + (progresso.percentual ?? 0) + "%";
    if (fase === "processando") return "Processando no YouTube";
    if (fase === "capa") return "Enviando thumbnail";
    if (fase === "agendando") return "Confirmando o agendamento";
    if (fase === "privacidade") return "Confirmando a visibilidade";
    if (recibo?.estado === "publicado") return "Publicado no YouTube";
    if (recibo?.estado === "agendado" && recibo.agendado_em) return "Agendado para " + dataBrasilia(recibo.agendado_em) + " (Brasília)";
    if (recibo?.privacidade === "unlisted") return "Não listado no YouTube";
    if (recibo?.privacidade === "private") return "Privado no YouTube";
    return recibo?.video_id ? "Vídeo recebido pelo YouTube" : "Aguardando envio";
  }

  function renderProgresso(alvo, dados) {
    const {recibo, progresso} = dados;
    const barra = progresso?.fase === "enviando" && Number.isFinite(progresso.percentual)
      ? '<progress aria-label="Progresso do upload" max="100" value="' + progresso.percentual + '" style="width:100%;accent-color:#fa443a"></progress>' : "";
    const link = /^https:\/\/www\.youtube\.com\/watch\?v=[A-Za-z0-9_-]{11}$/.test(recibo?.url || "")
      ? ' <a href="' + html(recibo.url) + '" target="_blank" rel="noopener noreferrer">Abrir vídeo ↗</a>' : "";
    const conteudo = '<p><b>' + html(textoProgresso(dados)) + "</b>"
      + (recibo?.video_id ? ' <span class="dim">· ID ' + html(recibo.video_id) + "</span>" : "")
      + link + "</p>" + barra;
    if (alvo.innerHTML !== conteudo) alvo.innerHTML = conteudo;
  }

  function linksExportacao(revisao) {
    const links = [["publicar_md", "PUBLICAR.md"], ["video", "Vídeo final"], ["thumbnail", "Thumbnail principal"]];
    return links.map(([campo, nome]) => revisao.arquivos[campo]
      ? '<a class="os-button" href="' + html(revisao.arquivos[campo]) + '" download>' + nome + "</a>" : "").join("");
  }

  function baixarRevisao(revisao, campos) {
    const texto = ["# Pacote de publicação", "## Título", campos.titulo, "## Descrição", campos.descricao,
      "## Tags", campos.tags.join(", "), "## Declarações",
      "- Conteúdo alterado ou sintético: " + (campos.sintetico ? "sim" : "não"),
      "- Feito para crianças: " + (campos.infantil ? "sim" : "não"),
      ...revisao.avisos.map((aviso) => "- " + aviso)].join("\n\n");
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([texto], {type: "text/markdown;charset=utf-8"}));
    link.download = "PUBLICAR.md";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1500);
  }

  function criarDialogo(corpo) {
    const anterior = document.querySelector("#studio-publicar-dialog");
    if (anterior) {
      anterior.close();
      anterior.remove();
    }
    const dialogo = document.createElement("dialog");
    dialogo.id = "studio-publicar-dialog";
    dialogo.setAttribute("aria-labelledby", "studio-publicar-titulo");
    dialogo.style.cssText = "box-sizing:border-box;width:min(720px,calc(100% - 24px));max-height:calc(100dvh - 28px);padding:0;border:1px solid #41434b;border-radius:14px;background:#18191d;color:#f8f8fa;color-scheme:dark;";
    dialogo.innerHTML = '<style>#studio-publicar-dialog::backdrop{background:#000b} #studio-publicar-dialog textarea{min-height:125px;resize:vertical} #studio-publicar-dialog summary{cursor:pointer} #studio-publicar-dialog img{display:block;max-width:100%}</style>'
      + '<section class="form-linhas" style="padding:clamp(14px,4vw,26px)">'
      + '<header class="barra-acoes" style="justify-content:space-between"><h2 id="studio-publicar-titulo">Revisar publicação</h2>'
      + '<button class="os-button" type="button" data-fechar autofocus>Fechar</button></header>' + corpo + "</section>";
    document.body.append(dialogo);
    dialogo.querySelector("[data-fechar]").onclick = () => dialogo.close();
    dialogo.addEventListener("close", () => dialogo.remove(), {once: true});
    dialogo.showModal();
    return dialogo;
  }

  async function abrirPublicacao(episodio, {exportar = false} = {}) {
    const [dados, agenda] = await Promise.all([
      api(endpoint(episodio, "revisao")),
      exportar ? Promise.resolve({items: []}) : api("studio/agenda?" + new URLSearchParams({episodio})),
    ]);
    let atual = exigirOk(dados);
    const revisao = atual.revisao;
    const yt = revisao.youtube;
    const recursos = yt.recursos || {};
    const datas = (agenda.items || []).filter((item) => item.status === "planejado" && Date.parse(item.data) > Date.now() + 60000);
    const modoInicial = revisao.agendar_em ? "agendado" : revisao.privacidade;
    const saida = linksExportacao(revisao);
    const guia = '<a href="#/config" data-abrir-guia>Configurar YouTube e abrir o guia</a>';
    const podeEnviar = revisao.pronto && recursos.publicar && (revisao.aprovado || revisao.registrado);
    const camposTravados = revisao.registrado;
    const titulos = [...new Set(revisao.titulos_alternativos)].filter((t) => typeof t === "string" && t !== revisao.titulo);
    const aviso = revisao.canal_esperado && !yt.canal ? "Conecte o canal vinculado a este perfil (" + html(revisao.canal_esperado) + ")."
      : !recursos.publicar ? "Autorize o envio em Configurações > YouTube."
      : !revisao.pronto ? "Gere o vídeo final e seu pacote de publicação."
      : !revisao.aprovado && !revisao.registrado ? "Aprove o pacote de publicação para habilitar o envio." : "";
    const dialogo = criarDialogo('<div class="form-linhas"><div class="barra-acoes">' + avatarCanal(yt.canal)
      + (revisao.perfil ? '<span class="dim">Perfil ' + html(revisao.perfil) + "</span>" : "") + "</div>"
      + (aviso ? '<p class="dim">' + aviso + ' ' + (!recursos.publicar ? guia
        : !revisao.aprovado && !revisao.registrado ? '<a href="#/video/' + encodeURIComponent(episodio)
          + '" data-abrir-guia>Revisões do vídeo</a>' : "") + "</p>" : "")
      + '<div data-estado aria-live="polite"></div></div>'
      + '<form class="form-linhas" data-revisao novalidate>'
      + '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,230px),1fr));gap:16px;align-items:start">'
      + '<div class="form-linhas"><label>Título <input name="titulo" value="' + html(revisao.titulo) + '"></label><span class="dim" data-titulo-contagem></span>'
      + (titulos.length && !camposTravados ? '<label>Escolher título sugerido<select name="sugestao"><option value="">Escolha uma opção</option>'
        + titulos.map((t) => '<option>' + html(t) + "</option>").join("") + "</select></label>" : "")
      + '<label>Visibilidade <select name="modo"><option value="private">Privado</option>'
      + [["unlisted", "Não listado"], ["agendado", "Agendado"], ["public", "Público"]].map(([valor, nome]) =>
        '<option value="' + valor + '"' + (!recursos.agendar && modoInicial !== valor ? " disabled" : "") + ">" + nome + "</option>").join("")
      + "</select></label>"
      + (!recursos.agendar && yt.configurado ? '<p class="dim">Para agendar ou mudar a visibilidade, autorize a permissão correspondente em Configurações.</p>' : "")
      + '<div data-agendamento class="form-linhas" hidden>'
      + (datas.length ? '<label>Calendário editorial<select name="agenda"><option value="">Escolher outra data</option>'
        + datas.map((item) => '<option value="' + html(item.id) + '">' + html(dataBrasilia(item.data)) + "</option>").join("") + "</select></label>" : "")
      + '<label>Data e hora de Brasília <input name="data" type="datetime-local"></label></div></div>'
      + (revisao.arquivos.thumbnail ? '<figure style="margin:0"><img src="' + html(revisao.arquivos.thumbnail)
        + '" alt="Thumbnail principal" style="aspect-ratio:16/9;object-fit:cover;width:100%;border-radius:8px"><figcaption class="dim">Thumbnail principal</figcaption></figure>' : "")
      + '</div><label>Descrição com capítulos e créditos<textarea name="descricao" rows="6">' + html(revisao.descricao) + "</textarea></label>"
      + '<span class="dim" data-desc-contagem></span><label>Tags separadas por vírgula <input name="tags" value="' + html(revisao.tags.join(", ")) + '"></label>'
      + '<span class="dim" data-tags-contagem></span><label class="marcar"><input name="kids" type="checkbox"' + (revisao.feito_para_criancas ? " checked" : "") + "> Feito para crianças</label>"
      + '<label class="marcar"><input name="sintetico" type="checkbox"' + (revisao.conteudo_sintetico ? " checked" : "") + "> Conteúdo alterado ou sintético</label>"
      + (revisao.motivo_sintetico ? '<p class="dim">' + html(revisao.motivo_sintetico) + "</p>" : "")
      + (revisao.avisos.length ? '<details><summary>Avisos do pacote</summary><ul>' + revisao.avisos.map((a) => "<li>" + html(a) + "</li>").join("") + "</ul></details>" : "")
      + '<label class="marcar"><input name="confirmado" type="checkbox"> Confirmo o canal, os metadados e a visibilidade.</label>'
      + '<label data-publico hidden><input name="publico" type="checkbox"> Confirmo que o vídeo ficará visível para qualquer pessoa.</label>'
      + '<p role="alert" data-erro></p><div class="barra-acoes"><button type="submit" class="os-button primary" data-enviar>'
      + "Enviar como privado</button><button type=\"button\" class=\"os-button\" data-verificar hidden>Atualizar estado do YouTube</button></div></form>"
      + '<details data-exportacao' + (exportar ? " open" : "") + '><summary>Exportar pacote</summary><div class="barra-acoes" style="margin-top:10px">'
      + (saida || '<span class="dim">Arquivos de publicação indisponíveis.</span>')
      + (revisao.pronto ? '<button class="os-button" type="button" data-baixar-revisao>Baixar metadados desta revisão</button>' : "") + "</div></details>");
    const form = dialogo.querySelector("form");
    const campos = form.elements;
    const enviar = dialogo.querySelector("[data-enviar]");
    const verificar = dialogo.querySelector("[data-verificar]");
    const saidaEstado = dialogo.querySelector("[data-estado]");
    const erro = dialogo.querySelector("[data-erro]");
    const [contTitulo, contDesc, contTags] = dialogo.querySelectorAll("[data-titulo-contagem], [data-desc-contagem], [data-tags-contagem]");
    let ocupado = false;
    let travado = camposTravados;
    const dadosForm = () => ({
      titulo: campos.titulo.value, descricao: campos.descricao.value, tags: tagsDoCampo(campos.tags.value),
      infantil: campos.kids.checked, sintetico: campos.sintetico.checked, modo: campos.modo.value,
      confirmado: campos.confirmado.checked, confirmarPublico: campos.publico.checked,
      agendarEm: datas.find((item) => item.id === campos.agenda?.value)?.data
        || (campos.data.value ? campos.data.value + ":00-03:00" : ""),
    });
    const formatarCampoData = (data) => {
      const partes = new Intl.DateTimeFormat("sv-SE", {dateStyle: "short", timeStyle: "short", timeZone: fuso}).format(new Date(data));
      return partes.replace(" ", "T");
    };
    campos.modo.value = modoInicial;
    if (revisao.agendar_em) campos.data.value = formatarCampoData(revisao.agendar_em);
    if (campos.agenda) campos.agenda.onchange = () => {
      const data = datas.find((item) => item.id === campos.agenda.value)?.data;
      if (data) campos.data.value = formatarCampoData(data);
      atualizar();
    };
    if (campos.sugestao) campos.sugestao.onchange = () => {
      if (campos.sugestao.value) campos.titulo.value = campos.sugestao.value;
      atualizar();
    };
    function atualizar() {
      renderProgresso(saidaEstado, atual);
      const {recibo, progresso} = atual;
      if (recibo && !travado && !ocupado) {
        dialogo.close();
        void abrirPublicacao(episodio, {exportar}).catch((err) => toast(err.message, true));
        return;
      }
      travado ||= !!recibo && ocupado;
      const modo = campos.modo.value;
      dialogo.querySelector("[data-agendamento]").hidden = modo !== "agendado";
      dialogo.querySelector("[data-publico]").hidden = modo !== "public";
      for (const nome of ["titulo", "descricao", "tags", "kids", "sintetico", "modo", "agenda", "data", "sugestao"]) {
        if (campos[nome]) campos[nome].disabled = ocupado || travado || (nome === "data" && !!campos.agenda?.value);
      }
      contTitulo.textContent = caracteres(campos.titulo.value) + "/100 caracteres";
      contDesc.textContent = bytes(campos.descricao.value) + "/5000 bytes";
      contTags.textContent = custoTags(tagsDoCampo(campos.tags.value)) + "/500 caracteres";
      const finalizado = ["concluido", "processando"].includes(progresso?.fase) && !progresso?.ativo;
      enviar.hidden = exportar || finalizado;
      enviar.disabled = ocupado || !podeEnviar || !!progresso?.ativo;
      enviar.textContent = travado ? "Retomar envio" : ({
        private: "Enviar como privado", unlisted: "Enviar como não listado",
        agendado: "Enviar e agendar", public: "Enviar e tornar público",
      })[modo];
      verificar.hidden = !recibo?.video_id;
      verificar.disabled = ocupado || !!progresso?.ativo;
    }
    let consulta;
    let consultaRemota;
    let verificacoesRestantes = 0;
    function consultar() {
      clearTimeout(consulta);
      if (!dialogo.open) return;
      consulta = setTimeout(async () => {
        try {
          const r = exigirOk(await api(endpoint(episodio)));
          if (dialogo.open) { atual = r; atualizar(); }
        } catch (err) {
          if (dialogo.open && ocupado) erro.textContent = err.message;
        }
        consultar();
      }, ocupado || atual.progresso?.ativo ? 1000 : 4500);
    }
    atualizar();
    consultar();
    form.addEventListener("input", atualizar);
    dialogo.querySelector("[data-abrir-guia]")?.addEventListener("click", () => dialogo.close());
    dialogo.querySelector("[data-baixar-revisao]")?.addEventListener("click", () => baixarRevisao(revisao, dadosForm()));
    dialogo.addEventListener("close", () => {
      clearTimeout(consulta);
      clearTimeout(consultaRemota);
    }, {once: true});

    async function operar(pedido, manual = true) {
      clearTimeout(consultaRemota);
      if (manual) verificacoesRestantes = 6;
      ocupado = true;
      atualizar();
      consultar();
      erro.textContent = "";
      let codigo;
      try {
        const r = await api("studio/publicar", {episodio, ...pedido});
        codigo = r.erro?.codigo;
        if (r.recibo || r.progresso) atual = r;
        if (r.recibo) travado = true;
        exigirOk(r);
        if (r.aviso_calendario) erro.textContent = r.aviso_calendario;
        if (dialogo.open && r.progresso?.fase === "processando" && verificacoesRestantes > 0) {
          verificacoesRestantes -= 1;
          consultaRemota = setTimeout(() => {
            if (dialogo.open && !ocupado && atual.progresso?.fase === "processando") {
              void operar({acao: "verificar"}, false);
            }
          }, 15000);
        }
      } catch (err) {
        erro.textContent = err.message;
        if (["cota_excedida", "limite_envio"].includes(codigo || atual.progresso?.erro?.codigo)) {
          dialogo.querySelector("[data-exportacao]").open = true;
        }
      } finally {
        ocupado = false;
        if (dialogo.open) { atualizar(); consultar(); }
      }
    }
    form.onsubmit = (event) => {
      event.preventDefault();
      if (enviar.disabled || enviar.hidden) return;
      const r = dadosForm();
      if (travado) {
        if (!r.confirmado || (r.modo === "public" && !r.confirmarPublico)) {
          erro.textContent = "Confirme novamente a tentativa registrada.";
          return;
        }
        void operar({acao: "retomar", confirmado: true, confirmado_publico: r.confirmarPublico});
        return;
      }
      const problema = validarRevisao(r);
      if (problema) { erro.textContent = problema; return; }
      const pedido = {acao: "enviar", canal_id: yt.canal.id, confirmado: true, confirmado_publico: r.confirmarPublico,
        titulo: r.titulo.trim(), descricao: r.descricao, tags: r.tags, feito_para_criancas: r.infantil,
        conteudo_sintetico: r.sintetico, privacidade: r.modo === "agendado" ? "private" : r.modo, versao: revisao.versao};
      if (r.modo === "agendado") {
        pedido.agendar_em = r.agendarEm;
        if (campos.agenda?.value) pedido.agenda_id = campos.agenda.value;
      }
      void operar(pedido);
    };
    verificar.onclick = () => void operar({acao: "verificar"});
    return dialogo;
  }

  const ultimaConsultaRemota = new Map();
  async function consultarProcessamento(episodio, dados) {
    if (dados?.progresso?.fase !== "processando" || dados.progresso.ativo || !dados.recibo?.video_id
        || document.visibilityState === "hidden") return dados;
    const agora = Date.now();
    if (agora - (ultimaConsultaRemota.get(episodio) || 0) < 30000) return dados;
    ultimaConsultaRemota.set(episodio, agora);
    try {
      return exigirOk(await api("studio/publicar", {episodio, acao: "verificar"}));
    } catch {
      return dados;
    }
  }

  async function montarPublicacao(alvo, episodio, {entregue = true} = {}) {
    if (!alvo || !episodio) return;
    const nome = typeof episodio === "string" ? episodio : episodio.nome;
    if (!nome || alvo.dataset.studioPublicar === nome) return;
    alvo.dataset.studioPublicar = nome;
    let dados;
    try {
      dados = exigirOk(await api(endpoint(nome, "revisao")));
    } catch (err) {
      delete alvo.dataset.studioPublicar;
      throw err;
    }
    if (!alvo.isConnected || alvo.dataset.studioPublicar !== nome) return;
    const r = dados.revisao;
    const disponivel = entregue && r.pronto && (r.youtube.recursos?.publicar || !!dados.recibo?.video_id);
    alvo.innerHTML = '<div class="form-linhas"><h3>Publicação</h3><div data-publicacao-estado aria-live="polite"></div>'
      + '<div class="barra-acoes"><button class="os-button primary" type="button" data-abrir-publicacao '
      + (disponivel ? "" : "disabled") + '>' + (dados.recibo ? "Revisar publicação no YouTube" : "Publicar no YouTube") + "</button>"
      + (Object.keys(r.arquivos).length ? '<button class="os-button" type="button" data-exportar-publicacao>Exportar pacote</button>' : "")
      + (!r.youtube.recursos?.publicar ? '<a href="#/config">Configurar YouTube e abrir o guia</a>' : "") + "</div></div>";
    const saida = alvo.querySelector("[data-publicacao-estado]");
    renderProgresso(saida, dados);
    const abrir = (opcoes) => abrirPublicacao(nome, opcoes).catch((err) => toast(err.message, true));
    const botao = alvo.querySelector("[data-abrir-publicacao]");
    botao.onclick = () => abrir({exportar: false});
    alvo.querySelector("[data-exportar-publicacao]")?.addEventListener("click", () => abrir({exportar: true}));
    async function acompanhar() {
      if (!alvo.isConnected || !alvo.contains(saida)) return;
      try {
        const atual = await consultarProcessamento(nome, exigirOk(await api(endpoint(nome))));
        if (saida.isConnected) {
          dados = atual;
          renderProgresso(saida, atual);
          botao.textContent = atual.recibo ? "Revisar publicação no YouTube" : "Publicar no YouTube";
        }
      } catch { /* A tentativa e seu progresso permanecem no servidor. */ }
      setTimeout(acompanhar, dados.progresso?.ativo ? 1000 : 4000);
    }
    setTimeout(acompanhar, 1500);
  }

  async function video(d, alvo = document.querySelector("#os-publicacao-slot")) {
    if (!alvo || !d.publicacao?.titulo || !d.arquivos?.video) return;
    const qs = new URLSearchParams({episodio: d.nome});
    const revisoes = exigirOk(await api("studio/revisoes?" + qs)).items || [];
    if (!alvo.isConnected) return;
    const acoes = [["edicao", "edição"], ["thumb", "thumbnail"], ["publicacao", "pacote"]].map(([etapa, nome]) => {
      const ok = revisoes.some((r) => r.etapa === etapa && r.status === "aprovado");
      return '<button class="os-button" type="button" data-revisar="' + etapa + '" ' + (ok ? "disabled" : "")
        + ">" + (ok ? "Aprovado: " + nome : "Aprovar " + nome) + "</button>";
    }).join("");
    alvo.innerHTML = bloco("Revisão e publicação", '<div class="barra-acoes">'
      + [["roteiros", "Roteiro"], ["narracoes", "Narração"], ["midia", "Mídia"], ["thumbnails", "Thumbnail Studio"]]
        .map(([rota, nome]) => '<a class="os-button" href="#/' + rota + "/" + encodeURIComponent(d.nome) + '">' + nome + "</a>").join("")
      + (d.arquivos.timeline ? '<a href="' + html(d.arquivos.timeline) + '" class="os-button" download>Baixar timeline</a>' : "")
      + '</div><div class="barra-acoes">' + acoes + '</div><div data-montar-publicacao></div>');
    for (const botao of alvo.querySelectorAll("[data-revisar]")) {
      botao.onclick = async () => {
        botao.disabled = true;
        try {
          exigirOk(await api("studio/revisoes", {episodio: d.nome, etapa: botao.dataset.revisar, acao: "aprovar"}));
          await video(d, alvo);
        } catch (err) { botao.disabled = false; toast(err.message, true); }
      };
    }
    await montarPublicacao(alvo.querySelector("[data-montar-publicacao]"), d, {entregue: ["pronto", "entregue"].includes(d.status)});
  }

  window.StudioExtras = {config, video};
  window.StudioPublicar = {abrir: abrirPublicacao, montar: montarPublicacao, consultarProcessamento, textoProgresso, validarRevisao};
})();
