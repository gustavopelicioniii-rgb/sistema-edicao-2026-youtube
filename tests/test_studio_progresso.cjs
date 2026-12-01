const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const {test} = require("node:test");

const contexto = {
  ETAPAS: [["roteiro", "Roteiro"], ["narracao", "Narração"], ["render", "Render"]],
  fmtSeg: String,
  esc: valor => String(valor).replaceAll("<", "&lt;")
};
vm.createContext(contexto);
vm.runInContext(fs.readFileSync(path.join(__dirname, "../painel/studio-video.js"), "utf8"), contexto);

test("realça a etapa ativa com seu percentual e sua mensagem", () => {
  const d = {etapas: {roteiro: {status:"ok"}},
    trabalho: {status:"rodando", etapa:"narracao", progresso:{atual: 5, total: 20, msg:"voz do parágrafo 5"}}};
  const html = contexto.htmlProgressoVideo(d);
  assert.match(html, /1 de 3 etapas concluídas/);
  assert.match(html, /25% nesta etapa/);
  assert.match(html, /voz do parágrafo 5/);
  assert.match(html, /data-estado="rodando" aria-current="step"/);
  assert.doesNotMatch(contexto.htmlProgressoVideo({...d, trabalho:{...d.trabalho, progresso:null}}), /<progress/);
});

test("sinaliza revisão pronta, fila e execução parcial", () => {
  const d = {etapas: {roteiro: {status:"ok"}}, trabalho:{status:"ok"}};
  assert.match(contexto.htmlProgressoVideo(d, {ativa:true, estado:"pronta"}), /Revisão da abertura · Aguardando aprovação/);
  assert.match(contexto.htmlProgressoVideo(d), /Execução concluída/);
  assert.match(contexto.htmlProgressoVideo({...d, trabalho:{status:"na_fila"}}), /Na fila/);
  assert.match(contexto.htmlProgressoVideo({...d, trabalho:{status:"interrompido", etapa:"narracao"}}), /Interrompida/);
});
