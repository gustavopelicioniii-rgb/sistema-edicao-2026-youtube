(function studioHome() {
  const cols = [
    ["ideias","Ideias","bulb","yellow","Adicionar ideia"],
    ["roteiros","Roteiros","file","blue","Novo roteiro"],
    ["narracao","Narração","mic","purple","Adicionar narração"],
    ["midia","Imagens/Vídeos","image","gold","Gerar imagens"],
    ["edicao","Edição","scissors","red","Iniciar edição"],
    ["publicacao","Publicação","upload","green","Agendar publicação"],
  ];
  const icons = {
    play:'<path d="m9 6 9 6-9 6z" fill="currentColor" stroke="none"/>',
    home:'<path d="m3 10 9-7 9 7v10h-7v-6h-4v6H3z"/>',
    video:'<rect x="3" y="5" width="18" height="14" rx="3"/><path d="m10 9 5 3-5 3z"/>',
    calendar:'<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v4m10-4v4M3 10h18m-13 5h2m4 0h2"/>',
    trend:'<path d="m3 17 6-6 4 4 8-9m-5 0h5v5"/>',
    compass:'<circle cx="12" cy="12" r="9"/><path d="m15 9-2 4-4 2 2-4z"/>',
    layers:'<path d="m3 8 9-5 9 5-9 5zm0 5 9 5 9-5M3 18l9 5 9-5"/>',
    file:'<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9zm0 0v6h6M8 13h8m-8 4h8"/>',
    mic:'<rect x="9" y="2" width="6" height="13" rx="3"/><path d="M5 10v2a7 7 0 0 0 14 0v-2m-7 9v3m-3 0h6"/>',
    image:'<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8" cy="8" r="1.5"/><path d="m3 17 6-5 4 4 3-3 5 4"/>',
    chart:'<path d="M3 21h18M6 17V9m4 8V4m4 13v-6m4 6V7"/>',
    database:'<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 4 16 4 16 0V5M4 12c0 4 16 4 16 0"/>',
    bolt:'<path d="M13 2 4 14h7l-1 8 10-12h-7z"/>',
    cog:'<circle cx="12" cy="12" r="4"/><path d="m10 2 4 0 1 3 3 1 3-1 2 4-2 2v2l2 2-2 4-3-1-3 1-1 3h-4l-1-3-3-1-3 1-2-4 2-2v-2L1 9l2-4 3 1 3-1z"/>',
    spark:'<path d="m12 2 3 7 7 3-7 3-3 7-3-7-7-3 7-3zM20 2v4m-2-2h4"/>',
    film:'<rect x="3" y="8" width="18" height="13" rx="2"/><path d="m4 8-1-3 17-3 1 3-17 3zm5-4 2 3m4-4 2 3M3 12h18"/>',
    search:'<circle cx="10" cy="10" r="6"/><path d="m15 15 5 5"/>',
    bell:'<path d="M5 17h14l-2-3V9A5 5 0 0 0 7 9v5zm5 3a2 2 0 0 0 4 0"/>',
    chevron:'<path d="m6 9 6 6 6-6"/>',
    arrow:'<path d="M3 12h18m-6-6 6 6-6 6"/>',
    more:'<circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/>',
    bulb:'<path d="M9 18h6m-6 3h6m1-6a6 6 0 1 0-8 0l1 3h6z"/>',
    scissors:'<circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="m8 8 13 13M8 16l5-5 8-8"/>',
    upload:'<path d="M7 18H6a4 4 0 1 1 1-8 6 6 0 0 1 11 1 3.5 3.5 0 0 1 0 7h-1m-5 3v-9m-4 4 4-4 4 4"/>',
    grid:'<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16m6-16v16"/>',
    list:'<path d="M8 5h13M8 12h13M8 19h13M3 5h1m-1 7h1m-1 7h1"/>',
    clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    filter:'<path d="M3 5h18l-7 8v6l-4 2v-8z"/>',
    menu:'<path d="M3 6h18M3 12h18M3 18h18"/>',
    plus:'<path d="M12 5v14M5 12h14"/>',
  };
  const icon = (n, cls = "") => `<svg class="os-icon ${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icons[n] || icons.file}</svg>`;
  const menu = [
    ["","visao","Visão geral","home"],["","canais","Meus canais","video"],
    ["Produção","novo","Nova produção","plus"],["","videos","Central de produção","layers"],["","bibliotecas","Bibliotecas","image"],
    ["Resultados","analytics","Analytics","chart"],["","custos","Cotas e créditos","database"],["Automação","automacoes","Automações","bolt"],["Sistema","config","Configurações","cog"],
  ];
  const stageOf = (e) => ({roteiro:"roteiros",narracao:"narracao",midia:"midia",analisar:"edicao",timeline:"edicao",render:"edicao",thumbnail:"edicao",verificar:"edicao",publicacao:"publicacao",shorts:"publicacao"}[e.etapa] || (e.status === "vazio" ? "ideias" : ["pronto","editado"].includes(e.status) ? "publicacao" : "edicao"));
  const channelName = (name) => name ? name.replace(/[-_]/g," ").replace(/(^|\s)\S/g,(x)=>x.toUpperCase()) : "Sem canal";
  const fmt = new Intl.NumberFormat("pt-BR");
  const money = (n) => n == null ? "Sem dados" : Number(n).toLocaleString("pt-BR",{style:"currency",currency:"BRL"});
  const safeImage = (value) => {
    if (typeof value !== "string" || !value) return "";
    if (/^\/(arquivo|estatico)\//.test(value)) return encodeURI(value);
    try { return new URL(value).protocol === "https:" ? value : ""; } catch { return ""; }
  };
  const img = (value, cls) => {
    const src = safeImage(value);
    return src ? `<img class="${cls}" src="${esc(src)}" alt="" loading="lazy">` : "";
  };
  const demos = {
    canais:[
      {nome:"codigo-eterno",titulo:"Código Eterno",inscritos:"1,24 mi inscritos",quantidade:6,proximo:"Amanhã, 18:00",capa:"/estatico/demo-canal-0.jpg",avatar:"/estatico/demo-avatar-0.jpg"},
      {nome:"history-channel",titulo:"History Channel",inscritos:"2,87 mi inscritos",quantidade:8,proximo:"27 jan, 19:00",capa:"/estatico/demo-canal-1.jpg",avatar:"/estatico/demo-avatar-1.jpg"},
      {nome:"automotive-channel",titulo:"Automotive Channel",inscritos:"721 mil inscritos",quantidade:4,proximo:"Hoje, 20:00",capa:"/estatico/demo-canal-2.jpg",avatar:"/estatico/demo-avatar-2.jpg"}
    ],
    titulos:[
      ["A Arca de Noé: mito ou realidade?","O verdadeiro Império Romano","5 carros clássicos que ainda valem a pena"],
      ["Quem foi Moisés de verdade?","Os mistérios do Egito Antigo","A restauração mais difícil que já fizemos"],
      ["A volta de Jesus: o que a Bíblia diz?","Como o Império Romano caiu?","O motor V8 mais lendário"],
      ["O Dilúvio: o que os achados revelam?","Gladiadores: a verdade por trás das arenas","Restauração Mustang 1967"],
      ["O sacrifício de Jesus","Júlio César: gênio ou tirano?","Do ferro-velho ao luxo"],
      ["A Nova Jerusalém: como será?","10 invenções que mudaram o mundo","Restauração completa — Opala 78"]
    ], counts:[12,8,6,5,4,3],
    progress:[[null,null,null],[75,60,80],[40,70,30],[65,90,50],[80,60,45],[null,null,null]],
    jobs:[["Gerando roteiro","A verdadeira história de Davi e Golias",78,"≈ 1 min","blue","file"],["Gerando imagens (24/36)","Império Romano: ascensão e queda",67,"≈ 3 min","gold","image"],["Sintetizando narração","O propósito do sofrimento",92,"≈ 30 s","green","mic"],["Renderizando vídeo (1080p)","Restauração do Mustang 1967",41,"≈ 6 min","red","scissors"]],
    logs:[["14:27","Agente de imagens concluído (36/36)"],["14:26","Narração gerada com sucesso (PT-BR)"],["14:24","Roteiro aprovado e enviado para narração"],["14:23","Tendências atualizadas (21 novas ideias)"]],
    costs:[["Geração de imagens",42,35.40,"#f63b42"],["Narração (TTS)",24,20.35,"#f6bb3d"],["Edição / Render",18,15.17,"#3b82f6"],["Outros (API, storage)",16,13.35,"#36bf69"]]
  };
  let model = {demo:false, view:"kanban", filter:"", tasks:"agentes", data:null};
  const rel = (rota) => `#/${rota}`;
  const heading = (name, symbol, extra = "", sub = "") => `<div class="os-panel-title"><div class="os-panel-title-inner">${icon(symbol)}<div><h2>${name}</h2>${sub ? `<p>${sub}</p>` : ""}</div></div>${extra}</div>`;
  const flags = new Set(["produzindo","incompleto","na_fila"]);
  // Roteiros, Narrações, Imagens e vídeos e Thumbnail viraram abas do episódio; o Acompanhamento é a visão "Ao vivo" da Central
  const navRoute = (route, param) => ({video:"videos",edicao:"videos",producao:"videos",roteiros:"videos",narracoes:"videos",midia:"videos",thumbnails:"videos"}[route] || route);
  function mount() {
    const nav = document.querySelector("#os-nav");
    document.querySelector(".os-skip").addEventListener("click",(event)=>{event.preventDefault();document.querySelector("#conteudo").focus();});
    nav.innerHTML = menu.map(([group,id,label,symbol]) => `${group ? `<div class="os-nav-group">${group}</div>` : ""}<a href="${rel(id)}" data-rota="${id}">${icon(symbol)}<span>${label}</span></a>`).join("");
    document.querySelector("[data-brand]").innerHTML = icon("play");
    document.querySelector("[data-search-icon]").innerHTML = icon("search");
    document.querySelector("#os-notice").innerHTML = icon("bell");
    document.querySelector("#os-menubtn").innerHTML = icon("menu");
    document.querySelector("#os-menubtn").addEventListener("click", () => {
      const open = document.body.classList.toggle("os-menu-open");
      document.querySelector("#os-menubtn").setAttribute("aria-expanded", String(open));
    });
    nav.addEventListener("click", () => {
      document.body.classList.remove("os-menu-open");
      document.querySelector("#os-menubtn").setAttribute("aria-expanded", "false");
    });
    const search = document.querySelector("#os-search");
    let sequence = 0;
    search.addEventListener("input", async () => {
      const request = ++sequence;
      const q = search.value.trim().toLocaleLowerCase("pt-BR");
      const results = document.querySelector("#os-search-results");
      if (!q) { results.hidden = true; return; }
      try {
        const [channels, episodes, ideas] = await Promise.all([carregarCanais(),api("episodios"),api("studio/ideias").catch(()=>({items:[]}))]);
        if (request !== sequence) return;
        const records = [
          ...channels.map(c=>[channelName(c.nome),"Canal",rel("canais")]),
          ...episodes.map(e=>[e.titulo,"Vídeo",rel(`video/${encodeURIComponent(e.nome)}`)]),
          ...(ideas.items||[]).map(e=>[e.titulo,"Ideia",rel("videos")]),
          ...estado.trabalhos.map(t=>[t.titulo,"Tarefa",t.episodio ? rel(`video/${encodeURIComponent(t.episodio)}`) : rel("fila")])
        ].filter(([title])=>String(title).toLocaleLowerCase("pt-BR").includes(q)).slice(0,10);
        results.innerHTML = records.map(([title,kind,href])=>`<a href="${href}"><b>${esc(title)}</b><small>${kind}</small></a>`).join("") || "<p>Nenhum resultado</p>";
        results.hidden = false;
      } catch { results.textContent = "Busca indisponível"; results.hidden = false; }
    });
    document.querySelector("#os-search-results").addEventListener("click",()=>{document.querySelector("#os-search-results").hidden=true;search.value="";});
    document.addEventListener("click",(e)=>{if(!e.target.closest(".os-search-wrap"))document.querySelector("#os-search-results").hidden=true;});
    document.addEventListener("keydown",(e)=>{
      if((e.metaKey||e.ctrlKey) && e.key.toLowerCase()==="k"){e.preventDefault();search.focus();}
      if(e.key==="Escape") document.querySelector("#os-search-results").hidden=true;
    });
  }
  function channelCards(cards,demo) {
    const anchor = (c) => demo ? "#/visao/demo" : `#/canais/${encodeURIComponent(c.nome)}`;
    return `<div class="os-section-heading"><h2>${icon("play")} Meus canais</h2><a href="#/canais">Ver todos os canais ${icon("arrow")}</a></div>
      <div class="os-channels">${cards.map((c,i)=> `<article class="os-channel hue-${i%3}">
        ${img(c.capa,"os-channel-art")}<span class="os-channel-shade"></span>
        <a href="${anchor(c)}" class="os-card-more" aria-label="Abrir ${esc(c.titulo)}">${icon("more")}</a>
        <div class="os-channel-main"><div class="os-avatar">${img(c.avatar,"") || esc(c.titulo.slice(0,1))}</div><div><a class="os-channel-name" href="${anchor(c)}">${esc(c.titulo)}</a><p>${esc(c.inscritos || "Perfil local")}</p></div>
          <span class="os-chip ${c.ativo===false ? "" : "green"}"><i></i>${c.ativo===false ? "Pausado" : demo ? "Online" : "Ativo"}</span></div>
        <footer><a href="${demo ? "#/visao/demo" : `#/videos/${encodeURIComponent(c.nome)}`}">${icon("play")} ${c.quantidade} ${c.quantidade===1 ? "vídeo" : "vídeos"} em produção</a><span>${icon("calendar")} Próximo: ${esc(c.proximo || "Sem agendamento")}</span></footer>
      </article>`).join("") || '<p class="os-empty">Crie um perfil em Meus canais.</p>'}</div>`;
  }
  // Visão geral começa pelo que precisa de você: cenas para revisar, erros, vídeos prontos e o que está rodando
  function atencao(d) {
    if (d.demo) return "";
    const eps = d.entries.filter(e => !e.ideia);
    const recente = (e) => !e.atualizado || Date.now() - Date.parse(String(e.atualizado).replace(" ", "T")) < 7 * 864e5;
    const itens = [];
    for (const e of eps.filter(e => e.status === "revisar"))
      itens.push(["ambar", "Revisar cenas", e, "A montagem está pronta. Confira as cenas e aprove para exportar.", "Revisar"]);
    for (const e of eps.filter(e => e.status === "erro" && recente(e)))
      itens.push(["vermelho", "Parou com erro", e, `Etapa: ${e.etapa || "desconhecida"}. Veja o log e retome.`, "Abrir"]);
    for (const e of eps.filter(e => ["produzindo", "na_fila"].includes(e.status)))
      itens.push(["azul", e.status === "produzindo" ? "Produzindo agora" : "Na fila", e, e.etapa ? `Etapa: ${e.etapa}` : "Aguardando a vez na fila.", "Acompanhar"]);
    for (const e of eps.filter(e => e.status === "pronto" && recente(e)).slice(0, 4))
      itens.push(["verde", "Pronto para publicar", e, "Escolha o título e a thumbnail e publique.", "Publicar"]);
    const link = (e) => rel(`video/${encodeURIComponent(e.nome)}`);
    return `<section class="os-panel os-atencao" aria-labelledby="os-atencao-titulo">
      <div class="os-atencao-topo"><h2 id="os-atencao-titulo">Precisa de você</h2>
        <a class="os-button primary" href="#/novo">${icon("plus")} Novo vídeo</a></div>
      ${itens.length ? `<ul class="os-atencao-lista">${itens.slice(0, 8).map(([tom, tipo, e, texto, acao]) => `<li data-tom="${tom}">
          <div class="os-atencao-art">${img(e.capa, "") || icon("film")}</div>
          <div class="os-atencao-txt"><small>${esc(tipo)}</small><b>${esc(e.titulo || e.nome)}</b><span>${esc(texto)}</span></div>
          <a class="os-button" href="${link(e)}">${esc(acao)}</a></li>`).join("")}</ul>${itens.length > 8 ? `<p class="os-atencao-mais"><a href="#/videos">Mais ${itens.length - 8} na Central de produção</a></p>` : ""}`
        : '<p class="os-atencao-vazio">Nada pendente. Que tal começar um vídeo novo ou uma produção em lote?</p>'}
    </section>`;
  }
  function indicators(d) {
    const cards = [
      ["Canais ativos",d.active,"play","red",d.demo?"▲ +0":""],
      ["Vídeos em produção",d.inFlight,"film","purple",d.demo?"▲ +12%":""],
      ["Agentes rodando",d.agents,"spark","gold",d.demo?"● Online":d.agents ? "● Em execução" : "Em espera"],
      ["Custo hoje",money(d.total),"database","gold",d.demo?"▼ -18% vs. ontem":""],
    ];
    const links = ["canais","videos","fila","custos"];
    return `<section class="os-kpis" aria-label="Indicadores">${cards.map(([label,value,symbol,color,badge],i)=>`<a class="os-kpi" href="${rel(links[i])}"><div class="os-kpi-icon ${color}">${icon(symbol)}</div><div><span>${label}</span><strong>${esc(value)}</strong></div>${badge?`<span class="os-kpi-delta">${esc(badge)}</span>`:""}</a>`).join("")}</section>`;
  }
  function itemsFor(d) {
    return d.entries.filter(e=>!model.filter || e.perfil === model.filter);
  }
  function pipeline(d, full = false) {
    const actions = `<div class="os-tools"><div class="os-switch" aria-label="Visualização">
      ${[["kanban","Kanban","grid"],["lista","Lista","list"],["timeline","Timeline","clock"]].map(([id,label,symbol])=>`<button class="${model.view===id?"selected":""}" data-os-view="${id}" type="button" aria-pressed="${model.view===id}">${icon(symbol)}${label}</button>`).join("")}<a class="os-button" href="#/producao">${icon("bolt")}Ao vivo</a><a class="os-button" href="#/lote-producao">${icon("plus")}Produção em lote</a></div>
      <label class="os-filter">${icon("filter")}<select aria-label="Filtrar por canal" data-os-filter><option value="">Todos os canais</option>${d.canais.map(c=>`<option value="${esc(c.nome)}" ${model.filter===c.nome?"selected":""}>${esc(c.titulo)}</option>`).join("")}</select></label></div>`;
    const entries=itemsFor(d);
    const card = (e, c) => {
      const name = e.nome || e.id;
      const abre = `<a class="os-task" href="${e.demo ? "#/visao/demo" : e.ideia ? rel(`novo/${encodeURIComponent(e.id)}`) : rel(`video/${encodeURIComponent(name)}`)}" ${!e.demo && !e.ideia ? `draggable="true" data-episode="${esc(name)}" data-stage="${esc(e.col)}"` : ""}>
        <div class="os-task-art">${img(e.capa,"")||icon(c[2])}</div>
        <div class="os-task-info"><b>${esc(e.titulo)}</b><small class="${c[3]}">${esc(e.label || (e.ideia?"Ideia":ROTULO_STATUS[e.status] || c[1]))}</small></div>
        ${icon("more","os-task-more")}</a>`;
      const excluir = full && !e.demo && !e.ideia && !["produzindo","na_fila"].includes(e.status);
      return excluir ? `<div class="os-task-with-actions">${abre}
        <details class="os-mais os-mais-card"><summary class="botao pequeno" aria-label="Mais ações: ${esc(e.titulo)}">⋯</summary>
          <div class="os-mais-menu"><button class="botao perigo pequeno" type="button" data-excluir-episodio="${esc(name)}"
            aria-label="Excluir vídeo: ${esc(e.titulo)}">Excluir vídeo</button></div></details></div>` : abre;
    };
    const grouped=cols.map((c,i)=>{
      const filtered=entries.filter(e=>e.col===c[0]);const count=d.demo&&!model.filter?demos.counts[i]:filtered.length;
      const href=["#/novo?ideia","#/novo","#/narracoes","#/midia","#/videos","#/videos"][i];
      return `<div class="os-lane ${c[3]}" data-drop="${c[0]}">
        <div class="os-lane-title">${icon(c[2])}<b>${c[1]}</b><span>${count}</span></div>
        <div class="os-lane-items">${(full?filtered:filtered.slice(0,3)).map(e=>card(e,c)).join("")||'<div class="os-lane-empty">Nenhum item</div>'}</div>
        <a class="os-lane-action" href="${href}" ${i===0?"data-add-idea":""}>${icon("plus")} ${c[4]}</a>
      </div>`;
    }).join("");
    const sorted=[...entries].sort((a,b)=>String(b.atualizado||"").localeCompare(String(a.atualizado||"")));
    return `<section class="os-panel os-pipeline">${heading("Pipeline de Produção","layers",actions,"Fluxo completo dos vídeos, da ideia à publicação.")}
      ${model.view==="kanban" ? `<div class="os-board">${grouped}</div>` : `<div class="os-project-list ${model.view}">${sorted.map(e=>{
        const c=cols.find(x=>x[0]===e.col)||cols[0];
        return `<div>${card(e,c)}<span>${esc(c[1])}</span><span>${esc(channelName(e.perfil))}</span>${model.view==="timeline"?`<time>${esc(e.atualizado||"Sem data")}</time>`:""}</div>`;
      }).join("")||'<p class="os-empty">Nenhum projeto neste filtro.</p>'}</div>`}</section>`;
  }
  function jobs(d,full=false) {
    const running = estado.trabalhos.filter(t=>t.status==="rodando");
    const data=d.demo?demos.jobs:(model.tasks==="agentes"?running:[...estado.trabalhos].reverse()).map(t=>[
      t.etapa ? (ETAPAS.find(e=>e[0]===t.etapa)?.[1] || t.etapa) : (t.status==="na_fila" ? "Na fila" : t.tipo),
      t.titulo,null,t.status==="ok"?"Concluído":t.status==="erro"?"Erro":t.status==="interrompido"?"Interrompido":t.status==="cancelado"?"Cancelado":t.status==="rodando"?"Em andamento":"Na fila",
      t.status==="erro"?"red":"blue","file",t.episodio,t.id,t.status
    ]);
    return `<section class="os-panel os-activity"><div class="os-activity-tabs" aria-label="Atividade">
      <button data-os-tasks="agentes" class="${model.tasks==="agentes"?"selected":""}" type="button">${icon("spark")} Agentes de IA</button>
      <button data-os-tasks="fila" class="${model.tasks==="fila"?"selected":""}" type="button">${icon("list")} Fila de processamento</button>
      </div><div class="os-panel-title os-small-heading"><b>${model.tasks==="agentes"?"Tarefas em andamento":"Trabalhos da fila"} (${d.demo?6:data.length})</b>${!full?`<a href="#/fila">Ver tudo ${icon("arrow")}</a>`:""}</div>
      <div class="os-jobs">${data.slice(0,full?30:4).map(([label,title,pct,eta,color,symbol,ep,id,status])=>`<div class="os-job"><div class="os-job-icon ${color}">${icon(symbol)}</div><div class="os-job-body"><b>${esc(label)}</b><a href="${ep?rel(`video/${encodeURIComponent(ep)}`):"#/fila"}">${esc(title)}</a><div class="os-progress" aria-label="${pct==null?"Estado da tarefa":`${pct}%`}"><span class="${color} ${status==="rodando"?"indeterminate":""}" style="width:${pct??(status==="ok"?100:0)}%"></span></div></div><small>${pct==null?"":pct+"%"}<span>${esc(eta)}</span></small>${full&&id?`<button class="os-button" data-job-log="${esc(id)}">Logs</button>${["rodando","na_fila"].includes(status)?`<button class="os-button" data-job-stop="${esc(id)}">Cancelar</button>`:""}`:""}</div>`).join("") || '<p class="os-empty">Nenhuma tarefa em andamento.</p>'}</div>
      <div class="os-logbox"><div class="os-panel-title os-small-heading"><b>Logs do sistema <span>(tempo real)</span></b>${!full?'<a href="#/fila">Ver logs →</a>':""}</div>
      ${(d.demo?demos.logs:d.logs).slice(0,full?12:4).map(([time,line])=>`<div><i></i><time>${esc(time)}</time><span>${esc(line)}</span></div>`).join("") || '<p class="os-empty">Os eventos aparecem aqui durante a produção.</p>'}</div></section>`;
  }
  const demoChart='<svg viewBox="0 0 360 90" preserveAspectRatio="none" role="img" aria-label="Exemplo de visualizações em 28 dias"><defs><linearGradient id="os-perf" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#ff4138" stop-opacity=".48"/><stop offset="1" stop-color="#ff4138" stop-opacity=".02"/></linearGradient></defs><path d="M1 84H359M1 57H359M1 29H359M1 2H359" stroke="#ffffff1b"/><path d="M1 71 19 74 38 70 52 52 66 49 86 51 108 37 129 34 148 41 164 33 182 38 201 42 219 39 237 27 258 30 275 32 293 23 309 18 326 20 344 13 359 8V84H1Z" fill="url(#os-perf)"/><path d="M1 71 19 74 38 70 52 52 66 49 86 51 108 37 129 34 148 41 164 33 182 38 201 42 219 39 237 27 258 30 275 32 293 23 309 18 326 20 344 13 359 8" stroke="#fc433a" stroke-width="2" fill="none"/></svg>';
  function temAnalytics(d) {
    if (d.demo) return true;
    const a = d.analytics || {};
    const m = a.atual?.metricas || a.metricas || a.metrics || {};
    return Object.values(m).some(x => x != null);
  }
  function performance(d) {
    const a=d.analytics||{};const metrics=a.atual?.metricas||a.metricas||a.metrics||{};
    const arr=d.demo?[["CTR","6,8%","▲ +1,9 p.p."],["Retenção","46,2%","▲ +5,4 p.p."],["RPM","R$ 12,46","▲ +8,1%"],["Receita estimada","R$ 18.742","▲ +12,9%"]]:
      [["CTR",(metrics.ctr??metrics.ctr_pct)==null?"—":`${num(metrics.ctr??metrics.ctr_pct)}%`],["Retenção",(metrics.retencao??metrics.retencao_pct??metrics.averageViewPercentage)==null?"—":`${num(metrics.retencao??metrics.retencao_pct??metrics.averageViewPercentage)}%`],["RPM",metrics.rpm==null?"—":money(metrics.rpm)],["Receita estimada",(metrics.receita??metrics.estimatedRevenue)==null?"—":money(metrics.receita??metrics.estimatedRevenue)]];
    return `<section class="os-panel os-performance">${heading('Performance dos canais <small>(últimos 28 dias)</small>',"chart")}
      <div class="os-metrics">${arr.map(([label,value,delta])=>`<a href="#/analytics"><span>${label}</span><b>${esc(value)}</b>${delta?`<small>${esc(delta)}</small>`:""}</a>`).join("")}</div>
      ${d.demo?`<div class="os-chart"><div class="os-chart-axis"><span>30 mil</span><span>20 mil</span><span>10 mil</span><span>0</span></div><div>${demoChart}<div class="os-chart-dates"><span>29 dez</span><span>5 jan</span><span>12 jan</span><span>19 jan</span><span>26 jan</span></div></div></div>`:`<a class="os-empty os-inline" href="#/analytics">${Object.values(metrics).some(x=>x!=null)?"Abrir dados de performance":"Abrir Analytics para conectar ou sincronizar um canal"}</a>`}</section>`;
  }
  function costs(d) {
    const palette=["#f63b42","#f6bb3d","#3b82f6","#36bf69"];
    const cats=d.demo?demos.costs:(d.costs.categorias||[]).map((x,i)=>{
      const value=Number(x.total??x.valor)||0;
      return [x.nome??x.categoria??"Outros",d.total?value/d.total*100:0,value,palette[i%palette.length]];
    });
    let pos=0;
    const arc=cats.map((c)=>{const end=Math.min(100,pos+c[1]);const arc=`${c[3]} ${pos}% ${end}%`;pos=end;return arc;}).join(",");
    return `<section class="os-panel os-costs">${heading('Distribuição de custos <small>(hoje)</small>',"database")}
      <a class="os-donut-row" href="#/custos"><div class="os-donut" style="--arc:${arc?`conic-gradient(${arc})`:"conic-gradient(#292c32 0% 100%)"}"><div><b>${money(d.total)}</b><small>Total</small></div></div>
      <div class="os-cost-legend">${cats.map(([label,pct,value,color])=>`<div><i style="background:${color}"></i><span>${esc(label)}</span><small>${Math.round(pct)}%</small><b>${money(value)}</b></div>`).join("")||'<span class="os-muted">Nenhum custo registrado hoje.</span>'}</div></a></section>`;
  }
  function workflows(d) {
    const defaults=[["Agente de roteiro","file","purple"],["Geração de imagens","image","gold"],["Narração IA","mic","purple"],["Renderização","scissors","red"],["Publicação YouTube","play","red"]];
    const nodes=d.flow?.etapas?.length?d.flow.etapas.map((s,i)=>[typeof s==="string"?s:s.titulo||s.nome||s.id,defaults[i%defaults.length][1],defaults[i%defaults.length][2]]):defaults;
    return `<section class="os-panel os-procedures">${heading("Automações","bolt",'<a class="os-button" href="#/automacoes">Editar fluxo</a>',"Workflow de produção em escala")}
      <div class="os-flow">${nodes.map(([label,symbol,color],i)=>`<a class="os-flow-node ${color}" href="#/automacoes">${icon(symbol)}<span>${esc(label)}</span>${d.demo?'<small aria-label="Concluído">✓</small>':""}</a>${i+1<nodes.length?icon("arrow","os-flow-arrow"):""}`).join("")}</div></section>`;
  }
  function demoData() {
    const entries=demos.titulos.flatMap((group,i)=>group.map((titulo,j)=>({
      demo:true,titulo,perfil:demos.canais[j].nome,col:cols[i][0],capa:`/estatico/demo-take-${i}-${j}.jpg`,
      label:i===0?"Ideia":i===5?"Agendado":`${["","Roteiro","Narração","Imagens","Edição"][i]} ${demos.progress[i][j]}%`
    })));
    return {demo:true,canais:demos.canais,entries,active:3,inFlight:18,agents:6,total:84.27,costs:{},logs:[]};
  }
  function dateLabel(date) {
    if (!date) return null;
    const parsed = new Date(date);
    return Number.isNaN(parsed.getTime()) ? date : parsed.toLocaleString("pt-BR",{day:"2-digit",month:"short",hour:"2-digit",minute:"2-digit"});
  }
  const exemplosEstilo = {
    "documentario-vox": "Colagem editorial, datas e comparações em tela.",
    "documentario-arquivo": "Acervo, legendas de identificação e linhas do tempo.",
    "explicador-visual": "Diagramas e gráficos para explicar um conceito.",
    "montagem-propria": "Edição a partir dos seus próprios arquivos."
  };

  function estilosHome(estilos) {
    if (!estilos?.length) return "";
    return `<section class="os-style-library" aria-labelledby="os-style-title">
      <h2 id="os-style-title">Estilos de edição</h2>
      <div class="os-style-grid">${estilos.map(([id, nome]) => `
        <a class="os-style-card" href="#/novo/estilo/${encodeURIComponent(id)}">
          <div class="os-style-art">${exemplosEstilo[id] ? img(`/estatico/estilo-${id}.jpg`, "") : icon("play")}</div>
          <div class="os-style-info"><h3>${esc(nome)}</h3>
            ${exemplosEstilo[id] ? `<p>${esc(exemplosEstilo[id])}</p>` : ""}
            <span>Usar estilo ${icon("arrow")}</span>
          </div>
        </a>`).join("")}</div>
    </section>`;
  }

  async function liveData() {
    const get=(id)=>api(`studio/${id}`).catch(()=>({}));
    const [canais,eps,ideas,events,costs,analytics,flows,meta,agenda,estilos] = await Promise.all([
      carregarCanais(),api("episodios"),get("ideias"),get("eventos"),get("custos"),get("analytics"),get("automacoes"),get("canais"),get("agenda"),StudioUI.estilos().then(itens => itens.filter(([id]) => id !== "canal")).catch(() => [])
    ]);
    const overlay = Object.fromEntries((meta.items||[]).map(c=>[c.perfil||c.id||c.nome,c]));
    const ag = agenda.items||[];
    const active=canais.filter(c=> overlay[c.nome]?.ativo!==false);
    const profiles=canais.map(c=>{
      const over=overlay[c.nome]||{};
      const own=eps.filter(e=>e.perfil===c.nome);
      const date=ag.filter(x=>x.perfil===c.nome && (x.data||x.quando) && Date.parse(x.data||x.quando)>Date.now())
        .map(x=>x.data||x.quando).sort()[0];
      return {nome:c.nome,titulo:over.nome&&over.nome!==c.nome?over.nome:channelName(c.nome),
        capa:over.capa_url||own.find(e=>e.capa)?.capa,avatar:over.avatar_url,ativo:over.ativo,inscritos:over.inscritos,
        quantidade:own.filter(e=>flags.has(e.status)).length,proximo:dateLabel(date)};
    });
    const entries=[...(ideas.items||[]).filter(e=>!e.episodio&&!['convertida','arquivada'].includes(e.status)).map(e=>({...e,ideia:true,col:"ideias"})),
      ...eps.map(e=>({...e,col:stageOf(e)}))];
    return {demo:false,canais:profiles,entries,estilos,active:active.length,inFlight:eps.filter(e=>flags.has(e.status)).length,
      agents:estado.trabalhos.filter(t=>t.status==="rodando").length,total:costs.total_hoje??costs.total??null,
      logs:(events.items||[]).slice(0,12).map(e=>[String(e.criado||e.data||e.quando||"").slice(11,16),e.mensagem||e.titulo||e.tipo]),
      costs,analytics,flow:flows.items?.find(x=>x.ativo)||flows.items?.[0]};
  }
  const ideaDialog = () => {
    const dialog=document.querySelector("#os-dialog");
    const channels=(model.data?.canais||[]).map(c=>`<option value="${esc(c.nome)}">${esc(c.titulo)}</option>`).join("");
    dialog.innerHTML=`<form class="os-dialog-form"><h2>Adicionar ideia</h2><label>Título<input name="titulo" required maxlength="200"></label><label>Canal<select name="perfil" required>${channels}</select></label><label>Referência opcional<input name="referencia" type="url"></label><div><button type="button" data-close>Voltar</button><button class="os-button primary">Salvar ideia</button></div></form>`;
    dialog.querySelector("[data-close]").onclick=()=>dialog.close();
    dialog.querySelector("form").onsubmit=async (ev)=>{
      ev.preventDefault();
      try { await api("studio/ideias",{acao:"criar",titulo:ev.target.elements.titulo.value,perfil:ev.target.elements.perfil.value,referencias:ev.target.elements.referencia.value?[ev.target.elements.referencia.value]:[]});dialog.close();toast("Ideia salva");await render("#conteudo",estado.rota,estado.param); }
      catch(e) { toast(e.message,true); }
    };
    dialog.showModal();
  };
  function bind(target,route,param) {
    target.querySelectorAll("[data-os-view]").forEach(b=>b.onclick=()=>{model.view=b.dataset.osView; paint(target,route,param);});
    target.querySelector("[data-os-filter]")?.addEventListener("change",(ev)=>{model.filter=ev.target.value;paint(target,route,param);});
    target.querySelectorAll("[data-os-tasks]").forEach(b=>b.onclick=()=>{model.tasks=b.dataset.osTasks;paint(target,route,param);});
    target.querySelectorAll("[data-excluir-episodio]").forEach(b => b.addEventListener("click", () => {
      const nome = b.dataset.excluirEpisodio;
      const episodio = model.data.entries.find(e => e.nome === nome);
      StudioUI.excluirVideo(b, nome, episodio?.titulo, () => render(target, route, param));
    }));
    target.querySelectorAll("[data-add-idea]").forEach(b=>b.onclick=(e)=>{e.preventDefault();if(!model.demo)ideaDialog();});
    target.querySelectorAll("[data-job-log]").forEach(b=>b.onclick=async ()=>{
      try {const log=await api(`trabalho/${encodeURIComponent(b.dataset.jobLog)}`);document.querySelector("#os-job-log").textContent=log.linhas.join("\n")||"Nenhuma linha registrada.";}catch(e){toast(e.message,true);}
    });
    target.querySelectorAll("[data-job-stop]").forEach(b=>b.onclick=async ()=>{
      try {await api(`trabalho/${encodeURIComponent(b.dataset.jobStop)}/cancelar`,{});toast("Cancelamento solicitado");}catch(e){toast(e.message,true);}
    });
    target.querySelectorAll("[data-episode]").forEach(b=>b.addEventListener("dragstart",(event)=>{
      event.dataTransfer.setData("application/x-studio-episode",JSON.stringify({nome:b.dataset.episode,origem:b.dataset.stage}));
      event.dataTransfer.effectAllowed="move";
    }));
    target.querySelectorAll("[data-drop]").forEach(lane=>{
      lane.addEventListener("dragover",(event)=>{if(event.dataTransfer.types.includes("application/x-studio-episode"))event.preventDefault();});
      lane.addEventListener("drop",async (event)=>{
        event.preventDefault();
        try {
          const data=JSON.parse(event.dataTransfer.getData("application/x-studio-episode"));
          if(data.origem===lane.dataset.drop) return;
          await api("studio/mover",{...data,destino:lane.dataset.drop});
          toast("Etapa solicitada"); await render(target,route,param);
        }catch(e){toast(e.message,true);}
      });
    });
  }
  function paint(target,route,param) {
    const d=model.data;
    if(route==="videos") {
      target.innerHTML=`<div class="os-internal-heading"><div><h1>Central de produção</h1><p>Acompanhe o trabalho da ideia à publicação.</p></div><a href="#/novo" class="os-button primary">${icon("plus")} Novo vídeo</a></div>${pipeline(d,true)}`;
    } else if(route==="fila") {
      target.innerHTML=`<div class="os-internal-heading"><div><h1>Fila de processamento</h1><p>Trabalhos, andamento e logs do estúdio.</p></div><a href="#/videos" class="os-button">Central de produção</a></div>${jobs(d,true)}<pre id="os-job-log" class="os-panel os-job-log" aria-live="polite"></pre>`;
    } else {
      target.innerHTML=`<h1 class="os-sr">Visão geral</h1>${d.demo?'<div class="os-demo-notice">Demonstração visual <a href="#/visao">Voltar aos dados reais</a></div>':""}
        ${atencao(d)}${indicators(d)}
        <div class="os-main-grid">${pipeline(d)}${jobs(d)}</div>
        ${channelCards(d.canais.slice(0,3),d.demo)}
        <div class="os-bottom">${temAnalytics(d) ? performance(d) : ""}${d.demo || Number(d.total) > 0 ? costs(d) : ""}${workflows(d)}</div>`;
    }
    bind(target,route,param);
  }
  async function render(el,route,param="") {
    const target=typeof el==="string"?document.querySelector(el):el;
    model.demo=(route==="visao"&&param==="demo");
    if(route==="fila") model.tasks="fila";
    if(route==="videos" && param) model.filter=param;
    if(model.demo&&model.filter&&!demos.canais.some(c=>c.nome===model.filter))model.filter="";
    const signature=`${route}/${param}`;
    model.route=signature;
    const data=model.demo?demoData():await liveData();
    if(model.route!==signature || (estado.rota!==route)) return;
    model.data=data;
    paint(target,route,param);
  }
  let lastQueue="";
  function online(ok) {
    document.querySelector("#os-system")?.classList.toggle("offline",!ok);
    const label=document.querySelector("#os-system strong");
    if(label)label.textContent=ok?"Sistema online":"Sistema desconectado";
    const count=estado.trabalhos.filter(t=>t.status==="erro"||t.status==="interrompido").length;
    const bell=document.querySelector("#os-notice");
    if(bell) bell.dataset.count=count||"";
    const snapshot=JSON.stringify(estado.trabalhos.map(t=>[t.id,t.status,t.etapa]));
    if(lastQueue!==snapshot && ["visao","videos","fila"].includes(estado.rota) && !model.demo) {
      lastQueue=snapshot;
      render("#conteudo",estado.rota,estado.param).catch(()=>{});
    }
  }
  window.StudioHome={mount,render,navRoute,online,icon};
})();
