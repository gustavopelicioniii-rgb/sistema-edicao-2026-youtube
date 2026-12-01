"use strict";
window.StudioLote = {
  montar(el, opcoes) {
    el.innerHTML = '<label>Arquivos ou ZIP <input type="file" multiple data-arquivos></label><label>Pasta inteira <input type="file" webkitdirectory multiple data-pasta></label><label><input type="checkbox" data-ref> Material de referência visual</label><button type="button" class="os-button" data-enviar>Enviar material</button><p role="status" aria-live="polite" data-status></p>';
    const buscar = (s) => el.querySelector(s);
    const aviso = (msg) => {buscar("[data-status]").textContent=msg; opcoes.aoAtualizar?.(msg);};
    const catalogo=document.createElement("div");
    el.append(catalogo);
    const mostrar=async (destino)=>{
      if(!destino || opcoes.tipo==="canal") return;
      const {itens}=await api("catalogo/episodio/"+encodeURIComponent(destino));
      if(!itens.length) return;
      const filtro=document.createElement("input");
      filtro.type="search"; filtro.placeholder="Buscar no catálogo";
      filtro.setAttribute("aria-label","Buscar no catálogo");
      const grade=document.createElement("div");
      grade.className="os-catalogo-lote";
      const mais=document.createElement("button");
      mais.type="button"; mais.className="os-button"; mais.textContent="Carregar mais";
      let limite=24;
      function desenhar(){
        const termo=filtro.value.toLocaleLowerCase();
        const resultados=itens.filter(i=>[i.nome,i.descricao,i.tipo].some(x=>String(x||"").toLocaleLowerCase().includes(termo)));
        grade.innerHTML=resultados.slice(0,limite).map(i=>`<figure>
          <img loading="lazy" alt="" src="${url("/arquivo/"+encodeURIComponent(destino)+"/"+i.miniatura.split("/").map(encodeURIComponent).join("/"))}">
          <figcaption>${esc(i.nome)}${i.paragrafo_sugerido ? " · parágrafo "+Number(i.paragrafo_sugerido) : ""}</figcaption>
        </figure>`).join("");
        mais.hidden=resultados.length<=limite;
      }
      filtro.oninput=()=>{limite=24;desenhar();};
      mais.onclick=()=>{limite+=24;desenhar();};
      catalogo.replaceChildren(filtro,grade,mais);
      desenhar();
    };
    if(opcoes.destino) mostrar(opcoes.destino).catch(()=>{});
    let arquivos = [], lote, chave;
    for(const campo of el.querySelectorAll('input[type="file"]')) campo.onchange=()=>{
      arquivos=[...campo.files]; lote=null;
      aviso(arquivos.length+" arquivo(s) selecionados.");
    };
    buscar("[data-enviar]").onclick=async ()=>{
      const botao=buscar("[data-enviar]");
      if(!arquivos.length){aviso("Selecione arquivos ou uma pasta.");return;}
      botao.disabled=true;
      el.querySelectorAll("input").forEach((input)=>input.disabled=true);
      el.dataset.enviando="true";
      try {
        const tipo=opcoes.tipo || "episodio";
        const refs=buscar("[data-ref]").checked;
        const lista=arquivos.map(f=>({nome:f.webkitRelativePath||f.name,tamanho:f.size,referencia:refs}));
        const assinatura=JSON.stringify([tipo,opcoes.destino,opcoes.chaveContexto?.(),refs,lista,arquivos.map(f=>f.lastModified)]);
        const digest=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(assinatura));
        chave="studio-lote-"+Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,"0")).join("");
        if(!lote && localStorage.getItem(chave)){
          try {
            const salvo=JSON.parse(localStorage.getItem(chave));
            lote=await api("lote/"+salvo.id);
            if(salvo.reserva) opcoes.restaurar?.(salvo.reserva);
          } catch {localStorage.removeItem(chave);}
        }
        if(!lote){
          const reserva=opcoes.reservar ? await opcoes.reservar() : null;
          const destino=opcoes.destino||reserva?.episodio||await opcoes.obterEpisodio();
          lote=await api("lote",{tipo,destino,arquivos:lista});
          localStorage.setItem(chave,JSON.stringify({id:lote.id,reserva}));
        }
        const r=await api("lote/"+lote.id);
        let total=r.offsets.reduce((a,b)=>a+b,0);
        const max=arquivos.reduce((a,f)=>a+f.size,0);
        const fila=arquivos.map((f,i)=>({f,i}));
        let falha;
        async function enviar(){
          while(fila.length && !falha){
            const {f,i}=fila.shift();
            let offset=r.offsets[i];
            while(offset<f.size && !falha){
              try {
                const resp=await fetch("/api/lote/"+lote.id+"/arquivo?indice="+i+"&offset="+offset,{
                  method:"PUT",headers:{"X-FV-Token":TOKEN},body:f.slice(offset,offset+8*1024*1024)
                });
                const novo=await resp.json();
                if(!resp.ok) throw Error(novo.erro);
                total+=novo.offset-offset; offset=novo.offset;
                aviso("Enviando · "+Math.round(100*total/max)+"%");
              } catch(e){falha=e;}
            }
          }
        }
        if(r.status==="enviando") await Promise.all(Array.from({length:4},enviar));
        if(falha) throw falha;
        let atual=await api("lote/"+lote.id+"/concluir",{});
        while(atual.status==="processando"){
          aviso("Preparando material · "+atual.feitos+" de "+atual.total);
          await new Promise(ok=>setTimeout(ok,600));
          atual=await api("lote/"+lote.id);
        }
        if(atual.status!=="pronto") throw Error(atual.erro||"Processamento interrompido.");
        localStorage.removeItem(chave);
        aviso(atual.total+" arquivo(s) preparados");
        await mostrar(atual.destino);
        await opcoes.aoConcluir?.(atual);
      } catch(err){aviso(err.message+" Clique novamente para retomar.");}
      finally{botao.disabled=false;el.querySelectorAll("input").forEach((input)=>input.disabled=false);delete el.dataset.enviando;}
    };
  }
};
