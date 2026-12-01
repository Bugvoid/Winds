"""Parser do boletim de proventos (T3), com boletins sintéticos montados pela seção 3."""

from datetime import date, datetime

import pytest

from parser import MancheteInvalida, Metadados, decimal_da_b3, interpretar
from parser.interpretador import BRASILIA

MANCHETE = 'PROVENTOS DOS EMISSORES DEPOSITADOS NA FORMA "EX": 16/11/2026'
CABECALHO = "    ISIN     COD NEG      ESPEC  PROVENTO        OBSERVACAO"
META = Metadados(id_noticia=3556774, data_hora="2026-11-16 08:43:01", manchete=MANCHETE)
GERADO = datetime(2026, 11, 16, 9, 1, 12, tzinfo=BRASILIA)


def linha(isin="", ticker="", espec="", provento="", obs=""):
    return f"{isin:<12} {ticker:<13}{espec:<7}{provento:<16}{obs}".rstrip()


def obs(texto):
    return linha(obs=texto)


def boletim(*blocos):
    linhas = [MANCHETE, " "]
    for empresa, corpo in blocos:
        linhas += [f"EMPRESA: {empresa}", " ", CABECALHO, *corpo, " "]
    return "\n".join(linhas) + "\n"


def ler(texto):
    return interpretar(texto, META, gerado_em=GERADO)


CURY = boletim(
    (
        "CURY S/A - (NM)",
        [
            "BRCURYACNOR3 CURY3        ON     DIVIDENDO       APROVADO: 09/11/2026",
            "                                                 VLR PROV: 0,64925032331        ",
            "                                                 PREV PAG: 30/11/2026",
            "                                                 EXERCICIO DE 2026",
        ],
    )
)


def test_exemplo_cury3_gera_o_contrato_da_secao_6():
    dia = ler(CURY)
    assert dia.para_dict() == {
        "data_ex": "2026-11-16",
        "gerado_em": "2026-11-16T09:01:12-03:00",
        "boletim": {
            "id_noticia": 3556774,
            "publicado_em": "2026-11-16T08:43:01-03:00",
            "manchete": MANCHETE,
            "url_fonte": "https://sistemasweb.b3.com.br/PlantaoNoticias/Noticias/Detail"
            "?idNoticia=3556774&agencia=18&dataNoticia=2026-11-16%2008%3A43%3A01",
            "situacao": "interpretado",
            "linhas_fora_do_padrao": 0,
        },
        "empresas": [
            {
                "nome_pregao": "CURY S/A",
                "segmento": "NM",
                "ativos": [
                    {
                        "isin": "BRCURYACNOR3",
                        "ticker": "CURY3",
                        "especie_original": "ON",
                        "classe": "ACAO",
                        "proventos": [
                            {
                                "chave": "2026-11-16|BRCURYACNOR3|DIVIDENDO|2026-11-09"
                                "|2026-11-30|0.64925032331|1",
                                "tipo_original": "DIVIDENDO",
                                "tipo": "DIVIDENDO",
                                "natureza": "RENDA",
                                "valor_por_ativo": "0.64925032331",
                                "data_aprovacao": "2026-11-09",
                                "previsao_pagamento": "2026-11-30",
                                "exercicio": 2026,
                                "detalhes": {},
                                "observacoes_originais": [
                                    "APROVADO: 09/11/2026",
                                    "VLR PROV: 0,64925032331",
                                    "PREV PAG: 30/11/2026",
                                    "EXERCICIO DE 2026",
                                ],
                            }
                        ],
                    }
                ],
            }
        ],
    }
    assert dia.data_ex == date(2026, 11, 16)


def parcela(pagamento, primeira=False):
    inicio = (
        linha("BRDEXPACNOR1", "DEXP3", "ON", "DIVIDENDO", "APROVADO: 28/10/2026")
        if primeira
        else linha(provento="DIVIDENDO", obs="APROVADO: 28/10/2026")
    )
    return [
        inicio,
        obs("VLR PROV: 0,16707696000"),
        obs(f"PREV PAG: {pagamento}"),
        obs("EXERCICIO DE 2026"),
    ]


