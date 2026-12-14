"""DAG semanal do Pulso Econômico.

Roda às terças-feiras, depois que o Boletim Focus de segunda-feira foi publicado:
1. ingere cada fonte em paralelo (dynamic task mapping);
2. roda o dbt build (seeds, modelos e testes);
3. só segue se todos os testes de qualidade passarem.

Hoje as tarefas chamam o pacote ``pulso`` diretamente, o que funciona no Airflow local
(Docker) e em qualquer worker com o pacote instalado. Na AWS, o plano é trocar cada
tarefa por um ``EcsRunTaskOperator`` (Fargate Spot) e orquestrar pelo MWAA Serverless.
Confira as restrições de operadores e de formato de DAG do MWAA Serverless antes de
migrar; veja docs/roadmap.md.
"""

from __future__ import annotations

from datetime import datetime, timedelta

try:  # Airflow 3
    from airflow.sdk import dag, task
except ImportError:  # Airflow 2
    from airflow.decorators import dag, task

FONTES = ["bcb_sgs", "bcb_focus", "ibge_sidra"]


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
    @task
    def ingerir(fonte: str) -> dict[str, int]:
        from pulso.ingestao import executar

        return executar([fonte])

    @task
    def transformar() -> None:
        from pulso.transformacao import dbt

        if not dbt("build"):
            raise RuntimeError("dbt build falhou: veja os testes de qualidade no log")

    ingerir.expand(fonte=FONTES) >> transformar()


pulso_semanal()
