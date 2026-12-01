import React from "react";
import {AbsoluteFill, OffthreadVideo, interpolate, staticFile, useCurrentFrame} from "remotion";
import {BaseProps, MidiaRef} from "./tema";

export type HabilidadeProps = BaseProps & {
  habilidade: string;
  texto?: string;
  nome?: string;
  descricao?: string;
  valor?: number;
  unidade?: string;
  rotulo?: string;
  entrada_texto_s?: number;
  marcos?: {data: string; texto?: string}[];
  navio?: string;
  objeto?: string;
  trecho?: string;
  fonte?: string;
  selo?: string;
  fundo?: MidiaRef;
};

const ColagemEditorial: React.FC<HabilidadeProps & {frame: number}> = (p) => {
  const vertical = p.altura > p.largura;
  const base = Math.min(p.largura, p.altura);
  const entrada = (atraso: number) => {
    const t = interpolate(p.frame / p.fps, [atraso, atraso + .42], [0, 1], {
      extrapolateLeft: "clamp", extrapolateRight: "clamp",
    });
    return 1 - (1 - t) ** 3;
  };
  const imagem = entrada(.04);
  const ancora = p.entrada_texto_s ?? 0;
  const texto = entrada(ancora + .19);
  const escala = 1.015 + .055 * p.frame / Math.max(p.duracao_s * p.fps, 1);
  const tema = p.tema;
  const temTexto = Boolean(p.texto || p.selo);
  return <AbsoluteFill style={{backgroundColor: tema.cor_fundo,
    backgroundImage: "radial-gradient(#35473823 1px, transparent 1px), linear-gradient(120deg, #fff1, #6c452523)",
    backgroundSize: "7px 7px, 100% 100%",
    color: tema.cor_texto, fontFamily: tema.fonte_texto}}>
    <div style={{position:"absolute", left:vertical ? "9%" : temTexto ? "40%" : "14%",
      right:vertical ? "9%" : temTexto ? "7%" : "14%", top:vertical ? "14%" : "16%",
      height:vertical ? "40%" : "64%", opacity:imagem, transform:`translateY(${(1-imagem)*base*.055}px)`}}>
      <AbsoluteFill style={{background:tema.cor_secundaria, opacity:.45, transform:"rotate(2.9deg) translate(1.5%, 1.5%)"}}/>
      <AbsoluteFill style={{background:"#fff7e6", padding:base*.018, paddingBottom:base*.052,
        boxShadow:"0 12px 36px #19232d36", transform:"rotate(-1.6deg)"}}>
        <div style={{position:"relative", flex:1, overflow:"hidden", background:tema.cor_secundaria}}>
          {p.fundo && <OffthreadVideo src={staticFile(p.fundo.arquivo)} muted style={{
            width:"100%", height:"100%", objectFit:"cover", transform:`scale(${escala})`,
            filter:"saturate(0.76) contrast(1.06)",
          }}/>}
        </div>
        {p.fonte && <span style={{position:"absolute", bottom:base*.013, left:base*.018,
          fontSize:base*.021, letterSpacing:base*.001, color:tema.cor_texto}}>{p.fonte}</span>}
      </AbsoluteFill>
      <div style={{position:"absolute", width:base*.12, height:base*.032, top:-base*.01,
        left:"9%", transform:"rotate(-8deg)", background:"#d8ba80b8"}}/>
    </div>
    {temTexto && <div style={{position:"absolute", left:vertical ? "9%" : "8%",
      top:vertical ? "60%" : "36%", maxWidth:vertical ? "82%" : "42%",
      opacity:texto, transform:`translateX(${(texto-1)*base*.047}px)`}}>
      {p.selo && <div style={{display:"inline-block", padding:`0.31em 0.52em`, background:tema.cor_primaria,
        color:"#fff9ec", fontWeight:750, fontSize:base*.032, letterSpacing:base*.002}}>{p.selo}</div>}
      {p.texto && <div style={{marginTop:base*.017, background:"#fff2da", padding:base*.022,
        fontFamily:tema.fonte_titulo, fontWeight:750, fontSize:base*(vertical ? .069 : .075),
        lineHeight:1.04, boxShadow:"4px 7px 0 #1a2c3028", overflowWrap:"anywhere"}}>{p.texto}</div>}
      <div style={{background:tema.cor_primaria, height:base*.006, width:base*.25*entrada(ancora + .48), marginTop:base*.014}}/>
    </div>}
  </AbsoluteFill>;
};

