"""Configuração lida de variáveis de ambiente, com padrões para execução local."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

RAIZ_PROJETO = Path(__file__).resolve().parents[2]
DBT_DIR = RAIZ_PROJETO / "dbt"
CATALOGO_SERIES = DBT_DIR / "seeds" / "dim_serie.csv"
CATALOGO_PIB = DBT_DIR / "seeds" / "dim_pib_componente.csv"


@dataclass(frozen=True)
class Settings:
    ambiente: str
    """local, dev, qa ou prod."""

    lake_uri: str
    """Caminho local ou URI s3://bucket/prefixo do data lake."""

    inicio_historico: date
    """Data mais antiga buscada na primeira carga de cada série."""

    duckdb_path: Path
    """Arquivo DuckDB usado pelo dbt no ambiente local."""


def carregar_settings() -> Settings:
    ambiente = os.getenv("PULSO_ENV", "local")
    lake_uri = os.getenv("PULSO_LAKE_URI", (RAIZ_PROJETO / "data" / "lake").as_posix())
    inicio = date.fromisoformat(os.getenv("PULSO_INICIO_HISTORICO", "2000-01-01"))
    duckdb_path = Path(
        os.getenv("PULSO_DUCKDB_PATH", (RAIZ_PROJETO / "data" / "warehouse" / "pulso.duckdb"))
    )
    return Settings(
        ambiente=ambiente,
        lake_uri=lake_uri,
        inicio_historico=inicio,
        duckdb_path=duckdb_path,
    )
