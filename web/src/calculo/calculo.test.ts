import { describe, expect, it } from 'vitest'
import tabelaAliquotas from '../../../config/aliquotas.json'
import {
  calcularProvento,
  escolherAliquota,
  somarTotais,
  type EntradaCalculo,
  type LinhaAliquota,
  type ProventoCalculavel,
} from './index'

const aliquotas = tabelaAliquotas as LinhaAliquota[]

function provento(parcial: Partial<ProventoCalculavel>): ProventoCalculavel {
  return {
    tipo: 'DIVIDENDO',
    natureza: 'RENDA',
    valor_por_ativo: '1',
    previsao_pagamento: '2026-11-30',
    ...parcial,
  }
}

function entrada(parcial: Partial<EntradaCalculo>): EntradaCalculo {
  return {
    provento: provento({}),
    classe: 'ACAO',
    quantidade: 50,
    aliquotas,
    dataEx: '2026-11-16',
    ...parcial,
  }
}

describe('calcularProvento', () => {
  it('dividendo de 0,64925032331 com 50 dá 32,46 bruto e líquido', () => {
    const r = calcularProvento(
      entrada({ provento: provento({ valor_por_ativo: '0.64925032331' }) }),
    )
    expect(r).toMatchObject({
      calculado: true,
      bruto: '32.46',
      imposto: '0.00',
      liquido: '32.46',
      total: 'RENDA',
      avisos: [],
    })
  })

  it('JCP de 0,20 com 50 e pagamento em 2026 dá 10,00 bruto, 1,75 de imposto e 8,25 líquido', () => {
    const r = calcularProvento(
      entrada({
        provento: provento({ tipo: 'JCP', valor_por_ativo: '0.20', previsao_pagamento: '2026-03-10' }),
      }),
    )
    expect(r).toMatchObject({
      bruto: '10.00',
      imposto: '1.75',
      liquido: '8.25',
      aliquota: '0.175',
      total: 'RENDA',
    })
  })

  it('o mesmo JCP com pagamento em 2025 dá 8,50 líquido', () => {
    const r = calcularProvento(
      entrada({
        provento: provento({ tipo: 'JCP', valor_por_ativo: '0.20', previsao_pagamento: '2025-12-31' }),
      }),
    )
    expect(r).toMatchObject({ bruto: '10.00', imposto: '1.50', liquido: '8.50', aliquota: '0.15' })
  })

  it('JCP sem previsão de pagamento usa a data ex para escolher a alíquota', () => {
    const base = { tipo: 'JCP' as const, valor_por_ativo: '0.20', previsao_pagamento: null }
    const em2025 = calcularProvento(entrada({ provento: provento(base), dataEx: '2025-12-15' }))
    const em2026 = calcularProvento(entrada({ provento: provento(base), dataEx: '2026-01-02' }))
    expect(em2025.liquido).toBe('8.50')
    expect(em2026.liquido).toBe('8.25')
  })

  it('rendimento não tem imposto e avisa que pode haver exceções', () => {
    const r = calcularProvento(
      entrada({
        classe: 'FUNDO',
        provento: provento({ tipo: 'RENDIMENTO', valor_por_ativo: '1.1' }),
      }),
    )
    expect(r).toMatchObject({ bruto: '55.00', imposto: '0.00', liquido: '55.00', total: 'RENDA' })
    expect(r.avisos).toContain('RENDIMENTO_PODE_TER_IMPOSTO')
  })

  it.each(['AMORTIZACAO', 'RESTITUICAO_CAPITAL'] as const)(
    '%s calcula o valor e entra só no total de devolução de capital',
    (tipo) => {
      const r = calcularProvento(
        entrada({ provento: provento({ tipo, natureza: 'DEVOLUCAO_CAPITAL', valor_por_ativo: '2.5' }) }),
      )
      expect(r).toMatchObject({
        calculado: true,
        bruto: '125.00',
        imposto: null,
        liquido: '125.00',
        aliquota: null,
        total: 'DEVOLUCAO_CAPITAL',
      })
    },
  )

  it('desdobramento não calcula', () => {
    const r = calcularProvento(
      entrada({
        provento: provento({ tipo: 'DESDOBRAMENTO', natureza: 'EVENTO_CORPORATIVO', valor_por_ativo: null }),
      }),
    )
    expect(r).toMatchObject({ calculado: false, bruto: null, liquido: null, total: 'NENHUM' })
  })

  it('tipo desconhecido não calcula, mesmo com valor', () => {
    const r = calcularProvento(
      entrada({
        provento: provento({ tipo: 'DESCONHECIDO', natureza: 'DESCONHECIDA', valor_por_ativo: '1' }),
      }),
    )
    expect(r).toMatchObject({ calculado: false, bruto: null, total: 'NENHUM' })
  })

  it('provento de renda sem valor não calcula e avisa', () => {
    const r = calcularProvento(entrada({ provento: provento({ valor_por_ativo: null }) }))
    expect(r).toMatchObject({ calculado: false, bruto: null, total: 'NENHUM' })
    expect(r.avisos).toContain('SEM_VALOR')
  })

  it('devolução de capital sem valor não calcula e avisa', () => {
    const r = calcularProvento(
      entrada({
        provento: provento({ tipo: 'AMORTIZACAO', natureza: 'DEVOLUCAO_CAPITAL', valor_por_ativo: null }),
      }),
    )
    expect(r).toMatchObject({ calculado: false, total: 'NENHUM' })
    expect(r.avisos).toContain('SEM_VALOR')
  })

  it('BDR calcula e entra nos totais como qualquer ativo', () => {
    const r = calcularProvento(
      entrada({ classe: 'BDR', provento: provento({ valor_por_ativo: '0.1234' }) }),
    )
    expect(r).toMatchObject({ calculado: true, bruto: '6.17', liquido: '6.17', total: 'RENDA' })
  })

  it('quantidade zero dá zero e fica fora dos totais', () => {
    const r = calcularProvento(
      entrada({ quantidade: 0, provento: provento({ tipo: 'JCP', valor_por_ativo: '0.20' }) }),
    )
    expect(r).toMatchObject({
      calculado: true,
      bruto: '0.00',
      imposto: '0.00',
      liquido: '0.00',
      total: 'NENHUM',
    })
  })

  it('dividendo acima de R$ 50 mil gera aviso', () => {
    const acima = calcularProvento(
      entrada({ quantidade: 100001, provento: provento({ valor_por_ativo: '0.5' }) }),
    )
    const exato = calcularProvento(
      entrada({ quantidade: 100000, provento: provento({ valor_por_ativo: '0.5' }) }),
    )
    expect(acima.avisos).toContain('DIVIDENDO_ACIMA_50_MIL')
    expect(exato.avisos).not.toContain('DIVIDENDO_ACIMA_50_MIL')
  })

  it('valor com 11 casas não perde precisão', () => {
    // A 11ª casa decimal sozinha decide o centavo: 0.00000000005 × 100.000.000 = 0.005 -> 0.01.
    const r = calcularProvento(
      entrada({ quantidade: 100_000_000, provento: provento({ valor_por_ativo: '0.00000000005' }) }),
    )
    expect(r.bruto).toBe('0.01')

    const grande = calcularProvento(
      entrada({ quantidade: 123_456_789, provento: provento({ valor_por_ativo: '1.23456789012' }) }),
    )
    // 1.23456789012 × 123456789 = 152415787.51672002468 (exato), arredondado para 152415787.52
    expect(grande.bruto).toBe('152415787.52')
  })

  it('arredonda meio para cima nos centavos', () => {
    const r = calcularProvento(entrada({ quantidade: 1, provento: provento({ valor_por_ativo: '0.125' }) }))
    expect(r.bruto).toBe('0.13')
  })

  it('líquido é sempre bruto menos imposto já arredondados', () => {
    // Em ponto flutuante 1.005 vira 1.00499999..., que arredondaria para 1.00.
    // bruto exato 1.005 -> 1.01; imposto exato 0.175875 -> 0.18; líquido 0.83
    const r = calcularProvento(
      entrada({ quantidade: 1, provento: provento({ tipo: 'JCP', valor_por_ativo: '1.005' }) }),
    )
    expect(r).toMatchObject({ bruto: '1.01', imposto: '0.18', liquido: '0.83' })
  })

  it('renda sem alíquota vigente na tabela não calcula e avisa', () => {
    const r = calcularProvento(
      entrada({
        aliquotas: [],
        provento: provento({ tipo: 'JCP', valor_por_ativo: '0.2' }),
      }),
    )
    expect(r).toMatchObject({ calculado: false, total: 'NENHUM' })
    expect(r.avisos).toContain('SEM_ALIQUOTA')
  })

  it('valor por ativo ilegível não calcula e avisa', () => {
    const r = calcularProvento(entrada({ provento: provento({ valor_por_ativo: '0,64' }) }))
    expect(r).toMatchObject({ calculado: false, total: 'NENHUM' })
    expect(r.avisos).toContain('SEM_VALOR')
  })

  it.each([-1, 1.5, Number.NaN])('rejeita quantidade inválida (%s)', (quantidade) => {
    expect(() => calcularProvento(entrada({ quantidade }))).toThrow(/quantidade/)
  })
})

