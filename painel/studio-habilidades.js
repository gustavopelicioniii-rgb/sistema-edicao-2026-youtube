"use strict";
window.StudioHabilidades = {
  async montar(el) {
    const {items}=await api("habilidades");
    el.innerHTML=items.map(x=>'<article class="os-sheet"><h3>'+esc(x.nome||x.id)+'</h3><p>'+esc(x.descricao||x.quando_usar||"")+'</p></article>').join("");
  },
};
