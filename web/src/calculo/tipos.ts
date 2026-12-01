/** Tipos do motor de cálculo, espelhando o contrato de dados (seção 6 do plano). */

export type Tipo =
  | 'DIVIDENDO'
  | 'JCP'
  | 'RENDIMENTO'
  | 'AMORTIZACAO'
  | 'RESTITUICAO_CAPITAL'
  | 'RESGATE'
  | 'DESDOBRAMENTO'
  | 'GRUPAMENTO'
  | 'SUBSCRICAO'
  | 'DESCONHECIDO'

export type Natureza = 'RENDA' | 'DEVOLUCAO_CAPITAL' | 'EVENTO_CORPORATIVO' | 'DESCONHECIDA'

export type Classe = 'ACAO' | 'FUNDO' | 'BDR' | 'OUTRO'

/** Data ISO 8601 (`aaaa-mm-dd`). */
export type DataISO = string

/** Texto decimal com ponto, como no contrato (`"0.64925032331"`). */
export type TextoDecimal = string

/** Os campos de um provento do contrato que o cálculo usa. */
export interface ProventoCalculavel {
  tipo: Tipo
  natureza: Natureza
  valor_por_ativo: TextoDecimal | null
  previsao_pagamento: DataISO | null
}

/** Uma linha de `config/aliquotas.json`. */
export interface LinhaAliquota {
  tipo: Tipo
  vigente_de: DataISO
  vigente_ate: DataISO | null
  aliquota: TextoDecimal
}

export interface EntradaCalculo {
  provento: ProventoCalculavel
  /** Não muda o cálculo na v1: BDRs são tratados como reais (RN10). */
  classe: Classe
  /** Inteiro maior ou igual a zero (RN14). */
  quantidade: number
  aliquotas: readonly LinhaAliquota[]
  /** Data ex do boletim, usada para a alíquota quando falta a previsão de pagamento (RN08). */
  dataEx: DataISO
}

export type Total = 'RENDA' | 'DEVOLUCAO_CAPITAL' | 'NENHUM'

export type Aviso =
  /** Renda ou devolução de capital sem `VLR PROV` legível (RN22). */
  | 'SEM_VALOR'
  /** Renda sem alíquota vigente na tabela para a data. */
  | 'SEM_ALIQUOTA'
  /** Dividendo com bruto acima de R$ 50 mil: pode haver retenção de 10% (RN09). */
  | 'DIVIDENDO_ACIMA_50_MIL'
  /** Rendimento tratado como isento, mas alguns fundos têm imposto (RN26). */
  | 'RENDIMENTO_PODE_TER_IMPOSTO'

export interface ResultadoCalculo {
  /** Se houve cálculo. Eventos corporativos, tipos desconhecidos e linhas sem valor não calculam. */
  calculado: boolean
  /** Valores em reais, com duas casas, como texto decimal. Nulos quando não houve cálculo. */
  bruto: TextoDecimal | null
  /** Nulo também em devolução de capital, que não tem imposto calculado. */
  imposto: TextoDecimal | null
  liquido: TextoDecimal | null
  /** Alíquota aplicada (renda) ou nulo. */
  aliquota: TextoDecimal | null
  /** Em qual total a linha entra. Quantidade zero fica fora dos totais (RN14). */
  total: Total
  avisos: Aviso[]
}

export interface Totais {
  renda: { bruto: TextoDecimal; imposto: TextoDecimal; liquido: TextoDecimal; linhas: number }
  devolucaoCapital: { valor: TextoDecimal; linhas: number }
}
