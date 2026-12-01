import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { BaseProps } from "./tema";

export type EmpuxoProps = BaseProps & { titulo: string; empuxo: string; peso: string; contexto?: string };

export const DiagramaEmpuxo: React.FC<EmpuxoProps> = ({ titulo, empuxo, peso, contexto, largura, altura, tema }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const vertical = altura > largura;
  const escala = Math.min(largura / 960, altura / 780);
  const entrada = interpolate(frame, [0, fps * .35], [.2, 1], { extrapolateRight: "clamp" });
  const setas = interpolate(frame, [0, fps * .6], [.3, 1], { extrapolateRight: "clamp" });
  const texto = "#f1f6fb";
  const azul = "#6fe1ff";
  const laranja = "#ffbd88";
  return <AbsoluteFill style={{ background: "#0b1928", color: texto, fontFamily: tema.fonte_titulo || "Arial",
    alignItems: "center", justifyContent: "flex-start", paddingTop: altura * (vertical ? .18 : .075) }}>
    <div style={{ width: largura * .88, textAlign: "center", opacity: entrada }}>
      {!contexto && <div style={{ color: azul, fontSize: 22 * escala, fontWeight: 700, letterSpacing: 3 * escala }}>FORÇAS EM EQUILÍBRIO</div>}
      <h1 style={{ margin: `${10 * escala}px 0 0`, fontSize: 54 * escala, lineHeight: 1.04 }}>{titulo}</h1>
    </div>
    <svg width={Math.min(largura * .88, altura * 1.07)} viewBox="0 0 840 370" role="img"
      aria-label={`${empuxo} para cima, ${peso} para baixo`}
      style={{ marginTop: 12 * escala, opacity: entrada, flexShrink: 0 }}>
      <defs>
        <pattern id="empuxo-agua" width="50" height="28" patternUnits="userSpaceOnUse">
          <path d="M0 15 Q12 8 25 15 T50 15" stroke="#477f9c" strokeWidth="1.5" opacity=".35" fill="none" />
        </pattern>
      </defs>
      <rect x="0" y="192" width="840" height="152" rx="16" fill="#113b57"/>
      <rect x="0" y="192" width="840" height="149" fill="url(#empuxo-agua)"/>
      <path d="M0 192 H840" stroke={azul} strokeWidth="3" strokeDasharray="10 9" opacity=".6"/>
      <path d="M204 164 H627 L573 224 H278 Z" fill="#c6d8e6" stroke={texto} strokeWidth="4"/>
      <path d="M241 192 H602 L573 224 H278 Z" fill="#5088a7"/>
      <path d="M330 164 V131 H401 V164 M410 164 V119 H478 V164 M487 164 V137 H546 V164"
        fill="#8eabbf" stroke={texto} strokeWidth="3"/>
      <path d="M271 164 V108 H312 V164 M283 108 V87" fill="#afc4d3" stroke={texto} strokeWidth="3"/>
      <g opacity={setas}>
        <path d="M355 258 V86 M337 106 L355 86 L373 106" fill="none" stroke={azul} strokeWidth="11"
          strokeLinejoin="round" strokeLinecap="round"/>
        <path d="M479 80 V252 M461 232 L479 252 L497 232" fill="none" stroke={laranja} strokeWidth="11"
          strokeLinejoin="round" strokeLinecap="round"/>
        <text x="340" y="317" textAnchor="end" fill={azul} fontSize={empuxo.length > 13 ? 27 : 35} fontWeight="700">{empuxo}</text>
        <text x="500" y="317" fill={laranja} fontSize={peso.length > 13 ? 27 : 35} fontWeight="700">{peso}</text>
      </g>
    </svg>
    <p style={{ fontSize: 26 * escala, fontWeight: 600, margin: 0, width: "84%", textAlign: "center" }}>
      {contexto || "Ao flutuar, o peso da água deslocada é igual ao peso do navio."}
    </p>
  </AbsoluteFill>;
};
