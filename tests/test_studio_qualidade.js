"use strict";

const { readFileSync } = require("node:fs");
const { runInNewContext } = require("node:vm");
const assert = require("node:assert/strict");
const { test } = require("node:test");

const fonte = readFileSync(require("node:path").join(__dirname, "../painel/studio-qualidade.js"), "utf8");

function criarPainel(permissao) {
  const eventos = [];
  const dados = new Map();
  const location = {};
  class Notificacao {
    static permission = permissao;
    static async requestPermission() { eventos.push("pedido"); }
    constructor(titulo, opcoes) {
      this.titulo = titulo;
      this.opcoes = opcoes;
      eventos.push(this);
    }
    close() { eventos.push("fechada"); }
  }
  const document = { title: "Studio OS" };
  const window = { Notification: Notificacao, focus() { eventos.push("foco"); } };
  runInNewContext(fonte, { document, window, location, localStorage: {
    getItem(k) { return dados.get(k); },
    setItem(k, v) { dados.set(k, v); },
  } });
  return { modulo: window.StudioQualidade, document, location, eventos };
}

const trabalho = { id: "1", tipo: "produzir", episodio: "teste", titulo: "Meu vídeo" };

test("observa conclusão uma vez e abre o acompanhamento", () => {
  const { modulo, document, location, eventos } = criarPainel("granted");
  modulo.observar([{ ...trabalho, status: "rodando" }]);
  modulo.observar([{ ...trabalho, status: "ok", etapa: "shorts" }]);
  modulo.observar([{ ...trabalho, status: "ok" }]);
  assert.equal(document.title, "✓ Pronto — Studio OS");
  assert.equal(eventos.length, 1);
  assert.equal(eventos[0].titulo, "Vídeo pronto: Meu vídeo");
  eventos[0].onclick();
  assert.equal(location.hash, "#/producao/teste");
  assert.equal(eventos[2], "foco");
});

test("permissão negada altera o título mesmo que falhe antes do primeiro poll", () => {
  const { modulo, document, eventos } = criarPainel("denied");
  modulo.prepararProducao();
  modulo.registrar(trabalho);
  modulo.observar([{ ...trabalho, status: "erro", etapa: "render" }]);
  assert.equal(document.title, "✕ Erro — Studio OS");
  assert.deepEqual(eventos, []);
});

test("pede permissão uma vez na primeira produção e não reproduz histórico", () => {
  const { modulo, document, eventos } = criarPainel("default");
  modulo.observar([{ ...trabalho, status: "ok" }]);
  modulo.prepararProducao();
  modulo.prepararProducao();
  assert.equal(document.title, "Studio OS");
  assert.deepEqual(eventos, ["pedido"]);
});

test("sucesso de etapa parcial e cancelamento não sinalizam vídeo pronto", () => {
  const { modulo, document, eventos } = criarPainel("granted");
  const outro = { ...trabalho, id: "2" };
  modulo.observar([{ ...trabalho, status: "rodando" }, { ...outro, status: "na_fila" }]);
  modulo.observar([{ ...trabalho, status: "ok", comando: "fv produzir teste --ate roteiro" },
                   { ...outro, status: "cancelado" }]);
  assert.equal(document.title, "Studio OS");
  assert.deepEqual(eventos, []);
});
