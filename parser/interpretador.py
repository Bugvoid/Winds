"""Interpretação do boletim diário de proventos da B3 (seção 3 do plano).

O texto vem de `<pre id="conteudoDetalhe">`, já com as entidades HTML decodificadas. É
largura fixa: os campos são cortados por coluna, nunca por expressão de ticker.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from urllib.parse import quote

from parser.modelo import (
    SITUACAO_INTERPRETADO,
    SITUACAO_LAYOUT_INESPERADO,
    Ativo,
    Boletim,
    Dia,
    Diagnostico,
    Empresa,
    Metadados,
    Provento,
)

# O Brasil não tem horário de verão desde 2019. Offset fixo evita depender de tzdata,
# que não vem instalado no Python do Windows.
BRASILIA = timezone(timedelta(hours=-3))

URL_DETALHE = (
    "https://sistemasweb.b3.com.br/PlantaoNoticias/Noticias/Detail"
    "?idNoticia={id}&agencia=18&dataNoticia={data}"
)

LARGURA_MAXIMA = 80

# Colunas da seção 3.3 (fatias Python, fim exclusivo).
COL_ISIN = slice(0, 12)
COL_SEPARADOR = slice(12, 13)
COL_TICKER = slice(13, 26)
COL_ESPEC = slice(26, 33)
COL_PROVENTO = slice(33, 49)
COL_OBSERVACAO = slice(49, None)

RE_MANCHETE = re.compile(
    r'^\s*PROVENTOS DOS EMISSORES DEPOSITADOS NA FORMA "EX":\s*(\d{2})/(\d{2})/(\d{4})\s*$'
)
RE_EMPRESA = re.compile(r"^EMPRESA:\s*(?P<nome>.*?)(?:\s+-\s+\((?P<segmento>[^()]+)\))?\s*$")
RE_CABECALHO = re.compile(r"^\s*ISIN\s+COD NEG\s+ESPEC\s+PROVENTO\s+OBSERVACAO\s*$")
RE_ISIN = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")
RE_EXERCICIO = re.compile(r"^EXERCICIO DE\s*(?P<valor>.*)$")
RE_CHAVE_VALOR = re.compile(r"^(?P<chave>.+?):\s*(?P<valor>.*)$")
RE_DATA = re.compile(r"^(\d{2})/(\d{2})/(\d{4})$")
RE_NUMERO = re.compile(r"^(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d+)?$")
RE_ANO = re.compile(r"^\d{4}$")

# Seção 5.2: PROVENTO do boletim -> (tipo interno, natureza).
TIPOS: dict[str, tuple[str, str]] = {
    "DIVIDENDO": ("DIVIDENDO", "RENDA"),
    "JRS CAP PROPRIO": ("JCP", "RENDA"),
    "RENDIMENTO": ("RENDIMENTO", "RENDA"),
    "AMORTIZACAO RF": ("AMORTIZACAO", "DEVOLUCAO_CAPITAL"),
    "REST CAP DIN": ("RESTITUICAO_CAPITAL", "DEVOLUCAO_CAPITAL"),
    "RESG TOTAL RV": ("RESGATE", "EVENTO_CORPORATIVO"),
    "DESDOBRAMENTO": ("DESDOBRAMENTO", "EVENTO_CORPORATIVO"),
    "GRUPAMENTO": ("GRUPAMENTO", "EVENTO_CORPORATIVO"),
    "SUBSCRICAO": ("SUBSCRICAO", "EVENTO_CORPORATIVO"),
}
TIPO_DESCONHECIDO = ("DESCONHECIDO", "DESCONHECIDA")

# Seção 5.2: ESPEC -> classe. `BDR` entrou por decisão do Luan em 01/12/2026. FIDC, F11
# e REC são conhecidos, mas ficam em OUTRO até confirmação (seção 10). Qualquer outro
# valor também vira OUTRO e é contado (RN29).
CLASSES: dict[str, str] = {
    "ON": "ACAO",
    "PN": "ACAO",
    "PNA": "ACAO",
    "PNC": "ACAO",
    "UNT": "ACAO",
    "CI": "FUNDO",
    "DRN": "BDR",
    "DR1": "BDR",
    "DRE": "BDR",
    "BDR": "BDR",
    "FIDC": "OUTRO",
    "F11": "OUTRO",
    "REC": "OUTRO",
}
CLASSE_DESCONHECIDA = "OUTRO"

# Seção 3.4: chave da OBSERVACAO -> (campo, tipo do valor). Campos que não são do
# provento vão para `detalhes`.
CHAVES: dict[str, tuple[str, str]] = {
    "APROVADO": ("data_aprovacao", "data"),
    "VLR PROV": ("valor_por_ativo", "numero"),
    "PREV PAG": ("previsao_pagamento", "data"),
    "PERCENT": ("percentual", "numero"),
    "FATOR": ("fator", "numero"),
    "VLR EMIS": ("valor_emissao", "numero"),
    "VLR RESG": ("valor_resgate", "numero"),
    "INCIDENTE": ("isin_incidente", "isin"),
    "INI.CORRE": ("inicio_correcao", "data"),
    "FIM.CORRE": ("fim_correcao", "data"),
}
CAMPOS_DO_PROVENTO = {"data_aprovacao", "valor_por_ativo", "previsao_pagamento"}


class MancheteInvalida(ValueError):
    """Nem o texto nem os metadados trazem a manchete do boletim de proventos."""


@dataclass
class _ProventoEmMontagem:
    tipo_original: str
    linha: int
    observacoes: list[tuple[int, str]]


@dataclass
class _AtivoEmMontagem:
    ativo: Ativo
    proventos: list[_ProventoEmMontagem]


def interpretar(
    texto: str,
    metadados: Metadados,
    gerado_em: datetime | None = None,
) -> Dia:
    """Interpreta o texto de um boletim e devolve o dia no contrato da seção 6.

    Nunca chuta valor (RN22): observação ilegível vira nulo, e qualquer linha fora dos
    seis tipos da seção 3.3 marca o dia como `layout_inesperado`, sem interromper a
    leitura do resto.
    """
    linhas = texto.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    manchete, data_ex = _manchete(linhas, metadados)
    diag = Diagnostico()

    empresas: list[tuple[Empresa, list[_AtivoEmMontagem]]] = []
    ativo_atual: _AtivoEmMontagem | None = None
    provento_atual: _ProventoEmMontagem | None = None

    def fora_do_padrao(numero: int, linha: str) -> None:
        diag.linhas_fora_do_padrao.append((numero, linha))

    for numero, linha in enumerate(linhas, start=1):
        if not linha.strip() or RE_MANCHETE.match(linha) or RE_CABECALHO.match(linha):
            continue

        if linha.startswith("EMPRESA:"):
            m = RE_EMPRESA.match(linha)
            if not m or not m["nome"]:
                fora_do_padrao(numero, linha)
                continue
            empresas.append((Empresa(nome_pregao=m["nome"], segmento=m["segmento"]), []))
            ativo_atual = provento_atual = None
            continue

        if len(linha) > LARGURA_MAXIMA or linha[COL_SEPARADOR].strip():
            fora_do_padrao(numero, linha)
            continue

        isin = linha[COL_ISIN].strip()
        ticker = linha[COL_TICKER].strip()
        espec = linha[COL_ESPEC].strip()
        tipo_original = linha[COL_PROVENTO].strip()
        observacao = linha[COL_OBSERVACAO].strip()

        if tipo_original:
            # Tipos 3 e 4: começa um provento, de um ativo novo ou do atual.
            if not empresas:
                fora_do_padrao(numero, linha)
                continue
            if isin or ticker or espec:
                if not (ticker and espec):
                    fora_do_padrao(numero, linha)
                    continue
                if not isin:
                    # ISIN em branco numa linha com provento: herda o da linha anterior.
                    if ativo_atual is None:
                        fora_do_padrao(numero, linha)
                        continue
                    isin = ativo_atual.ativo.isin
                if not RE_ISIN.match(isin):
                    fora_do_padrao(numero, linha)
                    continue
                mesmo_ativo = (
                    ativo_atual is not None
                    and not linha[COL_ISIN].strip()
                    and (ativo_atual.ativo.ticker, ativo_atual.ativo.especie_original)
                    == (ticker, espec)
                )
                if not mesmo_ativo:
                    ativo_atual = _AtivoEmMontagem(_novo_ativo(isin, ticker, espec, diag), [])
                    empresas[-1][1].append(ativo_atual)
            elif ativo_atual is None:
                fora_do_padrao(numero, linha)
                continue
            provento_atual = _ProventoEmMontagem(tipo_original, numero, [])
            ativo_atual.proventos.append(provento_atual)
            if observacao:
                provento_atual.observacoes.append((numero, observacao))
            continue

        if observacao and not (isin or ticker or espec) and provento_atual is not None:
            # Tipo 5: mais uma observação do provento atual.
            provento_atual.observacoes.append((numero, observacao))
            continue

        fora_do_padrao(numero, linha)

    empresas_prontas = _montar(empresas, data_ex, diag)
    fora = len(diag.linhas_fora_do_padrao)
    situacao = (
        SITUACAO_INTERPRETADO if fora == 0 and empresas_prontas else SITUACAO_LAYOUT_INESPERADO
    )
    gerado = (gerado_em or datetime.now(BRASILIA)).astimezone(BRASILIA)
    boletim = Boletim(
        id_noticia=metadados.id_noticia,
        publicado_em=_publicado_em(metadados.data_hora),
        manchete=manchete,
        url_fonte=URL_DETALHE.format(
            id=metadados.id_noticia, data=quote(metadados.data_hora, safe="")
        ),
        situacao=situacao,
        linhas_fora_do_padrao=fora,
    )
    return Dia(
        data_ex=data_ex,
        gerado_em=gerado.isoformat(timespec="seconds"),
        boletim=boletim,
        empresas=empresas_prontas,
        diagnostico=diag,
    )


def _manchete(linhas: list[str], metadados: Metadados) -> tuple[str, date]:
    candidatas = [linha for linha in linhas if linha.strip()][:1]
    if metadados.manchete:
        candidatas.append(metadados.manchete)
    for candidata in candidatas:
        m = RE_MANCHETE.match(candidata)
        if m:
            dia, mes, ano = (int(g) for g in m.groups())
            try:
                return candidata.strip(), date(ano, mes, dia)
            except ValueError:
                continue
    raise MancheteInvalida(f"boletim {metadados.id_noticia} sem manchete de proventos válida")


def _publicado_em(data_hora: str) -> str:
    momento = datetime.strptime(data_hora.strip(), "%Y-%m-%d %H:%M:%S")
    return momento.replace(tzinfo=BRASILIA).isoformat(timespec="seconds")


def _novo_ativo(isin: str, ticker: str, espec: str, diag: Diagnostico) -> Ativo:
    classe = CLASSES.get(espec)
    if classe is None:
        classe = CLASSE_DESCONHECIDA
        diag.especies_desconhecidas[espec] = diag.especies_desconhecidas.get(espec, 0) + 1
    return Ativo(isin=isin, ticker=ticker, especie_original=espec, classe=classe)


def _montar(
    empresas: list[tuple[Empresa, list[_AtivoEmMontagem]]],
    data_ex: date,
    diag: Diagnostico,
) -> list[Empresa]:
    repeticoes: Counter[tuple[str, ...]] = Counter()
    prontas = []
    for empresa, ativos in empresas:
        for em_montagem in ativos:
            ativo = em_montagem.ativo
            for bruto in em_montagem.proventos:
                provento = _provento(bruto, diag)
                base = (
                    data_ex.isoformat(),
                    ativo.isin,
                    provento.tipo_original,
                    provento.data_aprovacao or "",
                    provento.previsao_pagamento or "",
                    provento.valor_por_ativo or "",
                )
                # RN20: parcelas idênticas são numeradas na ordem do boletim.
                repeticoes[base] += 1
                provento.chave = "|".join((*base, str(repeticoes[base])))
                ativo.proventos.append(provento)
            empresa.ativos.append(ativo)
        prontas.append(empresa)
    return prontas


def _provento(bruto: _ProventoEmMontagem, diag: Diagnostico) -> Provento:
    tipo, natureza = TIPOS.get(bruto.tipo_original, TIPO_DESCONHECIDO)
    if bruto.tipo_original not in TIPOS:
        contagem = diag.tipos_desconhecidos
        contagem[bruto.tipo_original] = contagem.get(bruto.tipo_original, 0) + 1

    campos: dict[str, str | None] = {}
    detalhes: dict[str, str] = {}
    exercicio: int | None = None

    for numero, observacao in bruto.observacoes:
        m = RE_EXERCICIO.match(observacao)
        if m:
            valor = m["valor"].strip()
            if RE_ANO.match(valor):
                exercicio = int(valor)
            else:
                diag.valores_ilegiveis.append((numero, observacao))
            continue
        m = RE_CHAVE_VALOR.match(observacao)
        chave = m["chave"].strip() if m else observacao
        if not m or chave not in CHAVES:
            diag.chaves_desconhecidas[chave] = diag.chaves_desconhecidas.get(chave, 0) + 1
            continue
        campo, formato = CHAVES[chave]
        valor = _converter(m["valor"].strip(), formato)
        if valor is None:
            diag.valores_ilegiveis.append((numero, observacao))
        if campo in CAMPOS_DO_PROVENTO:
            campos[campo] = valor
        elif valor is not None:
            detalhes[campo] = valor

    return Provento(
        chave="",
        tipo_original=bruto.tipo_original,
        tipo=tipo,
        natureza=natureza,
        valor_por_ativo=campos.get("valor_por_ativo"),
        data_aprovacao=campos.get("data_aprovacao"),
        previsao_pagamento=campos.get("previsao_pagamento"),
        exercicio=exercicio,
        detalhes=detalhes,
        observacoes_originais=[texto for _, texto in bruto.observacoes],
    )


def _converter(valor: str, formato: str) -> str | None:
    if formato == "data":
        return _data(valor)
    if formato == "numero":
        return decimal_da_b3(valor)
    return valor if RE_ISIN.match(valor) else None


def _data(valor: str) -> str | None:
    m = RE_DATA.match(valor)
    if not m:
        return None
    dia, mes, ano = (int(g) for g in m.groups())
    try:
        return date(ano, mes, dia).isoformat()
    except ValueError:
        return None


def decimal_da_b3(valor: str) -> str | None:
    """`0,64925032331` -> `0.64925032331`, sem passar por ponto flutuante (RN07).

    Mantém as casas do boletim. Aceita ponto como separador de milhar. Devolve nulo se o
    texto não for um número.
    """
    if not RE_NUMERO.match(valor):
        return None
    texto = valor.replace(".", "").replace(",", ".")
    try:
        Decimal(texto)
    except InvalidOperation:  # pragma: no cover - a expressão já garante o formato
        return None
    return texto
