# calculo

Motor de cálculo puro, sem UI (tarefa T5 do plano). Implementa RN05 a RN10, RN14, RN26 e RN27.

```ts
import { calcularProvento, somarTotais } from './calculo'

const r = calcularProvento({ provento, classe, quantidade: 50, aliquotas, dataEx: '2026-11-16' })
// r: { calculado, bruto, imposto, liquido, aliquota, total, avisos }
const totais = somarTotais(resultados)
// totais: { renda: { bruto, imposto, liquido, linhas }, devolucaoCapital: { valor, linhas } }
```

- Entrada: o provento como no contrato de dados (`tipo`, `natureza`, `valor_por_ativo`,
  `previsao_pagamento`), a classe do ativo, a quantidade, a tabela de `config/aliquotas.json`
  e a data ex do boletim.
- Valores monetários saem como texto decimal com duas casas (`"32.46"`), em reais.
- Decimal exato com `decimal.js`. Bruto e imposto são arredondados para centavos, meio para
  cima, sobre o valor exato; o líquido é bruto menos imposto já arredondados, para a linha
  sempre fechar. Os totais somam as linhas arredondadas.
- Só calculam as naturezas `RENDA` e `DEVOLUCAO_CAPITAL`. Devolução de capital não tem
  imposto (`imposto: null`) e vai para um total separado.
- A alíquota é escolhida pela previsão de pagamento e, se faltar, pela data ex.
- Quantidade zero calcula zero e fica fora dos totais (`total: 'NENHUM'`). Quantidade
  negativa ou fracionária lança `RangeError`.
- O motor nunca chuta: sem `valor_por_ativo` legível, ou sem alíquota vigente para uma renda,
  a linha não calcula e recebe o aviso `SEM_VALOR` ou `SEM_ALIQUOTA`.
- Avisos para a tela: `DIVIDENDO_ACIMA_50_MIL` (RN09) e `RENDIMENTO_PODE_TER_IMPOSTO` (RN26).