def test_tres_parcelas_iguais_mudando_so_a_previsao_de_pagamento():
    corpo = parcela("22/01/2027", True) + parcela("26/11/2026") + parcela("23/12/2026")
    dia = ler(boletim(("DEXXOS PAR - (N1)", corpo)))
    (ativo,) = dia.empresas[0].ativos
    assert ativo.ticker == "DEXP3"
    assert [p.previsao_pagamento for p in ativo.proventos] == [
        "2027-01-22",
        "2026-11-26",
        "2026-12-23",
    ]
    assert {p.valor_por_ativo for p in ativo.proventos} == {"0.16707696000"}
    assert len({p.chave for p in ativo.proventos}) == 3
    assert dia.empresas[0].segmento == "N1"


def test_parcelas_totalmente_identicas_sao_numeradas_e_nao_deduplicadas():
    corpo = parcela("26/11/2026", True) + parcela("26/11/2026")
    dia = ler(boletim(("DEXXOS PAR - (N1)", corpo)))
    chaves = [p.chave for p in dia.proventos]
    assert [c.rsplit("|", 1)[1] for c in chaves] == ["1", "2"]
    assert chaves[0].rsplit("|", 1)[0] == chaves[1].rsplit("|", 1)[0]


def test_provento_sem_previsao_de_pagamento():
    corpo = [
        linha("BRCASNACNOR6", "CASN3", "ON", "JRS CAP PROPRIO", "APROVADO: 10/11/2026"),
        obs("VLR PROV: 0,05500000000        "),
        obs("EXERCICIO DE 2026"),
    ]
    (provento,) = ler(boletim(("CASAN", corpo))).proventos
    assert provento.tipo == "JCP"
    assert provento.natureza == "RENDA"
    assert provento.previsao_pagamento is None
    assert provento.chave == "2026-11-16|BRCASNACNOR6|JRS CAP PROPRIO|2026-11-10||0.05500000000|1"


def test_empresa_sem_segmento():
    dia = ler(boletim(("CASAN", [linha("BRCASNACNOR6", "CASN3", "ON", "DIVIDENDO")])))
    assert (dia.empresas[0].nome_pregao, dia.empresas[0].segmento) == ("CASAN", None)


@pytest.mark.parametrize("ticker", ["LTLA3B", "AREAETF11"])
def test_ticker_com_mais_de_cinco_caracteres(ticker):
    corpo = [
        linha("BRLTLAACNOR9", ticker, "ON", "REST CAP DIN", "APROVADO: 27/10/2026"),
        obs("VLR PROV: 0,08299903700"),
    ]
    dia = ler(boletim(("LUPATECH - (NM)", corpo)))
    (ativo,) = dia.empresas[0].ativos
    assert ativo.ticker == ticker
    assert ativo.proventos[0].tipo == "RESTITUICAO_CAPITAL"
    assert ativo.proventos[0].natureza == "DEVOLUCAO_CAPITAL"


def test_isin_em_branco_herda_o_da_linha_anterior():
    corpo = [
        linha("BRINRDCTF002", "INRD11", "CI", "RENDIMENTO", "APROVADO: 16/10/2026"),
        obs("VLR PROV: 5,64000000000"),
        linha("", "INRD11", "CI", "RESG TOTAL RV", "APROVADO: 16/10/2026"),
        obs("PERCENT:  100,00000000000      "),
        obs("VLR RESG: 6,77288560000        "),
    ]
    dia = ler(boletim(("FII INTER RD", corpo)))
    assert dia.boletim.linhas_fora_do_padrao == 0
    (ativo,) = dia.empresas[0].ativos
    rendimento, resgate = ativo.proventos
    assert resgate.chave.split("|")[1] == "BRINRDCTF002"
    assert resgate.tipo == "RESGATE"
    assert resgate.natureza == "EVENTO_CORPORATIVO"
    assert resgate.valor_por_ativo is None
    assert resgate.detalhes == {"percentual": "100.00000000000", "valor_resgate": "6.77288560000"}


def test_isin_em_branco_com_outro_ticker_abre_ativo_com_isin_herdado():
    corpo = [
        linha("BRINRDCTF002", "INRD11", "CI", "RENDIMENTO"),
        linha("", "INRD12", "CI", "RENDIMENTO"),
    ]
    ativos = ler(boletim(("FII INTER RD", corpo))).empresas[0].ativos
    assert [(a.isin, a.ticker) for a in ativos] == [
        ("BRINRDCTF002", "INRD11"),
        ("BRINRDCTF002", "INRD12"),
    ]


