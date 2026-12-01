import Decimal from 'decimal.js'
import type {
  Aviso,
  DataISO,
  EntradaCalculo,
  LinhaAliquota,
  ResultadoCalculo,
  Tipo,
  Totais,
} from './tipos'

/** Instância própria do decimal.js, para não depender da configuração global. */
const D = Decimal.clone({ precision: 60, rounding: Decimal.ROUND_HALF_UP })
type Dec = InstanceType<typeof D>

const LIMITE_RETENCAO_DIVIDENDO = new D('50000')
const DECIMAL_VALIDO = /^\d+(\.\d+)?$/

/** Arredonda para centavos, meio para cima (RN07). */
function centavos(valor: Dec): Dec {
  return valor.toDecimalPlaces(2, D.ROUND_HALF_UP)
}

function texto(valor: Dec): string {
  return valor.toFixed(2)
}

function semCalculo(avisos: Aviso[] = []): ResultadoCalculo {
  return { calculado: false, bruto: null, imposto: null, liquido: null, aliquota: null, total: 'NENHUM', avisos }
}

function lerValor(valor: string | null): Dec | null {
  if (valor === null || !DECIMAL_VALIDO.test(valor)) return null
  return new D(valor)
}

/**
 * Alíquota vigente para o tipo na data, ou nulo se a tabela não tiver (RN08).
 * As datas são ISO, então a comparação de texto equivale à de datas.
 */
export function escolherAliquota(
  aliquotas: readonly LinhaAliquota[],
  tipo: Tipo,
  data: DataISO,
): Dec | null {
  const linha = aliquotas.find(
    (a) => a.tipo === tipo && a.vigente_de <= data && (a.vigente_ate === null || data <= a.vigente_ate),
  )
  return linha ? new D(linha.aliquota) : null
}

/**
 * Calcula um provento para uma quantidade (RN05 a RN10, RN14, RN26, RN27).
 *
 * Bruto e imposto são calculados sobre o valor exato e arredondados uma vez cada;
 * o líquido é a diferença dos dois já arredondados, para a tela sempre fechar a conta.
 */
export function calcularProvento(entrada: EntradaCalculo): ResultadoCalculo {
  const { provento, quantidade, aliquotas, dataEx } = entrada
  if (!Number.isSafeInteger(quantidade) || quantidade < 0) {
    throw new RangeError(`quantidade inválida: ${quantidade} (precisa ser inteiro maior ou igual a zero)`)
  }

  const { natureza } = provento
  if (natureza !== 'RENDA' && natureza !== 'DEVOLUCAO_CAPITAL') return semCalculo()

  const valor = lerValor(provento.valor_por_ativo)
  if (valor === null) return semCalculo(['SEM_VALOR'])

  const brutoExato = valor.times(quantidade)
  const bruto = centavos(brutoExato)
  const entraNosTotais = quantidade > 0

  if (natureza === 'DEVOLUCAO_CAPITAL') {
    return {
      calculado: true,
      bruto: texto(bruto),
      imposto: null,
      liquido: texto(bruto),
      aliquota: null,
      total: entraNosTotais ? 'DEVOLUCAO_CAPITAL' : 'NENHUM',
      avisos: [],
    }
  }

  const aliquota = escolherAliquota(aliquotas, provento.tipo, provento.previsao_pagamento ?? dataEx)
  if (aliquota === null) return semCalculo(['SEM_ALIQUOTA'])

  const imposto = centavos(brutoExato.times(aliquota))
  const avisos: Aviso[] = []
  if (provento.tipo === 'DIVIDENDO' && brutoExato.greaterThan(LIMITE_RETENCAO_DIVIDENDO)) {
    avisos.push('DIVIDENDO_ACIMA_50_MIL')
  }
  if (provento.tipo === 'RENDIMENTO') avisos.push('RENDIMENTO_PODE_TER_IMPOSTO')

  return {
    calculado: true,
    bruto: texto(bruto),
    imposto: texto(imposto),
    liquido: texto(bruto.minus(imposto)),
    aliquota: aliquota.toString(),
    total: entraNosTotais ? 'RENDA' : 'NENHUM',
    avisos,
  }
}

/** Soma as linhas já arredondadas, com renda e devolução de capital separadas (RN07, RN16, RN27). */
export function somarTotais(resultados: readonly ResultadoCalculo[]): Totais {
  let rendaBruto = new D(0)
  let rendaImposto = new D(0)
  let rendaLiquido = new D(0)
  let rendaLinhas = 0
  let devolucao = new D(0)
  let devolucaoLinhas = 0

  for (const r of resultados) {
    if (r.total === 'RENDA') {
      rendaBruto = rendaBruto.plus(r.bruto!)
      rendaImposto = rendaImposto.plus(r.imposto!)
      rendaLiquido = rendaLiquido.plus(r.liquido!)
      rendaLinhas++
    } else if (r.total === 'DEVOLUCAO_CAPITAL') {
      devolucao = devolucao.plus(r.bruto!)
      devolucaoLinhas++
    }
  }

  return {
    renda: {
      bruto: texto(rendaBruto),
      imposto: texto(rendaImposto),
      liquido: texto(rendaLiquido),
      linhas: rendaLinhas,
    },
    devolucaoCapital: { valor: texto(devolucao), linhas: devolucaoLinhas },
  }
}
