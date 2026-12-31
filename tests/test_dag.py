"""Valida que o DAG carrega sem erros. Roda no CI (Linux); localmente no Windows é pulado,
porque o Airflow não roda nativamente no Windows."""

import inspect
import os
from pathlib import Path

import pytest

os.environ.setdefault("AIRFLOW__CORE__LOAD_EXAMPLES", "False")
pytest.importorskip("airflow")

from airflow.models import DagBag  # noqa: E402

PASTA_DAGS = Path(__file__).resolve().parents[1] / "airflow" / "dags"


def _dagbag() -> DagBag:
    # Versões recentes do Airflow 3 removeram `include_examples` do DagBag; nelas os
    # exemplos ficam de fora pela variável AIRFLOW__CORE__LOAD_EXAMPLES acima.
    opcoes = {"dag_folder": str(PASTA_DAGS)}
    if "include_examples" in inspect.signature(DagBag.__init__).parameters:
        opcoes["include_examples"] = False
    return DagBag(**opcoes)


def test_dags_carregam_sem_erros():
    dagbag = _dagbag()
    assert dagbag.import_errors == {}
    assert {"pulso_semanal", "caged_diario"} <= set(dagbag.dags)


@pytest.mark.parametrize("dag_id", ["pulso_semanal", "caged_diario"])
def test_dags_nao_fazem_catchup_e_tem_retentativas(dag_id):
    dag = _dagbag().dags[dag_id]
    assert dag.catchup is False
    for tarefa in dag.tasks:
        assert tarefa.retries >= 2