def test_provento_adicional_herda_isin_e_ticker():
    corpo = [
        linha("BRINRDCTF002", "INRD11", "CI", "RENDIMENTO", "APROVADO: 16/10/2026"),
        linha(provento="AMORTIZACAO RF", obs="APROVADO: 16/10/2026"),
        obs("VLR PROV: 0,16000000000"),
    ]
    dia = ler(boletim(("FII INTER RD", corpo)))
    (ativo,) = dia.empresas[0].ativos
    assert [p.tipo for p in ativo.proventos] == ["RENDIMENTO", "AMORTIZACAO"]
    assert ativo.proventos[1].valor_por_ativo == "0.16000000000"


def test_desdobramento_grupamento_e_subscricao_sem_valor():
    corpo = [
        linha("BRSEQLACNOR2", "SEQL3", "ON", "GRUPAMENTO", "APROVADO: 30/10/2026"),
        obs("FATOR:    0,00666666667        "),
        obs("INCIDENTE:BRSEQLACNOR2"),
        linha("BRPRNRACNOR4", "PRNR3", "ON", "SUBSCRICAO", "APROVADO: 08/10/2026"),
        obs("PERCENT:  19,29176223000       "),
        obs("INCIDENTE:BRPRNRACNOR4"),
        obs("VLR EMIS: 20,00000000000"),
        linha("BRABCDACNOR1", "ABCD3", "ON", "DESDOBRAMENTO", "APROVADO: 30/10/2026"),
        obs("PERCENT:  100,00000000000"),
        obs("INCIDENTE:BRABCDACNOR1"),
    ]
    grupamento, subscricao, desdobramento = ler(boletim(("VARIAS", corpo))).proventos
    for p in (grupamento, subscricao, desdobramento):
        assert p.valor_por_ativo is None
        assert p.natureza == "EVENTO_CORPORATIVO"
    assert grupamento.detalhes == {"fator": "0.00666666667", "isin_incidente": "BRSEQLACNOR2"}
    assert subscricao.detalhes == {
        "percentual": "19.29176223000",
        "isin_incidente": "BRPRNRACNOR4",
        "valor_emissao": "20.00000000000",
    }
    assert desdobramento.tipo == "DESDOBRAMENTO"
    assert desdobramento.detalhes["percentual"] == "100.00000000000"


def test_chaves_sem_espaco_depois_dos_dois_pontos_e_fora_de_ordem():
    corpo = [
        linha("BRSNFZCTF009", "SNFZ11", "CI", "RENDIMENTO", "FIM.CORRE:13/11/2026"),
        obs("INI.CORRE:13/11/2026"),
        obs("EXERCICIO DE 2026"),
        obs("PREV PAG:25/11/2026"),
        obs("VLR PROV:0,10000000000"),
        obs("APROVADO:    13/11/2026"),
    ]
    (p,) = ler(boletim(("FIAGRO SNFZ", corpo))).proventos
    assert p.valor_por_ativo == "0.10000000000"
    assert p.data_aprovacao == "2026-11-13"
    assert p.previsao_pagamento == "2026-11-25"
    assert p.exercicio == 2026
    assert p.detalhes == {"inicio_correcao": "2026-11-13", "fim_correcao": "2026-11-13"}


def test_tipo_e_especie_desconhecidos():
    corpo = [
        linha("BRXXXXACNOR1", "XXXX3", "ZZZ", "BONIFICACAO", "APROVADO: 10/11/2026"),
        obs("VLR PROV: 1,00000000000"),
        obs("NOVA CHAVE: 123"),
    ]
    dia = ler(boletim(("XXXX", corpo)))
    (ativo,) = dia.empresas[0].ativos
    (p,) = ativo.proventos
    assert ativo.classe == "OUTRO"
    assert ativo.especie_original == "ZZZ"
    assert (p.tipo, p.natureza, p.tipo_original) == ("DESCONHECIDO", "DESCONHECIDA", "BONIFICACAO")
    assert "NOVA CHAVE: 123" in p.observacoes_originais
    assert dia.diagnostico.tipos_desconhecidos == {"BONIFICACAO": 1}
    assert dia.diagnostico.especies_desconhecidas == {"ZZZ": 1}
    assert dia.diagnostico.chaves_desconhecidas == {"NOVA CHAVE": 1}
    # RN29: desconhecido não derruba o dia.
    assert dia.boletim.situacao == "interpretado"


