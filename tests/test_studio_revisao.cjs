const assert = require("node:assert/strict");
const {test} = require("node:test");
const {revisarTrechos} = require("../painel/studio-edicao.js");

test("lista avisos e só marca repetição quando a faixa da fonte coincide", () => {
  const takes = [
    {tipo:"clipe", fonte:"a", inicio:0, fim:2, entrada:5},
    {tipo:"clipe", fonte:"a", inicio:2, fim:4, entrada:9},
    {tipo:"clipe", fonte:"a", inicio:4, fim:6, entrada:5.5},
    {tipo:"clipe", fonte:"b", inicio:7, fim:9, revisar:true, revisao_ia:"Verificar legenda"},
  ];
  const fila = revisarTrechos(takes,{a:{origem:"acervo próprio"}},30,10);
  assert.deepEqual(fila.map(({inicio,fim}) => [inicio,fim]), [[4,6],[6,7],[7,9],[9,10]]);
  assert.match(fila[0].avisos[0], /Repete/);
  assert.match(fila[1].avisos[0], /Sem imagem/);
  assert.deepEqual(fila[2].avisos, ["Verificar legenda", "Fonte indisponível. Restaure o arquivo ou troque a mídia."]);
  assert.match(fila[3].avisos[0], /Sem imagem no fim/);
});

test("mostra licença de uma sobreposição e usa confiança só com triagem conhecida", () => {
  const takes = [
    {tipo:"clipe", fonte:"privada", inicio:0, fim:2, selecao:"manual", confianca:0},
    {tipo:"motion", inicio:2, fim:4, midias:{fundo:{fonte:"banco", entrada:0}}},
    {tipo:"clipe", fonte:"licenciada", inicio:4, fim:6, selecao:"clip", confianca:.18},
  ];
  const fontes = {
    privada: {imagem:"usuario"}, banco: {licenca:"Somente editorial", uso_comercial:false},
    licenciada: {licenca:"Acervo licenciado"},
  };
  const fila = revisarTrechos(takes,fontes,30,6,{uso_comercial:true,clip_limiar:.25});
  assert.deepEqual(fila.map(x => x.indice), [1,2]);
  assert.match(fila[0].avisos[0], /restringe uso comercial \(fundo\)/);
  assert.match(fila[1].avisos[0], /Baixa relação/);
});