describe('escolherAliquota', () => {
  it('respeita os limites de vigência', () => {
    expect(escolherAliquota(aliquotas, 'JCP', '2025-12-31')?.toString()).toBe('0.15')
    expect(escolherAliquota(aliquotas, 'JCP', '2026-01-01')?.toString()).toBe('0.175')
    expect(escolherAliquota(aliquotas, 'JCP', '1995-12-31')).toBeNull()
    expect(escolherAliquota(aliquotas, 'DESCONHECIDO', '2026-01-01')).toBeNull()
  })
})

describe('somarTotais', () => {
  it('soma as linhas já arredondadas, separando renda de devolução de capital', () => {
    const linhas = [
      // 3 × 0.005 = 0.015 -> 0.02 por linha; somar arredondadas dá 0.04, não 0.03
      calcularProvento(entrada({ quantidade: 3, provento: provento({ valor_por_ativo: '0.005' }) })),
      calcularProvento(entrada({ quantidade: 3, provento: provento({ valor_por_ativo: '0.005' }) })),
      calcularProvento(entrada({ provento: provento({ tipo: 'JCP', valor_por_ativo: '0.20' }) })),
      calcularProvento(
        entrada({ provento: provento({ tipo: 'AMORTIZACAO', natureza: 'DEVOLUCAO_CAPITAL', valor_por_ativo: '1' }) }),
      ),
      calcularProvento(entrada({ quantidade: 0, provento: provento({ valor_por_ativo: '9' }) })),
      calcularProvento(entrada({ provento: provento({ valor_por_ativo: null }) })),
    ]
    expect(somarTotais(linhas)).toEqual({
      renda: { bruto: '10.04', imposto: '1.75', liquido: '8.29', linhas: 3 },
      devolucaoCapital: { valor: '50.00', linhas: 1 },
    })
  })

  it('lista vazia dá zero', () => {
    expect(somarTotais([])).toEqual({
      renda: { bruto: '0.00', imposto: '0.00', liquido: '0.00', linhas: 0 },
      devolucaoCapital: { valor: '0.00', linhas: 0 },
    })
  })
})
