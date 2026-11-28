(function studioExtras(){
  const block = (heading,body)=>`<section class="caixa form-linhas os-integration"><h2>${heading}</h2>${body}</section>`;
  const requireOk=(r)=>{
    if(r?.ok===false)throw new Error(r.erro?.mensagem || r.erro || "A operação não foi concluída.");
    return r;
  };
  async function config(alvo) {
    const dados=await api("studio/integracoes");
    if (estado.rota!=="config") return;
    const area=document.createElement("div");
    const yt= dados.youtube || {}, ga=dados.garimpo||{};
    const qr= yt.conectado ? `<p>Canal conectado <b>${esc(yt.canal?.titulo || yt.canal?.id)}</b></p>`:"<p>Conecte seu canal para consultar as métricas e enviar vídeos.</p>";
    area.innerHTML=block("YouTube",`${qr}
      ${!yt.configurado?'<p class="dim">Configure <code>STUDIO_YOUTUBE_CLIENT_ID</code> e <code>STUDIO_YOUTUBE_CLIENT_SECRET</code> no arquivo .env.</p>':`
      <form class="form-linhas" data-youtube><label class="marcar"><input type="checkbox" name="monetario"> Incluir receita</label>
        <label class="marcar"><input type="checkbox" name="upload"> Autorizar envio</label>
        <label class="marcar"><input type="checkbox" name="agendar"> Autorizar agendamento</label>
        <div class="barra-acoes"><button class="os-button primary">${yt.conectado?"Reconectar canal":"Conectar canal"}</button>
        ${yt.conectado?'<button class="os-button" data-youtube-disconnect type="button">Desconectar</button>':""}</div></form>`}
      <div data-oauth-result aria-live="polite"></div>`)
      +block("Garimpo",`<p>${ga.configurado?"Conector local configurado.":"Configure GARIMPO_PANEL_URL no .env para buscar a partir do painel local do Garimpo. O Radar oferece importação de um resultado JSON."}</p><a class="os-button" href="#/tendencias">Abrir Radar de tendências</a>`)
      +block("Painel clássico",'<p>Acesse o painel anterior para retomar o fluxo que você já usa.</p><a class="os-button" href="/classico">Abrir painel clássico</a>');
    alvo.querySelector(".entrada")?.append(area);
    area.querySelector("[data-youtube]")?.addEventListener("submit",async e=>{
      e.preventDefault();
      const form=e.currentTarget;
      const output=area.querySelector("[data-oauth-result]");
      try {
        const r=requireOk(await api("studio/youtube",{acao:"conectar",analytics:true,monetario:form.elements.monetario.checked,upload:form.elements.upload.checked,agendar:form.elements.agendar.checked}));
        const u=new URL(r.url_autorizacao);
        if(u.origin!=="https://accounts.google.com")throw new Error("Endereço de autorização inesperado.");
        output.innerHTML=`<a class="os-button" href="${esc(u.href)}" target="_blank" rel="noopener noreferrer">Autorizar no Google ↗</a> <button class="os-button" type="button" id="os-oauth-refresh">Verificar conexão</button>`;
        output.querySelector("button").onclick=()=>telaConfig(alvo).catch(err=>toast(err.message,true));
      } catch(err) { toast(err.message,true); }
    });
    area.querySelector("[data-youtube-disconnect]")?.addEventListener("click",async()=>{
      try {requireOk(await api("studio/youtube",{acao:"desconectar"}));await telaConfig(alvo);toast("Canal desconectado");}
      catch(err){toast(err.message,true);}
    });
  }
  async function video(d){
    const slot=document.querySelector("#os-publicacao-slot");
    if(!slot||!d.publicacao?.titulo||!d.arquivos?.video)return;
    const query=new URLSearchParams({episodio:d.nome});
    const [{youtube:yt}, {items:revisoes}, {recibo}, {items:agenda}]=await Promise.all([
      api("studio/integracoes"),api(`studio/revisoes?${query}`),api(`studio/publicar?${query}`),api(`studio/agenda?${query}`)
    ]);
    if(!slot.isConnected || estado.param!==d.nome)return;
    const canal=yt?.canal, conectado=yt?.recursos?.publicar;
    const ultima=revisoes?.find(x=>x.etapa==="publicacao");
    const pronto=ultima?.status==="aprovado";
    const datas=(agenda||[]).filter(x=>x.episodio===d.nome && x.status==="planejado");
    const rotuloData=(data)=>new Date(data).toLocaleString("pt-BR");
    const seletorData=recibo
      ? (recibo.agendamento_solicitado ? '<p>Data vinculada: '+esc(rotuloData(recibo.agendamento_solicitado))+'</p>' : "")
      : (datas.length&&yt?.recursos?.agendar ? '<label>Data do calendário<select name="agenda_id"><option value="">Manter privado</option>'+datas.map(x=>'<option value="'+esc(x.id)+'">'+esc(rotuloData(x.data))+'</option>').join("")+'</select></label>' : "");
    const etapaLinks=`<div class="barra-acoes"><a href="#/roteiros/${encodeURIComponent(d.nome)}" class="os-button">Roteiro</a><a href="#/narracoes/${encodeURIComponent(d.nome)}" class="os-button">Narração</a><a href="#/midia/${encodeURIComponent(d.nome)}" class="os-button">Mídia</a><a href="#/thumbnails/${encodeURIComponent(d.nome)}" class="os-button">Thumbnail Studio</a>${d.arquivos.timeline?`<a href="${url(d.arquivos.timeline)}" class="os-button" download>Baixar timeline</a>`:""}</div>`;
    slot.innerHTML=block("Revisão e publicação",`${etapaLinks}
      <div class="barra-acoes"><button type="button" class="os-button" data-aprovar-edicao>Aprovar edição</button>
      <button type="button" class="os-button" data-aprovar-pacote ${pronto?"disabled":""}>${pronto?"Pacote aprovado":"Aprovar pacote"}</button></div>
      ${!conectado?'<p class="dim">Conecte o canal com permissão de envio em <a href="#/config">Configurações</a>. Use o pacote de publicação para enviar pelo YouTube Studio enquanto isso.</p>':`
      <form class="form-linhas" data-os-publicar>
        <p>Canal <b>${esc(canal?.titulo || canal?.id)}</b>. O envio começa como privado.</p>
        ${seletorData}
        <label class="marcar"><input type="checkbox" name="kids"> Feito para crianças</label>
        <label class="marcar"><input type="checkbox" name="sintetico"> Contém mídia sintética realista</label>
        <label class="marcar"><input type="checkbox" name="confirmado" required> Confirmo o canal, o pacote e a privacidade informados.</label>
        <div class="barra-acoes"><button class="os-button primary" ${pronto?"":"disabled"}>${recibo?.video_id?"Retomar envio":"Enviar como privado"}</button>${recibo?.video_id?'<button class="os-button" type="button" data-verificar-envio>Atualizar estado</button>':""}</div>
      </form>`}
      <p aria-live="polite" data-recibo>${recibo?.video_id?`ID ${esc(recibo.video_id)} · ${esc(recibo.estado)}`:""}</p>`);
    function aprovar(etapa){
      return api("studio/revisoes",{episodio:d.nome,etapa,acao:"aprovar"}).then(()=>{toast("Revisão aprovada");video(d).catch(e=>toast(e.message,true));}).catch(e=>toast(e.message,true));
    }
    slot.querySelector("[data-aprovar-edicao]").onclick=()=>aprovar("edicao");
    slot.querySelector("[data-aprovar-pacote]").onclick=()=>aprovar("publicacao");
    const form=slot.querySelector("[data-os-publicar]");
    function mostrar(recibo) {
      slot.querySelector("[data-recibo]").textContent=recibo?.video_id?`ID ${recibo.video_id} · ${recibo.estado}`:"Esperando confirmação do YouTube";
    }
    if(form) form.onsubmit=async e=>{
      e.preventDefault();
      const fields=e.currentTarget.elements, button=e.currentTarget.querySelector('button');
      button.disabled=true;
      const selecionada=datas.find(x=>x.id===fields.agenda_id?.value);
      const agendaId=recibo?.agenda_id || selecionada?.id;
      const agendarEm=recibo?.agendamento_solicitado || selecionada?.data;
      try {
        const r=await api("studio/publicar",{acao:"enviar",episodio:d.nome,canal_id:canal.id,confirmado:fields.confirmado.checked,
          feito_para_criancas:fields.kids.checked,conteudo_sintetico:fields.sintetico.checked,
          ...(agendaId ? {agenda_id:agendaId} : {}), ...(agendarEm ? {agendar_em:agendarEm} : {})});
        if(r.recibo)mostrar(r.recibo);
        requireOk(r);
        toast("Recebido pelo YouTube");
        await video(d);
      } catch(err){ toast(err.message,true); } finally{button.disabled=false;}
    };
    slot.querySelector("[data-verificar-envio]")?.addEventListener("click",async()=>{
      try {mostrar(requireOk(await api("studio/publicar",{acao:"verificar",episodio:d.nome})).recibo);}
      catch(err){toast(err.message,true);}
    });
  }
  window.StudioExtras={config,video};
})();