const Cronologia: React.FC<HabilidadeProps & {frame: number}> = (p) => {
  const base = Math.min(p.largura, p.altura);
  const marcos = p.marcos ?? [];
  return <AbsoluteFill style={{background: p.tema.cor_fundo, color: p.tema.cor_texto,
    fontFamily: p.tema.fonte_titulo, justifyContent: "center", padding: base * .095}}>
    <div style={{alignSelf: "center", width: "100%", maxWidth: base * 1.12}}>
      {marcos.map(({data, texto}, i) => {
        const t = p.frame / p.fps - i * .24;
        const opacidade = interpolate(t, [0, .35], [0, 1], {extrapolateLeft: "clamp", extrapolateRight: "clamp"});
        return <div key={i} style={{display: "grid", gridTemplateColumns: `${base * .26}px 1fr`,
          alignItems: "center", minHeight: base * .15, gap: base * .027, opacity: opacidade,
          borderTop: `2px solid ${p.tema.cor_primaria}`, paddingBlock: base * .024}}>
          <span style={{fontWeight: 750, fontSize: base * .082, fontVariantNumeric: "tabular-nums"}}>{data}</span>
          {texto && <span style={{fontFamily: p.tema.fonte_texto, fontSize: base * .042,
            lineHeight: 1.17, overflowWrap: "anywhere"}}>{texto}</span>}
        </div>;
      })}
    </div>
  </AbsoluteFill>;
};

const ContrasteFlutuacao: React.FC<HabilidadeProps & {frame: number}> = (p) => {
  const vertical = p.altura > p.largura;
  const base = Math.min(p.largura, p.altura);
  const movimento = interpolate(p.frame / p.fps, [.22, 1.65], [0, 66],
    {extrapolateLeft: "clamp", extrapolateRight: "clamp"});
  const destaque = interpolate(p.frame / p.fps, [.8, 1.28], [0, 1],
    {extrapolateLeft: "clamp", extrapolateRight: "clamp"});
  const tinta = p.tema.cor_texto;
  const agua = "#214b65";
  const borda = p.tema.cor_primaria;
  return <AbsoluteFill style={{background: "#0b1928", color: tinta, fontFamily: p.tema.fonte_titulo,
    justifyContent: "flex-start", alignItems: "center", paddingTop: p.altura * (vertical ? .17 : .13)}}>
    <div style={{fontSize: base * .057, fontWeight: 750, marginBottom: base * .04, textAlign: "center"}}>O mesmo aço</div>
    <div style={{display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", width: p.largura * .86,
      maxWidth: p.altura * 1.54, gap: base * .025}}>
      {[
        {nome: p.navio, estado: "Flutua", navio: true},
        {nome: p.objeto, estado: "Afunda", navio: false},
      ].map(({nome, estado, navio}) => <div key={estado} style={{minWidth: 0, textAlign: "center"}}>
        <svg width="100%" viewBox="0 0 360 230" role="img" aria-label={estado}
          style={{background: "#142a3c", borderRadius: base * .016, display: "block"}}>
          <rect x="0" y="111" width="360" height="119" fill={agua}/>
          <path d="M0 111h360" fill="none" stroke={borda} strokeWidth="3" strokeDasharray="8 6"/>
          {navio ? <g transform={`translate(0 ${Math.sin(p.frame / p.fps * 2.8) * 2})`}>
            <path d="M63 91h238l-25 36H104z" fill="#c3d8e7"/>
            <path d="M86 111h201l-11 16H104z" fill="#5088a7"/>
            <path d="M113 91V66h39v25m7 0V72h33v19m8 0V66h37v25m7 0V75h31v16"
              fill="#8daaba" stroke="#d6e8f0" strokeWidth="2"/>
          </g> : <g transform={`translate(0 ${movimento}) rotate(17 180 98)`} fill="#b8cfdd" stroke="#e9f0f5">
            <path d="M156 84h49v12h-49zM171 96h19v37h-19z" strokeWidth="2"/>
            <path d="M169 102l22-5m-22 13 22-5m-22 13 22-5m-22 13 22-5" fill="none" strokeWidth="2"/>
          </g>}
        </svg>
        <div style={{fontWeight: 700, fontSize: base * .043, marginTop: base * .019, overflowWrap: "anywhere"}}>{nome}</div>
        <div style={{fontFamily: p.tema.fonte_texto, color: "#92d7ef", opacity: destaque,
          fontSize: base * .033, marginTop: base * .006}}>{estado}</div>
      </div>)}
    </div>
  </AbsoluteFill>;
};

