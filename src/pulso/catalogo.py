"""Catálogo de séries: fonte única de verdade, compartilhada entre a ingestão e o dbt.

O arquivo é o seed ``dbt/seeds/dim_serie.csv``. A ingestão lê dele quais séries
buscar, e o dbt o usa como dimensão (pilar, polaridade, tipo de indicador).
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from pulso.config import CATALOGO_PIB, CATALOGO_SERIES

FONTES_SUPORTADAS = {"bcb_sgs", "bcb_focus", "ibge_sidra", "ibge_ipca", "ipeadata"}


@dataclass(frozen=True)
class Serie:
    serie_id: str
    nome: str
    fonte: str
    codigo_origem: str
    frequencia: str
    unidade: str
    pilar: str
    polaridade: int
    tipo_indicador: str


def carregar_catalogo(caminho: Path = CATALOGO_SERIES) -> list[Serie]:
    with caminho.open(encoding="utf-8", newline="") as arquivo:
        linhas = list(csv.DictReader(arquivo))
    return [
        Serie(
            serie_id=linha["serie_id"],
            nome=linha["nome"],
            fonte=linha["fonte"],
            codigo_origem=linha["codigo_origem"],
            frequencia=linha["frequencia"],
            unidade=linha["unidade"],
            pilar=linha["pilar"],
            polaridade=int(linha["polaridade"]),
            tipo_indicador=linha["tipo_indicador"],
        )
        for linha in linhas
    ]


def series_da_fonte(catalogo: list[Serie], fonte: str) -> list[Serie]:
    return [serie for serie in catalogo if serie.fonte == fonte]


def categorias_pib(caminho: Path = CATALOGO_PIB) -> list[str]:
    """Códigos SIDRA dos componentes do PIB listados no seed ``dim_pib_componente``."""
    with caminho.open(encoding="utf-8", newline="") as arquivo:
        return [linha["categoria_ibge"] for linha in csv.DictReader(arquivo)]
