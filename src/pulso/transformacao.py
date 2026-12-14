"""Executa o dbt com as variáveis de ambiente certas para cada ambiente."""

from __future__ import annotations

import os

from pulso.config import DBT_DIR, carregar_settings


def preparar_ambiente() -> None:
    settings = carregar_settings()
    os.environ.setdefault("DBT_TARGET", settings.ambiente)
    os.environ["PULSO_LAKE_URI"] = settings.lake_uri.replace("\\", "/")
    if settings.ambiente == "local":
        settings.duckdb_path.parent.mkdir(parents=True, exist_ok=True)
        os.environ["PULSO_DUCKDB_PATH"] = settings.duckdb_path.as_posix()


def dbt(*argumentos: str) -> bool:
    """Roda um comando do dbt (ex.: ``dbt("build")``) e retorna se teve sucesso."""
    preparar_ambiente()
    from dbt.cli.main import dbtRunner  # import tardio: o dbt é pesado

    resultado = dbtRunner().invoke(
        [*argumentos, "--project-dir", str(DBT_DIR), "--profiles-dir", str(DBT_DIR)]
    )
    return bool(resultado.success)
