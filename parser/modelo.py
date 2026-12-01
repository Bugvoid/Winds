"""Modelo de dados do boletim interpretado (contrato da seção 6 do plano)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

SITUACAO_INTERPRETADO = "interpretado"
SITUACAO_LAYOUT_INESPERADO = "layout_inesperado"


@dataclass
class Metadados:
    """O que o coletor sabe da notícia, vindo da listagem da B3."""

    id_noticia: int
    data_hora: str
    """`dateTime` da listagem, sem fuso (horário de Brasília): `2026-11-16 08:43:01`."""
    manchete: str | None = None


@dataclass
class Provento:
    chave: str
    tipo_original: str
    tipo: str
    natureza: str
    valor_por_ativo: str | None
    data_aprovacao: str | None
    previsao_pagamento: str | None
    exercicio: int | None
    detalhes: dict[str, str] = field(default_factory=dict)
    observacoes_originais: list[str] = field(default_factory=list)

    def para_dict(self) -> dict[str, Any]:
        return {
            "chave": self.chave,
            "tipo_original": self.tipo_original,
            "tipo": self.tipo,
            "natureza": self.natureza,
            "valor_por_ativo": self.valor_por_ativo,
            "data_aprovacao": self.data_aprovacao,
            "previsao_pagamento": self.previsao_pagamento,
            "exercicio": self.exercicio,
            "detalhes": dict(self.detalhes),
            "observacoes_originais": list(self.observacoes_originais),
        }


@dataclass
class Ativo:
    isin: str
    ticker: str
    especie_original: str
    classe: str
    proventos: list[Provento] = field(default_factory=list)

    def para_dict(self) -> dict[str, Any]:
        return {
            "isin": self.isin,
            "ticker": self.ticker,
            "especie_original": self.especie_original,
            "classe": self.classe,
            "proventos": [p.para_dict() for p in self.proventos],
        }


@dataclass
class Empresa:
    nome_pregao: str
    segmento: str | None
    ativos: list[Ativo] = field(default_factory=list)

    def para_dict(self) -> dict[str, Any]:
        return {
            "nome_pregao": self.nome_pregao,
            "segmento": self.segmento,
            "ativos": [a.para_dict() for a in self.ativos],
        }


@dataclass
class Boletim:
    id_noticia: int
    publicado_em: str
    manchete: str
    url_fonte: str
    situacao: str
    linhas_fora_do_padrao: int

    def para_dict(self) -> dict[str, Any]:
        return {
            "id_noticia": self.id_noticia,
            "publicado_em": self.publicado_em,
            "manchete": self.manchete,
            "url_fonte": self.url_fonte,
            "situacao": self.situacao,
            "linhas_fora_do_padrao": self.linhas_fora_do_padrao,
        }


@dataclass
class Diagnostico:
    """Contagens para o registro de saúde (T4). Não vão para o JSON do dia."""

    linhas_fora_do_padrao: list[tuple[int, str]] = field(default_factory=list)
    """(número da linha, começando em 1, e o texto da linha)."""
    tipos_desconhecidos: dict[str, int] = field(default_factory=dict)
    especies_desconhecidas: dict[str, int] = field(default_factory=dict)
    chaves_desconhecidas: dict[str, int] = field(default_factory=dict)
    valores_ilegiveis: list[tuple[int, str]] = field(default_factory=list)
    """Observações com chave conhecida e valor que não deu para ler (data ou número)."""


@dataclass
class Dia:
    data_ex: date
    gerado_em: str
    boletim: Boletim
    empresas: list[Empresa] = field(default_factory=list)
    diagnostico: Diagnostico = field(default_factory=Diagnostico)

    @property
    def proventos(self) -> list[Provento]:
        return [p for e in self.empresas for a in e.ativos for p in a.proventos]

    def para_dict(self) -> dict[str, Any]:
        """O JSON publicado em `data/dias/AAAA-MM-DD.json`."""
        return {
            "data_ex": self.data_ex.isoformat(),
            "gerado_em": self.gerado_em,
            "boletim": self.boletim.para_dict(),
            "empresas": [e.para_dict() for e in self.empresas],
        }
