import React from "react";
import { CalculateMetadataFunction, Composition } from "remotion";
import { Comparacao } from "./Comparacao";
import { Cartao } from "./Cartao";
import { DiagramaEmpuxo, EmpuxoProps } from "./DiagramaEmpuxo";
import { Habilidade, HabilidadeProps } from "./Habilidade";
import { IlustracaoNarrada, IlustracaoNarradaProps } from "./IlustracaoNarrada";
import { BaseProps, CartaoProps, ComparacaoProps, temaPadrao } from "./tema";

// Duração, tamanho e fps vêm das props (o motor passa via --props),
// então o mesmo template serve para 16:9, 9:16 e qualquer duração.
function meta<T extends BaseProps>(): CalculateMetadataFunction<T> {
  return ({ props }) => ({
    durationInFrames: Math.max(1, Math.round(props.duracao_s * props.fps)),
    width: props.largura,
    height: props.altura,
    fps: props.fps,
  });
}

const base: BaseProps = { largura: 1920, altura: 1080, fps: 30, duracao_s: 5, tema: temaPadrao };

const CartaoData: React.FC<CartaoProps> = (p) => <Cartao {...p} variante="data" />;
const CartaoTitulo: React.FC<CartaoProps> = (p) => <Cartao {...p} variante="titulo" />;

export const Root: React.FC = () => (
  <>
    <Composition id="IlustracaoNarrada" component={IlustracaoNarrada}
      calculateMetadata={meta<IlustracaoNarradaProps>()} defaultProps={{...base, cenas: []}}
      durationInFrames={150} fps={30} width={1920} height={1080} />
    <Composition id="DiagramaEmpuxo" component={DiagramaEmpuxo}
      calculateMetadata={meta<EmpuxoProps>()}
      defaultProps={{...base, titulo:"Por que o navio flutua?", empuxo:"Empuxo", peso:"Peso"}}
      durationInFrames={150} fps={30} width={1920} height={1080} />
    <Composition id="Habilidade" component={Habilidade} calculateMetadata={meta<HabilidadeProps>()}
      defaultProps={{...base, habilidade:"texto_cinetico", texto:"Título de exemplo"}}
      durationInFrames={150} fps={30} width={1920} height={1080} />
    <Composition
      id="Comparacao"
      component={Comparacao}
      calculateMetadata={meta<ComparacaoProps>()}
      defaultProps={{
        ...base,
        esquerda: { arquivo: "a.mp4" },
        direita: { arquivo: "b.mp4" },
        rotulos: ["Fonte A", "Fonte B"] as [string, string],
      }}
      durationInFrames={150}
      fps={30}
      width={1920}
      height={1080}
    />
    <Composition
      id="CartaoData"
      component={CartaoData}
      calculateMetadata={meta<CartaoProps>()}
      defaultProps={{ ...base, principal: "Data" } as CartaoProps}
      durationInFrames={150}
      fps={30}
      width={1920}
      height={1080}
    />
    <Composition
      id="CartaoTitulo"
      component={CartaoTitulo}
      calculateMetadata={meta<CartaoProps>()}
      defaultProps={{ ...base, principal: "Título" } as CartaoProps}
      durationInFrames={150}
      fps={30}
      width={1920}
      height={1080}
    />
  </>
);
