"""Valida que o DAG carrega sem erros. Roda no CI (Linux); localmente no Windows é pulado,
porque o Airflow não roda nativamente no Windows."""

from pathlib import Path

import pytest

pytest.importorskip("airflow")

from airflow.models import DagBag  # noqa: E402

PASTA_DAGS = Path(__file__).resolve().parents[1] / "airflow" / "dags"


def test_dags_carregam_sem_erros():
    dagbag = DagBag(dag_folder=str(PASTA_DAGS), include_examples=False)
    assert dagbag.import_errors == {}
    assert "pulso_semanal" in dagbag.dags


def test_dag_semanal_nao_faz_catchup_e_tem_retentativas():
    dag = DagBag(dag_folder=str(PASTA_DAGS), include_examples=False).dags["pulso_semanal"]
    assert dag.catchup is False
    for tarefa in dag.tasks:
        assert tarefa.retries >= 2
