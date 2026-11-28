// Tipos compartilhados. Nada aqui é específico de canal: cores, fontes e textos
// chegam por props, montadas pelo motor a partir do perfil + timeline.

export type Tema = {
  cor_primaria: string;
  cor_secundaria: string;
  cor_fundo: string;
  cor_texto: string;
  fonte_titulo: string;
  fonte_texto: string;
  // "neon" = cortes secos, caixas sólidas; "sobrio" = fades lentos, linhas finas
  estilo: "neon" | "sobrio" | string;
};

export type MidiaRef = {
  // nome do arquivo dentro do --public-dir que o motor prepara para cada segmento
  arquivo: string;
};

export type BaseProps = {
  largura: number;
  altura: number;
  fps: number;
  duracao_s: number;
  tema: Tema;
};

export type ComparacaoProps = BaseProps & {
  esquerda: MidiaRef;
  direita: MidiaRef;
  rotulos: [string, string];
  titulo?: string;
};

export type CartaoProps = BaseProps & {
  // linha grande (ex.: data) e linha de apoio (ex.: título do evento)
  principal: string;
  apoio?: string;
  sobrescrito?: string;
  fundo?: MidiaRef;
};

export const temaPadrao: Tema = {
  cor_primaria: "#ffffff",
  cor_secundaria: "#888888",
  cor_fundo: "#000000",
  cor_texto: "#ffffff",
  fonte_titulo: "Arial",
  fonte_texto: "Arial",
  estilo: "sobrio",
};
