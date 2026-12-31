"""DAGs do Pulso Econômico.

``caged_diario`` compara, nos dias úteis às 17h, o CAGED do Ipeadata com o do MTE. Se uma das fontes
tiver dado novo, ele é gravado e o painel é refeito; senão, as etapas seguintes são puladas.

``pulso_semanal`` roda às terças-feiras, depois que o Boletim Focus de segunda-feira foi publicado:
1. ingere cada fonte em paralelo (dynamic task mapping);
2. roda o dbt build (seeds, modelos e testes);
3. só gera o painel se todos os testes de qualidade passarem.

O pacote ``pulso`` (com dbt e DuckDB) não é instalado no Python do Airflow, porque as
dependências dos dois brigam. No Docker (``docker compose --profile airflow up``) ele mora num
ambiente virtual próprio, indicado pela variável ``PULSO_PYTHON``, e cada tarefa roda nele via
``@task.external_python``. Sem essa variável, as tarefas rodam no próprio Python do Airflow, o
que serve para um worker que já tenha o pacote instalado (e para o teste da DAG no CI).
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta

try:  # Airflow 3
    from airflow.sdk import dag, task
except ImportError:  # Airflow 2
    from airflow.decorators import dag, task

FONTES = ["bcb_sgs", "bcb_focus", "ibge_sidra", "ibge_ipca", "ipeadata"]

PULSO_PYTHON = os.getenv("PULSO_PYTHON")


def tarefa(funcao):
    """``@task`` que roda no ambiente do pulso quando ``PULSO_PYTHON`` está definido.

    Com ``external_python``, o código da função é copiado para um script à parte. Por isso as
    funções abaixo ficam sem decorador (o Airflow só remove do script decoradores ``@task``) e
    fazem os imports dentro do próprio corpo.
    """
    if PULSO_PYTHON:
        return task.external_python(python=PULSO_PYTHON, expect_airflow=False)(funcao)
    return task(funcao)


def ingerir(fonte: str) -> dict[str, int]:
    import logging

    from pulso.ingestao import executar

    logging.basicConfig(level=logging.INFO)
    return executar([fonte])


def transformar() -> None:
    from pulso.transformacao import dbt

    if not dbt("build"):
        raise RuntimeError("dbt build falhou: veja os testes de qualidade no log")


def gerar_painel() -> str:
    from pulso.painel import gerar

    return str(gerar())


@dag(
    dag_id="pulso_semanal",
    schedule="0 12 * * 2",  # terça-feira, 12h UTC (9h em Brasília)
    start_date=datetime(2026, 1, 1),
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 2, "retry_delay": timedelta(minutes=10)},
    tags=["pulso", "semanal"],
)
def pulso_semanal():
    (tarefa(ingerir).expand(fonte=FONTES) >> tarefa(transformar)() >> tarefa(gerar_painel)())


pulso_semanal()


@dag(
    dag_id="caged_diario",
    schedule="0 20 * * 1-5",  # dias úteis, 20h UTC (17h em Brasília)
    start_date=datetime(2026, 1, 1),
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 2, "retry_delay": timedelta(minutes=10)},
    tags=["pulso", "caged"],
)
def caged_diario():
    @task.short_circuit
    def ha_dado_novo(resumo: dict[str, int]) -> bool:
        return sum(resumo.values()) > 0

    comparado = tarefa(ingerir)("ipeadata")
    ha_dado_novo(comparado) >> tarefa(transformar)() >> tarefa(gerar_painel)()


caged_diario()