@pytest.mark.parametrize(
    ("espec", "classe"),
    [
        ("ON", "ACAO"),
        ("UNT", "ACAO"),
        ("CI", "FUNDO"),
        ("DRN", "BDR"),
        ("DR1", "BDR"),
        ("DRE", "BDR"),
        ("BDR", "BDR"),
        ("FIDC", "OUTRO"),
        ("F11", "OUTRO"),
        ("REC", "OUTRO"),
    ],
)
def test_classe_pela_especie(espec, classe):
    dia = ler(boletim(("X", [linha("BRXXXXACNOR1", "XXXX3", espec, "DIVIDENDO")])))
    assert dia.empresas[0].ativos[0].classe == classe
    assert dia.diagnostico.especies_desconhecidas == {}


@pytest.mark.parametrize(
    "estranha",
    [
        "BRCURYACNOR3CURY3         ON     DIVIDENDO       APROVADO: 09/11/2026",
        "XX CURY3     CURY3        ON     DIVIDENDO",
        "            CURY3                DIVIDENDO",
        "TOTAL DE PROVENTOS: 3",
        "               SOLTO NO MEIO",
        "BRCURYACNOR3 CURY3        ON     DIVIDENDO       " + "X" * 40,
    ],
)
def test_linha_fora_do_padrao_marca_layout_inesperado(estranha):
    texto = CURY.replace("PREV PAG: 30/11/2026", "PREV PAG: 30/11/2026\n" + estranha)
    dia = ler(texto)
    assert dia.boletim.situacao == "layout_inesperado"
    assert dia.boletim.linhas_fora_do_padrao == 1
    assert dia.diagnostico.linhas_fora_do_padrao[0][1] == estranha
    # O resto do boletim continua interpretado.
    assert dia.proventos[0].valor_por_ativo == "0.64925032331"


def test_linhas_antes_da_primeira_empresa_sao_fora_do_padrao():
    texto = "\n".join([MANCHETE, linha("BRCURYACNOR3", "CURY3", "ON", "DIVIDENDO"), obs("X: 1")])
    dia = ler(texto)
    assert dia.boletim.linhas_fora_do_padrao == 2
    assert dia.boletim.situacao == "layout_inesperado"


def test_boletim_sem_empresas_e_layout_inesperado():
    dia = ler(MANCHETE + "\n \n")
    assert dia.empresas == []
    assert dia.boletim.situacao == "layout_inesperado"


def test_valor_ilegivel_fica_nulo_sem_chutar():
    corpo = [
        linha("BRCURYACNOR3", "CURY3", "ON", "DIVIDENDO", "APROVADO: 31/02/2026"),
        obs("VLR PROV: 0,6492X"),
        obs("EXERCICIO DE 20X6"),
    ]
    dia = ler(boletim(("CURY S/A - (NM)", corpo)))
    (p,) = dia.proventos
    assert (p.valor_por_ativo, p.data_aprovacao, p.exercicio) == (None, None, None)
    assert len(dia.diagnostico.valores_ilegiveis) == 3


def test_manchete_vem_dos_metadados_quando_o_texto_nao_traz():
    texto = CURY.split("\n", 1)[1]
    assert ler(texto).data_ex == date(2026, 11, 16)


def test_sem_manchete_valida_levanta_erro():
    texto = CURY.split("\n", 1)[1]
    with pytest.raises(MancheteInvalida):
        interpretar(texto, Metadados(1, "2026-11-16 08:43:01", "OUTRA COISA"))


def test_aceita_crlf():
    assert ler(CURY.replace("\n", "\r\n")).para_dict() == ler(CURY).para_dict()


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("0,64925032331", "0.64925032331"),
        ("100,00000000000", "100.00000000000"),
        ("1.234,50", "1234.50"),
        ("7", "7"),
        ("0,6492X", None),
        ("", None),
        ("1,2,3", None),
    ],
)
def test_decimal_da_b3(texto, esperado):
    assert decimal_da_b3(texto) == esperado
