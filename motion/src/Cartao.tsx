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
import { CartaoProps } from "./tema";

// Cartão genérico: serve para data ("July 20, 1969"), título de capítulo ou
// manchete. O motor escolhe o template; o texto vem da timeline.
export const Cartao: React.FC<CartaoProps & { variante: "data" | "titulo" }> = (props) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { tema } = props;
  const base = Math.min(props.largura, props.altura);
  const total = props.duracao_s * fps;
  const neon = tema.estilo === "neon";

  const fadeIn = interpolate(frame, [0, neon ? 6 : 18], [0, 1], { extrapolateRight: "clamp" });
  const fadeOut = interpolate(frame, [total - (neon ? 6 : 18), total], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const linha = spring({ frame: frame - 8, fps, config: { damping: 30, stiffness: 60 } });
  const sobe = spring({ frame: frame - 4, fps, config: { damping: 26, stiffness: 70 } });
  const apoioOp = interpolate(frame, [18, 34], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const zoom = interpolate(frame, [0, total], [1.04, 1.12]);
  const grande = props.variante === "data" ? base * 0.11 : base * 0.095;

  return (
    <AbsoluteFill style={{ background: tema.cor_fundo, opacity: fadeIn * fadeOut }}>
      {props.fundo ? (
        <AbsoluteFill style={{ transform: `scale(${zoom})` }}>
          <OffthreadVideo
            src={staticFile(props.fundo.arquivo)}
            muted
            style={{ width: "100%", height: "100%", objectFit: "cover", filter: "brightness(0.38) saturate(0.6)" }}
          />
        </AbsoluteFill>
      ) : null}
      <AbsoluteFill
        style={{
          justifyContent: "center",
          alignItems: "center",
          flexDirection: "column",
          padding: base * 0.08,
          textAlign: "center",
        }}
      >
        {props.sobrescrito ? (
          <div
            style={{
              fontFamily: tema.fonte_texto,
              fontSize: base * 0.032,
              letterSpacing: base * 0.008,
              textTransform: "uppercase",
              color: tema.cor_secundaria,
              opacity: apoioOp,
              marginBottom: base * 0.02,
            }}
          >
            {props.sobrescrito}
          </div>
        ) : null}
        <div
          style={{
            fontFamily: tema.fonte_titulo,
            fontSize: grande,
            fontWeight: neon ? 900 : 400,
            color: tema.cor_texto,
            lineHeight: 1.05,
            transform: `translateY(${(1 - sobe) * base * 0.05}px)`,
            textShadow: neon ? `0 0 ${base * 0.03}px ${tema.cor_primaria}` : "0 3px 20px rgba(0,0,0,0.6)",
          }}
        >
          {props.principal}
        </div>
        <div
          style={{
            height: Math.max(2, base * 0.003),
            width: `${linha * base * 0.5}px`,
            background: tema.cor_primaria,
            margin: `${base * 0.03}px 0`,
          }}
        />
        {props.apoio ? (
          <div
            style={{
              fontFamily: tema.fonte_texto,
              fontSize: base * 0.042,
              color: tema.cor_texto,
              opacity: apoioOp * 0.9,
              fontStyle: neon ? "normal" : "italic",
              maxWidth: props.largura * 0.8,
            }}
          >
            {props.apoio}
          </div>
        ) : null}
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
