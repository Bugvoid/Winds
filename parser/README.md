# Parser

Transforma o texto de um boletim diário de proventos da B3 no contrato de dados da seção
6 do plano (`config/schema/dia.schema.json`).

```python
from parser import Metadados, interpretar

dia = interpretar(texto, Metadados(id_noticia=3556774, data_hora="2026-11-16 08:43:01",
                                   manchete='PROVENTOS DOS EMISSORES DEPOSITADOS NA FORMA "EX": 16/11/2026'))
dia.para_dict()      # JSON de data/dias/AAAA-MM-DD.json
dia.diagnostico      # contagens para o data/saude.json (T4)
```

- `texto` é o conteúdo de `<pre id="conteudoDetalhe">`, já com as entidades HTML
  decodificadas (trabalho do coletor). Aceita LF ou CRLF.
- A data ex vem da manchete na primeira linha do texto ou, se ela faltar, de
  `Metadados.manchete`. Sem nenhuma das duas, levanta `MancheteInvalida`.
- Campos cortados pelas colunas fixas da seção 3.3. Valores ficam como texto decimal com
  ponto, com as mesmas casas do boletim, sem passar por `float` (RN07).
- Linha fora dos seis tipos da seção 3.3 é contada e marca o dia como
  `layout_inesperado` (RN22), mas o resto do boletim continua sendo lido. Quem decide
  falhar a execução é o pipeline (T4).
- Observação ilegível (data ou número que não confere) vira nulo e vai para
  `diagnostico.valores_ilegiveis`. Chave de observação nova vai para
  `diagnostico.chaves_desconhecidas` e continua em `observacoes_originais`.
- PROVENTO e ESPEC fora das tabelas da seção 5.2 viram `DESCONHECIDO` e `OUTRO` e são
  contados em `diagnostico` (RN29), sem derrubar o dia.

Testes: `tests/test_parser.py` (casos sintéticos) e `tests/test_parser_fixtures.py` (os
21 boletins reais de `fixtures/`).
