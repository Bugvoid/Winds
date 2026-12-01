"""Parser sobre os boletins reais da B3 em parser/fixtures/ (critério de pronto da T3)."""

import json
from decimal import Decimal
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from parser import Metadados, interpretar

RAIZ = Path(__file__).resolve().parent.parent
FIXTURES = RAIZ / "parser" / "fixtures"
BOLETINS = sorted((FIXTURES / "boletins").glob("Proventos-*.txt"))
LISTAGEM = {
    item["NwsMsg"]["id"]: item["NwsMsg"]
    for item in json.loads(
        (FIXTURES / "listagem-2026-10-17_2026-11-16.json").read_text(encoding="utf-8")
    )
}
SCHEMA = json.loads((RAIZ / "config" / "schema" / "dia.schema.json").read_text(encoding="utf-8"))
VALIDADOR = Draft202012Validator(SCHEMA)


def interpretar_fixture(arquivo: Path):
    noticia = LISTAGEM[int(arquivo.stem.rsplit("-", 1)[1])]
    meta = Metadados(noticia["id"], noticia["dateTime"], noticia["headline"])
    return interpretar(arquivo.read_text(encoding="utf-8"), meta)


def contar_linhas_de_provento(texto: str) -> int:
    return sum(
        1
        for linha in texto.split("\n")
        if linha[33:49].strip()
        and linha[33:49].strip() != "PROVENTO"
        and not linha.startswith("PROVENTOS DOS EMISSORES")
    )


def test_schema_e_valido():
    Draft202012Validator.check_schema(SCHEMA)


@pytest.mark.parametrize("arquivo", BOLETINS, ids=lambda p: p.name)
def test_boletim_real_sem_linhas_fora_do_padrao(arquivo):
    dia = interpretar_fixture(arquivo)
    assert dia.diagnostico.linhas_fora_do_padrao == []
    assert dia.boletim.situacao == "interpretado"
    assert dia.diagnostico.valores_ilegiveis == []
    assert dia.diagnostico.chaves_desconhecidas == {}
    assert dia.diagnostico.tipos_desconhecidos == {}

    texto = arquivo.read_text(encoding="utf-8")
    assert len(dia.proventos) == contar_linhas_de_provento(texto)

    chaves = [p.chave for p in dia.proventos]
    assert len(chaves) == len(set(chaves))

    for p in dia.proventos:
        if p.valor_por_ativo is not None:
            assert Decimal(p.valor_por_ativo) >= 0
        if p.natureza in {"RENDA", "DEVOLUCAO_CAPITAL"}:
            assert p.valor_por_ativo is not None, p.chave

    publicado = dia.para_dict()
    VALIDADOR.validate(publicado)
    assert json.loads(json.dumps(publicado, ensure_ascii=False)) == publicado


def test_especies_desconhecidas_nos_boletins_reais():
    """Toda ESPEC dos boletins reais está na tabela, inclusive `BDR` (INBR99, 19/10/2026)."""
    desconhecidas: dict[str, int] = {}
    for arquivo in BOLETINS:
        for espec, n in interpretar_fixture(arquivo).diagnostico.especies_desconhecidas.items():
            desconhecidas[espec] = desconhecidas.get(espec, 0) + n
    assert desconhecidas == {}


def test_total_de_proventos_do_periodo():
    assert sum(len(interpretar_fixture(a).proventos) for a in BOLETINS) == 1145


def test_boletins_duplicados_de_03_11_dao_o_mesmo_resultado():
    a, b = (
        interpretar_fixture(FIXTURES / "boletins" / f"Proventos-2026-11-03-{i}.txt")
        for i in (3539164, 3539165)
    )
    assert a.para_dict()["empresas"] == b.para_dict()["empresas"]
