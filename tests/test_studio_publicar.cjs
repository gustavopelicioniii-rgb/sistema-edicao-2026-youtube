const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const window = {};
vm.runInNewContext(fs.readFileSync(require.resolve("../painel/studio-extras.js"), "utf8"), {window, TextEncoder});
const {validarRevisao, textoProgresso} = window.StudioPublicar;
const privado = {titulo: "Roteiro", descricao: "00:00 Introdução", tags: ["roteiro"], modo: "private", confirmado: true};

test("valida contagens, consentimento e data antes de enviar", () => {
  assert.equal(validarRevisao(privado), null);
  assert.equal(validarRevisao({...privado, titulo: "🎬".repeat(100)}), null);
  assert.match(validarRevisao({...privado, titulo: "x".repeat(101)}), /100 caracteres/);
  assert.match(validarRevisao({...privado, descricao: "á".repeat(2501)}), /5000 bytes/);
  assert.match(validarRevisao({...privado, tags: ["duas " + "x".repeat(494)]}), /500 caracteres/);
  assert.match(validarRevisao({...privado, confirmado: false}), /Confirme o canal/);
  assert.match(validarRevisao({...privado, modo: "public"}), /Confirme separadamente/);
  assert.equal(validarRevisao({...privado, modo: "public", confirmarPublico: true}), null);
  const hoje = Date.parse("2026-11-28T18:00:00-03:00");
  assert.match(validarRevisao({...privado, modo: "agendado", agendarEm: "2026-11-28T18:01:00-03:00"}, hoje), /um minuto/);
  assert.equal(validarRevisao({...privado, modo: "agendado", agendarEm: "2026-11-30T18:00:00-03:00"}, hoje), null);
});

test("mostra fases de upload, processamento e agendamento em Brasília", () => {
  assert.match(textoProgresso({progresso: {fase: "enviando", percentual: 45}}), /45%/);
  assert.match(textoProgresso({progresso: {fase: "processando"}}), /Processando/);
  assert.match(textoProgresso({recibo: {estado: "agendado", agendado_em: "2026-11-30T21:00:00Z"}}), /18:00.*Brasília/);
  assert.match(textoProgresso({progresso: {fase: "interrompido"}}), /Retome/);
});
