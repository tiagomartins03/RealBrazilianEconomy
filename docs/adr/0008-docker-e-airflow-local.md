# ADR 0008 — Docker e Airflow local como opção

**Status:** aceito · **Data:** 2026-12

## Contexto

O [ADR 0007](0007-execucao-local-como-padrao.md) deixou a DAG do Airflow só como referência,
porque o Airflow não roda nativamente no Windows. Sem agendamento, o painel fica tão atual quanto
a última vez em que alguém rodou `pulso atualizar`. O Docker Desktop resolve as duas coisas: roda
o Airflow no Windows e dá uma imagem do pipeline que serve de base para o ECS Fargate (roadmap).

Duas restrições guiaram o desenho:

- **Dependências:** dbt e Airflow fixam versões diferentes das mesmas bibliotecas. Instalar os dois
  no mesmo Python é frágil a cada atualização de qualquer um deles.
- **Memória:** a máquina de referência tem 8 GB, com uns 4 GB para o Docker.

## Decisão

1. **Um `Dockerfile` com dois alvos.** `pulso` é um Python slim com o pacote e o dbt (o mesmo
   `uv.lock` da execução local). `airflow` parte da imagem oficial do Airflow 3 e instala o pulso
   num ambiente virtual próprio (`/opt/pulso-venv`), separado do Python do Airflow.
2. **A DAG chama esse ambiente com `@task.external_python`**, indicado por `PULSO_PYTHON`. Sem a
   variável (CI, worker com o pacote instalado), as tarefas rodam como `@task` comum.
3. **Airflow em modo `standalone`** (API/UI, scheduler, dag-processor e triggerer num só
   contêiner) com `LocalExecutor` e Postgres. Um Airflow completo, com um contêiner por
   componente, não traria nada para uma DAG semanal e custaria mais memória.
4. **`data/` e `dashboard/build/` são montados do disco**, não ficam em volumes. Local e Docker
   enxergam o mesmo lake, o mesmo DuckDB e o mesmo painel.
5. **Marcas d'água: um arquivo por fonte** (`_estado/marcas_dagua/<fonte>.json`). Na DAG, as
   fontes são ingeridas em tarefas paralelas. Com o arquivo único de antes, duas tarefas liam o
   mesmo conteúdo e a última a gravar apagava as marcas da outra. O arquivo antigo é lido uma vez
   para migrar.
6. **Uso local, sem login:** a UI fica em `127.0.0.1` com o `SIMPLE_AUTH_MANAGER_ALL_ADMINS`.

O modo oficial continua sendo `pulso atualizar` (ADR 0007). O Docker é uma opção para quem quer
o agendamento.

## Consequências

- Atualizar sozinho toda terça exige o Docker Desktop aberto, com uns 1,5 a 2 GB de RAM para o
  Airflow e o Postgres.
- Mudanças em `src/` ou `dbt/` exigem `docker compose build`. A pasta de DAGs é montada, então
  mudanças na DAG valem na hora.
- As views da camada bronze guardam o caminho dos Parquet de quem rodou o último `dbt build`
  (Windows ou contêiner). Isso não afeta o painel, que lê as tabelas gold, e cada `dbt build`
  recria as views.
- A imagem `pulso` é a mesma que o roadmap prevê para o ECS Fargate. A troca das tarefas por
  `EcsRunTaskOperator` passa a ser só de operador.
