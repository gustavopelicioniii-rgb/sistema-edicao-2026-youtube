import React from "react";
import {AbsoluteFill, Easing, Img, interpolate, Sequence, staticFile, useCurrentFrame, useVideoConfig} from "remotion";
import type {BaseProps} from "./tema";

export type Marcador = {tempo: number; x: number; y: number; texto: string};
type Cena = {
  inicio: number;
  fim: number;
  imagem: string;
  camera?: {inicio: number; fim: number; foco: string};
  rotulo?: {texto: string; entrada: number; saida: number};
  agua?: {tipo: "ondas" | "gotas"; x: number; y: number; inicio: number};
  rota?: {caminho: string; inicio: number; duracao: number; marcadores: Marcador[]};
};
export type IlustracaoNarradaProps = BaseProps & {cenas: Cena[]};

const suave = {extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic)} as const;

const Agua: React.FC<{agua: NonNullable<Cena["agua"]>; tempo: number}> = ({agua, tempo}) => (
  <svg viewBox="0 0 1024 576" style={{position: "absolute", width: "100%", height: "100%"}} aria-hidden>
    {[0, 1, 2].map((i) => {
      const idade = tempo - agua.inicio - i * 0.23;
      const p = Math.max(0, Math.min(1, idade / (agua.tipo === "ondas" ? 1.35 : 0.75)));
      const opacity = idade <= 0 ? 0 : (1 - p) * 0.82;
      if (agua.tipo === "ondas") {
        return <ellipse key={i} cx={agua.x} cy={agua.y} rx={8 + p * 49} ry={2 + p * 12}
          stroke="#edf9f6" strokeWidth={2.4} opacity={opacity} fill="none" />;
      }
      return <ellipse key={i} cx={agua.x + (i - 1) * 18} cy={agua.y + p * p * 88}
        rx={2.9} ry={5 + p * 2} fill="#769eaa" opacity={opacity} />;
    })}
  </svg>
);

const Rota: React.FC<{rota: NonNullable<Cena["rota"]>; tempo: number}> = ({rota, tempo}) => {
  const avance = interpolate(tempo, [rota.inicio, rota.inicio + rota.duracao], [0, 1], suave);
  return <svg viewBox="0 0 1024 576" style={{position: "absolute", width: "100%", height: "100%"}} aria-hidden>
    <path d={rota.caminho} pathLength={1} strokeDasharray={1} strokeDashoffset={1 - avance}
      strokeLinecap="round" fill="none" stroke="#312b27" strokeWidth={10} />
    <path d={rota.caminho} pathLength={1} strokeDasharray={1} strokeDashoffset={1 - avance}
      strokeLinecap="round" fill="none" stroke="#ffcc70" strokeWidth={5} />
    {rota.marcadores.map(({tempo: entrada, x, y, texto}) => {
      const t = interpolate(tempo, [entrada, entrada + 0.32], [0, 1], suave);
      return <g key={texto} transform={`translate(${x} ${y + 8 * (1 - t)})`} opacity={t}>
        <circle r={8} fill="#ffcc70" stroke="#312b27" strokeWidth={3} />
        <rect x={14} y={-36} width={28 + texto.length * 14} height={35} rx={6} fill="#25333a" />
        <text x={26} y={-13} fontFamily="Arial, sans-serif" fontSize={19} fontWeight={700}
          letterSpacing={0.8} fill="#fff2da">{texto}</text>
      </g>;
    })}
  </svg>;
};

const Plano: React.FC<{cena: Cena}> = ({cena}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const tempo = frame / fps;
  const camera = cena.camera;
  const escala = camera ? interpolate(tempo, [0, cena.fim - cena.inicio], [camera.inicio, camera.fim], suave) : 1;
  const rotulo = cena.rotulo;
  const mostrar = rotulo ? Math.min(
    interpolate(tempo, [rotulo.entrada, rotulo.entrada + 0.42], [0, 1], suave),
    interpolate(tempo, [rotulo.saida - 0.28, rotulo.saida], [1, 0], suave),
  ) : 0;
  return <AbsoluteFill style={{backgroundColor: "#f6ebd5", overflow: "hidden"}}>
    <AbsoluteFill style={{transform: `scale(${escala})`, transformOrigin: camera?.foco ?? "center"}}>
      <Img src={staticFile(cena.imagem)} style={{width: "100%", height: "100%", objectFit: "cover"}} />
      {cena.agua && <Agua agua={cena.agua} tempo={tempo} />}
      {cena.rota && <Rota rota={cena.rota} tempo={tempo} />}
    </AbsoluteFill>
    {rotulo && <div style={{
      position: "absolute", left: "5%", bottom: "9%", opacity: mostrar,
      transform: `translateY(${18 * (1 - mostrar)}px)`, borderLeft: "9px solid #d68c47",
      borderRadius: 5, background: "#25333a", color: "#fff1d7", padding: "14px 24px 13px",
      fontFamily: "Arial, sans-serif", fontSize: "3.6vw", fontWeight: 700, letterSpacing: "0.045em",
    }}>{rotulo.texto}</div>}
  </AbsoluteFill>;
};

export const IlustracaoNarrada: React.FC<IlustracaoNarradaProps> = ({cenas}) => {
  const {fps} = useVideoConfig();
  return <AbsoluteFill style={{backgroundColor: "#f6ebd5"}}>
    {cenas.map((cena) => <Sequence key={cena.inicio} from={Math.round(cena.inicio * fps)}
      durationInFrames={Math.round(cena.fim * fps) - Math.round(cena.inicio * fps)}
      premountFor={fps} name={cena.imagem}>
      <Plano cena={cena} />
    </Sequence>)}
  </AbsoluteFill>;
};
