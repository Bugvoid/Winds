"""Parser: texto bruto do boletim da B3 para proventos estruturados."""

from parser.interpretador import MancheteInvalida, decimal_da_b3, interpretar
from parser.modelo import Ativo, Boletim, Dia, Diagnostico, Empresa, Metadados, Provento

__all__ = [
    "Ativo",
    "Boletim",
    "Diagnostico",
    "Dia",
    "Empresa",
    "MancheteInvalida",
    "Metadados",
    "Provento",
    "decimal_da_b3",
    "interpretar",
]
