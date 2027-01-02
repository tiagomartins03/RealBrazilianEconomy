# Operação

Como instalar, rodar, agendar e manter o Pulso Econômico.

## Requisitos

| Modo | Precisa de |
|---|---|
| Local | [uv](https://docs.astral.sh/uv/) e internet. O uv instala o Python 3.12 sozinho; o dbt ainda não suporta versões mais novas. |
| Docker | [Docker Desktop](https://www.docker.com/products/docker-desktop/) (ou Docker Engine + Compose v2) |
| Airflow | Docker, com uns 2 GB de RAM livres para os contêineres |

A primeira carga baixa o histórico desde 2000 e leva alguns minutos. Ocupa cerca de 20 MB no
DuckDB, mais os Parquet da landing.

## Rodar localmente

```powershell
git clone https://github.com/tiagomartins03/RealBrazilianEconomy.git
cd RealBrazilianEconomy
uv sync --extra dev
uv run pulso atualizar --abrir
```

### Comandos

| Comando | O que faz |
|---|---|
| `pulso atualizar [--abrir]` | ingestão + `dbt build` + painel (para se um teste falhar) |
| `pulso ingerir [--fonte F ...] [--inicio AAAA-MM-DD]` | só a ingestão; `--inicio` encurta a primeira carga |
| `pulso transformar [--select S] [--full-refresh]` | só o dbt |
| `pulso executar` | ingestão + dbt, sem painel |
| `pulso painel [--saida ARQ] [--abrir]` | só regera o HTML a partir das tabelas gold |

As fontes válidas para `--fonte` são `bcb_sgs`, `bcb_focus`, `ibge_sidra`, `ibge_ipca` e
`ipeadata`.

### Configuração

Tudo tem padrão para uso local. As variáveis de ambiente só são necessárias para mudar os
caminhos.

| Variável | Padrão | Para quê |
|---|---|---|
| `PULSO_ENV` | `local` | ambiente; escolhe o target do dbt |
| `PULSO_LAKE_URI` | `data/lake` | pasta do lake |
| `PULSO_DUCKDB_PATH` | `data/warehouse/pulso.duckdb` | arquivo do DuckDB |
| `PULSO_INICIO_HISTORICO` | `2000-01-01` | data mais antiga da primeira carga |

## Rodar no Docker

```powershell
docker compose run --rm pulso                            # = pulso atualizar
docker compose run --rm pulso ingerir --fonte bcb_focus  # qualquer subcomando
docker compose build                                     # depois de mudar src/ ou dbt/
```

O contêiner grava em `data/` e `dashboard/build/` do seu disco. Abra o painel direto de
`dashboard/build/index.html`.

## Agendar com Airflow

```powershell
docker compose --profile airflow up -d --build
```

1. Abra http://localhost:8081. Não há login, e a porta só aceita conexões desta máquina.
2. Ative a DAG `pulso_semanal` (botão de pausa). Se ativada fora do horário, ela roda uma vez,
   referente à última terça.
3. Quando ela terminar, ative a `caged_diario`, que procura dados novos do CAGED, da bolsa e dos
   juros futuros nos dias úteis, às 17h.
   Não ative as duas ao mesmo tempo: a carga simultânea disputa o DuckDB.
4. Para rodar na hora, use o botão **Trigger**.

Para parar, use `docker compose --profile airflow down`. Os dados e o histórico de execuções
ficam guardados. Para apagar também o histórico do Airflow, use `down -v`.

| Ajuste | Onde |
|---|---|
| Porta da UI (padrão 8081) | `AIRFLOW_PORTA=...` num arquivo `.env` na raiz |
| Usuário dos arquivos no Linux | `AIRFLOW_UID=$(id -u)` no `.env` |
| Horário das DAGs | `schedule` em `airflow/dags/pulso_semanal.py` (cron em UTC) |

O Airflow só agenda enquanto o contêiner estiver no ar. Com `restart: unless-stopped`, ele volta
sozinho quando o Docker Desktop abre.

### Comandos úteis

```powershell
docker compose exec airflow airflow dags list-runs pulso_semanal      # execuções
docker compose exec airflow airflow dags trigger pulso_semanal        # dispara agora
docker compose exec airflow airflow tasks clear pulso_semanal -y      # reexecuta tarefas
docker compose logs -f airflow                                        # logs ao vivo
```

## Desenvolvimento

```powershell
uv run pytest -q              # testes (o da DAG é pulado no Windows; roda no CI)
uv run ruff check .           # lint
uv run ruff format .          # formatação
uv run pulso transformar --select mart_inflacao+   # um modelo e os que dependem dele
```

Como verificar uma mudança no painel:

1. Edite `src/pulso/painel.html` (layout, gráficos) ou `src/pulso/painel.py` (consultas).
2. Rode `uv run pulso painel --abrir`. Não precisa rebaixar os dados.

### Convenções

- Os textos do painel e da documentação são em português do Brasil. Os números seguem o formato
  brasileiro (vírgula decimal).
- Os arquivos usam fim de linha LF (`.gitattributes`).
- Cada série nova precisa de `explicacao` no `dim_serie.csv`, em linguagem de leigo.

## Problemas comuns

| Sintoma | Causa provável | Solução |
|---|---|---|
| `uv` não encontrado | o uv não está no PATH | reabra o terminal após instalar, ou use `.venv\Scripts\pulso.exe` |
| Erro de CSV ou de tipo ao rodar o dbt depois de editar um seed | as colunas do seed mudaram | `uv run pulso transformar --full-refresh` |
| "dbt build falhou: o painel não foi atualizado" | um teste de qualidade falhou | veja o nome do teste no log; o painel antigo continua válido |
| Timeout ou erro 5xx numa fonte | a API do órgão está instável | rode de novo mais tarde; o que já veio está salvo |
| Painel sem gráficos | sem internet para carregar o ECharts (CDN) | conecte-se e recarregue |
| `ports are not available: 8081` | outro programa usa a porta | troque `AIRFLOW_PORTA` no `.env` |
| Tarefa do Airflow com `Permission denied` em `data/` | arquivos criados por outro usuário de contêiner | `docker compose run --rm --user root --entrypoint chown pulso -R 50000:0 /opt/pulso-app/data` |
| Mês recente do risco com poucos sinais | indicadores divulgados com atraso | normal; eles entram nas semanas seguintes |

## Recomeçar do zero

Apague a pasta `data/`. A próxima execução refaz a carga histórica completa. O painel em
`dashboard/build/` é regerado ao final.
