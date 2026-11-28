import React from "react";
import {
  AbsoluteFill,
  OffthreadVideo,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { ComparacaoProps } from "./tema";

// Comparação lado a lado (horizontal) ou empilhada (vertical).
// Rótulos, título e cores vêm 100% das props.
const Painel: React.FC<{
  arquivo: string;
  rotulo: string;
  lado: 0 | 1;
  vertical: boolean;
  props: ComparacaoProps;
}> = ({ arquivo, rotulo, lado, vertical, props }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { tema } = props;
  const neon = tema.estilo === "neon";
  const entrada = spring({ frame: frame - lado * 4, fps, config: { damping: 18, stiffness: 120 } });
  const desloc = interpolate(entrada, [0, 1], [lado === 0 ? -1 : 1, 0]) * (vertical ? props.altura : props.largura) * 0.5;
  const zoom = interpolate(frame, [0, props.duracao_s * fps], [1.0, 1.08]);
  const cor = lado === 0 ? tema.cor_secundaria : tema.cor_primaria;
  const rot = spring({ frame: frame - 10 - lado * 5, fps, config: { damping: 14 } });
  const base = Math.min(props.largura, props.altura);
  return (
    <div
      style={{
        position: "relative",
        flex: 1,
        overflow: "hidden",
        transform: vertical ? `translateY(${desloc}px)` : `translateX(${desloc}px)`,
      }}
    >
      <OffthreadVideo
        src={staticFile(arquivo)}
        muted
        style={{ width: "100%", height: "100%", objectFit: "cover", transform: `scale(${zoom})` }}
      />
      {/* rótulo no topo do painel: a faixa inferior fica livre para as legendas */}
      <div
        style={{
          position: "absolute",
          left: vertical ? base * 0.04 : lado === 0 ? base * 0.04 : undefined,
          right: !vertical && lado === 1 ? base * 0.04 : undefined,
          top: vertical ? base * 0.04 : base * (props.titulo ? 0.15 : 0.05),
          whiteSpace: "nowrap",
          maxWidth: (vertical ? props.largura : props.largura / 2) * 0.88,
          overflow: "hidden",
          textOverflow: "ellipsis",
          transform: `scale(${rot})`,
          transformOrigin: lado === 0 ? "left top" : "right top",
          background: neon ? cor : "rgba(0,0,0,0.55)",
          color: neon ? tema.cor_fundo : tema.cor_texto,
          border: neon ? "none" : `2px solid ${cor}`,
          padding: `${base * 0.012}px ${base * 0.03}px`,
          fontFamily: tema.fonte_titulo,
          fontWeight: 900,
          fontSize: base * 0.05,
          letterSpacing: neon ? 1 : 3,
          textTransform: "uppercase",
          boxShadow: neon ? `0 0 ${base * 0.03}px ${cor}` : "none",
        }}
      >
        {rotulo}
      </div>
    </div>
  );
};

export const Comparacao: React.FC<ComparacaoProps> = (props) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const vertical = props.altura > props.largura;
  const { tema } = props;
  const base = Math.min(props.largura, props.altura);
  const divisor = spring({ frame: frame - 6, fps, config: { damping: 20 } });
  const tituloOp = interpolate(frame, [12, 22], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const saida = interpolate(frame, [props.duracao_s * fps - 8, props.duracao_s * fps], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  return (
    <AbsoluteFill style={{ background: tema.cor_fundo, opacity: saida }}>
      <div style={{ display: "flex", flexDirection: vertical ? "column" : "row", width: "100%", height: "100%" }}>
        <Painel arquivo={props.esquerda.arquivo} rotulo={props.rotulos[0]} lado={0} vertical={vertical} props={props} />
        <Painel arquivo={props.direita.arquivo} rotulo={props.rotulos[1]} lado={1} vertical={vertical} props={props} />
      </div>
      {/* divisória */}
      <div
        style={{
          position: "absolute",
          background: tema.cor_primaria,
          boxShadow: tema.estilo === "neon" ? `0 0 ${base * 0.02}px ${tema.cor_primaria}` : "none",
          ...(vertical
            ? { left: 0, top: "50%", height: base * 0.008, width: `${divisor * 100}%`, transform: "translateY(-50%)" }
            : { top: 0, left: "50%", width: base * 0.008, height: `${divisor * 100}%`, transform: "translateX(-50%)" }),
        }}
      />
      {props.titulo ? (
        <div
          style={{
            position: "absolute",
            top: base * 0.05,
            width: "100%",
            textAlign: "center",
            opacity: tituloOp,
            fontFamily: tema.fonte_titulo,
            fontWeight: 900,
            fontSize: base * 0.055,
            color: tema.cor_texto,
            textShadow: "0 4px 18px rgba(0,0,0,0.85)",
            textTransform: "uppercase",
          }}
        >
          {props.titulo}
        </div>
      ) : null}
    </AbsoluteFill>
  );
};