const Sobreposicao: React.FC<HabilidadeProps & {frame: number; titulo?: string}> = (p) => {
  const base = Math.min(p.largura, p.altura);
  const credito = p.habilidade === "legenda_nome";
  const t = p.frame / p.fps - (p.entrada_texto_s ?? 0);
  const opacidade = interpolate(t, [0, .25, 2.9, 3.25], [0, 1, 1, 0],
    {extrapolateLeft: "clamp", extrapolateRight: "clamp"});
  return <AbsoluteFill style={{background: p.tema.cor_fundo}}>
    {p.fundo && <OffthreadVideo src={staticFile(p.fundo.arquivo)} muted style={{
      width: "100%", height: "100%", objectFit: credito ? "contain" : "cover",
    }} />}
    <div style={{position: "absolute", top: p.altura * .12, left: p.largura * .07, maxWidth: p.largura * .8,
      background: p.tema.cor_fundo, color: p.tema.cor_texto, borderLeft: `${base * .006}px solid ${p.tema.cor_primaria}`,
      padding: `${base * .018}px ${base * .028}px`, fontFamily: p.tema.fonte_titulo, opacity: opacidade,
      overflowWrap: "anywhere"}}>
      <div style={{fontSize: base * (credito ? .047 : .066), fontWeight: credito ? 600 : 750,
        lineHeight: 1.08}}>{p.titulo}</div>
      {p.descricao && <div style={{fontFamily: p.tema.fonte_texto, fontSize: base * .029,
        marginTop: base * .009}}>{p.descricao}</div>}
    </div>
  </AbsoluteFill>;
};

export const Habilidade: React.FC<HabilidadeProps> = (p) => {
  const frame = useCurrentFrame();
  const opacidade = interpolate(frame, [0, p.fps * .35], [0, 1], {extrapolateRight:"clamp"});
  const subida = (1 - opacidade) * p.altura * .035;
  const fracao = interpolate(frame, [0, p.fps * 1.25], [0, 1], {extrapolateRight:"clamp"});
  const numero = new Intl.NumberFormat("pt-BR", {maximumFractionDigits:2}).format((p.valor || 0) * fracao);
  const titulo = p.habilidade === "numero_grande" ? p.rotulo ?? (numero + (p.unidade ? " " + p.unidade : ""))
    : p.habilidade === "citacao_documento" ? "“" + p.trecho + "”" : p.nome || p.texto;
  const apoio = p.descricao || p.fonte;
  const rodape = p.habilidade === "legenda_nome";
  const tamanho = Math.min(p.largura,p.altura);

  if (p.habilidade === "colagem_editorial") return <ColagemEditorial {...p} frame={frame} />;
  if (p.habilidade === "linha_do_tempo") return <Cronologia {...p} frame={frame} />;
  if (p.habilidade === "contraste_flutuacao") return <ContrasteFlutuacao {...p} frame={frame} />;
  if (p.fundo && p.entrada_texto_s !== undefined) return <Sobreposicao {...p} frame={frame} titulo={titulo} />;
  return <AbsoluteFill style={{background:p.tema.cor_fundo, color:p.tema.cor_texto,
    fontFamily:p.tema.fonte_titulo, justifyContent:rodape?"flex-end":"center", padding:tamanho*.08}}>
    {p.fundo && <AbsoluteFill style={{overflow:"hidden", opacity:.44}}>
      <OffthreadVideo src={staticFile(p.fundo.arquivo)} muted style={{width:"100%",height:"100%",objectFit:"cover"}} />
    </AbsoluteFill>}
    <div style={{position:"relative", opacity:opacidade, transform:`translateY(${subida}px)`, maxWidth:"100%",
      textAlign:rodape?"left":"center", borderLeft:rodape?`8px solid ${p.tema.cor_primaria}`:undefined,
      padding:rodape?tamanho*.03:0, background:rodape?p.tema.cor_fundo:undefined}}>
      <div style={{fontSize:tamanho*(rodape?.058:p.habilidade==="citacao_documento"?.075:.105), fontWeight:800,
        lineHeight:1.06, overflowWrap:"anywhere"}}>{titulo}</div>
      {apoio && <div style={{fontSize:tamanho*.035, marginTop:tamanho*.025}}>{apoio}</div>}
    </div>
  </AbsoluteFill>;
};
