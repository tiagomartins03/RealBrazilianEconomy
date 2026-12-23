# Pulso Econômico

Como está a economia brasileira e para onde ela está indo, com dados públicos do Banco Central,
do IBGE e do Ministério do Trabalho. Roda inteiro na sua máquina, com um comando e sem conta na
nuvem, ou no Docker com Airflow atualizando sozinho toda semana.

![Painel: resumo e termômetro de risco de recessão](docs/img/painel-risco.png)

O painel reúne num só lugar:

- **Risco de recessão:** um termômetro que acompanha 9 indicadores antecedentes (juros, câmbio,
  crédito, Focus, produção de bens de capital e duráveis), testado contra as recessões oficiais
  do CODACE/FGV.
- **Atividade:** tabela de conjuntura com IBC-Br e setores, PIM, PMC e PMS, mês a mês e por
  trimestre, e o PIB trimestral do IBGE por setor e componente.
- **Inflação:** IPCA e IPCA-15 com meta e teto, e o que mais pesou no bolso por grupo e item, com
  filtros de ano e mês e gráficos que conversam entre si.
- **Emprego e dívidas:** admissões, desligamentos e saldo do Novo CAGED; endividamento e
  comprometimento de renda das famílias.
- **Expectativas:** a evolução semanal do Boletim Focus.

📖 **Documentação completa em [`docs/`](docs/README.md):**
[guia do painel](docs/visao-geral.md) ·
[arquitetura](docs/arquitetura.md) ·
[fontes e séries](docs/fontes-e-series.md) ·
[operação](docs/operacao.md) ·
[metodologia](docs/metodologia.md)

> **Funciona?** Testado contra as 3 recessões do CODACE entre 2004 e 2023
> (`mart_validacao_sinal`), o índice **identifica bem a recessão em curso** (AUC 0,81), mas
> **antecipa pouco**: AUC 0,67 com 3 meses de antecedência, 0,60 com 6 e 0,49 (moeda) com 12.
> A versão por intensidade (z-score) não superou a contagem simples. Detalhes e próximos
> passos no [ADR 0006](docs/adr/0006-validacao-do-sinal.md).
>
> **Como o cálculo funciona, passo a passo e com exemplo real:** [docs/metodologia.md](docs/metodologia.md).

## Como rodar

Requisitos: [uv](https://docs.astral.sh/uv/) e internet (para as APIs do BCB, do IBGE e do Ipeadata). O uv
instala o Python 3.12 sozinho; o dbt ainda não suporta versões mais novas.

```powershell
uv sync --extra dev
uv run pulso atualizar --abrir
```

O `atualizar` faz tudo em sequência:

1. busca os dados novos do BCB (SGS e Focus), do IBGE (SIDRA e IPCA) e do Ipeadata e grava em
   `data/lake/`;
2. roda o `dbt build` no DuckDB (`data/warehouse/pulso.duckdb`), com os testes de qualidade;
3. gera o painel em `dashboard/build/index.html` e, com `--abrir`, abre no navegador.

Se algum teste do dbt falhar, o painel não é regerado e continua mostrando a última versão boa.
A primeira execução baixa o histórico desde 2000 e leva alguns minutos; as seguintes só buscam o
que mudou. Não há agendamento: rode o comando quando quiser dados novos. O Focus sai às segundas.

Para recomeçar do zero, apague a pasta `data/`.

### Com Docker (opcional)

Só precisa do [Docker Desktop](https://www.docker.com/products/docker-desktop/); não precisa de uv
nem de Python na máquina.

```powershell
docker compose run --rm pulso                         # = pulso atualizar
docker compose run --rm pulso ingerir --fonte bcb_focus
```

### Com Airflow, atualizando sozinho toda terça (opcional)

```powershell
docker compose --profile airflow up -d --build        # sobe Postgres + Airflow
# abra http://localhost:8081 e ative (unpause) a DAG pulso_semanal
docker compose --profile airflow down                 # para tudo (os dados ficam)
```

A DAG `pulso_semanal` roda às terças, 9h de Brasília: ingere as fontes em paralelo, roda o
`dbt build` e, se os testes passarem, regera o painel. O Airflow só agenda enquanto o contêiner
estiver de pé (com o Docker Desktop aberto). Se você ativar a DAG fora do horário, ela já roda
uma vez, referente à última terça.

Nos dois modos, `data/` e `dashboard/build/` são as mesmas pastas da execução local: dá para
alternar entre `uv run pulso atualizar` e o Docker sem perder nada. Detalhes no
[ADR 0008](docs/adr/0008-docker-e-airflow-local.md).

| Arquivo | O que faz |
|---|---|
| `Dockerfile` | imagem `pulso` (só o pipeline) e imagem `airflow` (Airflow 3 + o pulso num venv próprio) |
| `compose.yaml` | serviço `pulso` (perfil `cli`) e `postgres` + `airflow` (perfil `airflow`) |
| `.env` (opcional, fora do git) | `AIRFLOW_PORTA` (padrão 8081); no Linux, `AIRFLOW_UID=$(id -u)` |

A UI do Airflow fica sem login e só escuta em `127.0.0.1`: é para uso local, não exponha a porta.

## Arquitetura

```mermaid
flowchart LR
    subgraph Fontes
        SGS[BCB SGS<br/>19 séries]
        FOCUS[BCB Focus<br/>4 indicadores]
        SIDRA[IBGE SIDRA<br/>PIB, PIM, PMC, PMS]
        IPCA[IBGE IPCA e IPCA-15<br/>por item]
        IPEA[Ipeadata<br/>Novo CAGED]
    end
    subgraph Lake["data/ (local)"]
        LAND[(landing<br/>Parquet append-only)]
        WH[(warehouse<br/>DuckDB)]
    end
    SGS & FOCUS & SIDRA & IPCA & IPEA -->|pulso atualizar ou Airflow<br/>incremental + janela de revisão| LAND
    LAND -->|dbt build| BRONZE[bronze<br/>staging] --> SILVER[silver<br/>versões, períodos] --> GOLD[gold<br/>tendências, difusão, risco]
    GOLD --- WH
    GOLD -->|pulso painel| PAINEL[Painel HTML estático]
```

| Camada | Local (como roda hoje) | AWS (opcional, não aplicado) |
|---|---|---|
| Orquestração | `pulso atualizar`, à mão, ou Airflow no Docker (opcional) | Airflow no MWAA Serverless + EventBridge Scheduler (roadmap) |
| Ingestão | Python (requests + pyarrow) | O mesmo código, em ECS Fargate Spot (roadmap) |
| Armazenamento | `data/lake/` | S3, um bucket por conta |
| Transformação | dbt-duckdb | dbt-athena, tabelas Iceberg no Glue |
| Painel | `pulso painel` → HTML estático (ECharts) | O mesmo HTML no S3 + CloudFront (roadmap) |
| Infraestrutura | — | Terraform, AWS Organizations, uma conta por ambiente |

Decisões e trade-offs estão em [`docs/adr/`](docs/adr/):

1. [Um ambiente por conta, com AWS Organizations](docs/adr/0001-multi-conta-com-organizations.md)
2. [Iceberg autogerenciado em vez de S3 Tables](docs/adr/0002-iceberg-autogerenciado.md)
3. [DuckDB local, Athena na nuvem](docs/adr/0003-duckdb-local-athena-na-nuvem.md)
4. [Landing append-only e versões no dbt, em vez de snapshots](docs/adr/0004-landing-append-only-bitemporal.md)
5. [O que é do Terraform e o que é do dbt](docs/adr/0005-fronteira-terraform-dbt.md)
6. [Como validar o sinal de recessão (e por que ainda não há modelo logístico)](docs/adr/0006-validacao-do-sinal.md)
7. [Execução local como modo principal; AWS como opcional](docs/adr/0007-execucao-local-como-padrao.md)
8. [Docker e Airflow local como opção](docs/adr/0008-docker-e-airflow-local.md)

## Comandos

```powershell
uv run pulso atualizar --abrir                      # tudo: ingestão + dbt build + painel
uv run pulso ingerir --fonte bcb_sgs                # só a ingestão, de uma fonte
uv run pulso ingerir --inicio 2018-01-01            # primeira carga com histórico mais curto
uv run pulso transformar --select +mart_risco_recessao   # só o dbt
uv run pulso transformar --full-refresh             # recria tudo (após mudar colunas de seed)
uv run pulso painel --abrir                         # só regera o painel
uv run pytest -q; uv run ruff check .               # testes e lint
```

Rodar de novo é seguro. A ingestão retoma da última data vista (`data/lake/_estado/`, um
arquivo por fonte), relê só
a janela de revisão de cada série e o dbt não cria versões duplicadas.

O painel é um único HTML com os dados dos marts gold embutidos. Ele não precisa de servidor, dá
para mandar o arquivo para alguém. Os gráficos usam o ECharts via CDN, então é preciso ter
internet para abrir.

## Modelagem

```
staging (bronze)        intermediate (silver)        marts (gold)
──────────────────      ─────────────────────        ──────────────────────────
stg_bcb__sgs       ──▶  int_obs_versoes         ──▶  fct_observacao
                        │                            fct_observacao_historico
stg_bcb__focus     ──▶  int_focus_ultima_versao ──▶  mart_focus_expectativas
                        int_focus_series
                        int_obs_periodo         ──▶  mart_tendencias
                                                     mart_indice_difusao
seeds: dim_serie, codace_recessoes          ──────▶  mart_risco_recessao
                                                     mart_validacao_sinal
                                                     mart_roc, mart_faixas_risco
seeds: dim_atividade                        ──────▶  mart_atividade
stg_ibge__ipca     ──────────────────────────────▶  mart_inflacao (seed: metas_inflacao)
stg_ibge__sidra    ──▶  int_sidra_versoes       ──▶  mart_pib
```

- **`dim_serie`** é o catálogo. Adicionar uma série do SGS é só uma linha no CSV, com a
  `polaridade` (+1 se subir é bom, −1 se subir é ruim) e o `tipo_indicador`
  (antecedente, coincidente ou defasado).
- **`mart_tendencias`**: média móvel, variação, padronização pelo desvio **até aquele mês**
  (janela expansiva, sem olhar o futuro) e a tradução em subindo/caindo e melhorando/piorando.
- **`mart_indice_difusao`**: dois resumos dos antecedentes por mês (mínimo de 3 avaliados):
  **difusão** (% piorando) e **intensidade** (média da variação padronizada, ajustada pela
  polaridade e limitada a ±3 desvios).
- **`mart_validacao_sinal`**: AUC e médias de cada índice com 0, 3, 6 e 12 meses de
  antecedência em relação às recessões do CODACE, só no período que o comitê já datou.
- **`mart_roc` / `mart_faixas_risco`**: curva ROC de cada índice e as faixas do painel
  (baixo / atenção / alto). "Alto" é o corte ótimo de Youden (difusão ≥ 55,6%) e "atenção"
  é o maior corte que ainda pega 80% dos meses de recessão (≥ 33,3%).
- **`mart_atividade`**: tabela de conjuntura do painel. Variação (%) dos índices com ajuste
  sazonal (IBC-Br e setores, PIM, PMC, PMS) contra o mês anterior e contra o trimestre anterior
  (média dos três meses). As linhas e a ordem vêm do seed `dim_atividade`.
- **`mart_inflacao`**: IPCA e IPCA-15 por grupo, subgrupo, item e subitem (SIDRA 7060 e 7062),
  com variação no mês, no ano e em 12 meses, peso e **impacto** (variação × peso, em p.p.). É a base
  do gráfico de inflação e da lista de itens que mais pesaram. As metas do CMN vêm do seed
  `metas_inflacao`.
- **`fct_observacao_historico`**: todas as versões de cada ponto, com `vigente_desde` e
  `vigente_ate`, a base para o backtest honesto.

## Estrutura

```
src/pulso/            ingestão (fontes/, lake.py, ingestao.py) e CLI
dbt/                  projeto dbt (models/, seeds/, macros/, tests/)
airflow/dags/         DAG semanal (roda pelo compose.yaml, perfil airflow)
Dockerfile, compose.yaml   imagens pulso e airflow; Postgres do Airflow
dashboard/build/      painel gerado (ignorado pelo git); template em src/pulso/painel.html
infra/terraform/      opcional, não aplicado (ADR 0007)
  bootstrap/          bucket do state (conta management)
  organization/       Organization, OUs, contas, SCPs, orçamentos, OIDC do Terraform
  modules/workload_baseline/   lake, Glue, Athena, OIDC do pipeline, orçamento por conta
  envs/{dev,qa,prod}/          instâncias do módulo em cada conta
.github/workflows/    ci.yml; terraform.yml (dev → qa → prod, só disparado à mão)
docs/                 documentação, metodologia, ADRs e roadmap
tests/                pytest
```

## Opcional: deploy na AWS

O projeto não precisa da AWS para rodar ([ADR 0007](docs/adr/0007-execucao-local-como-padrao.md)).
Esta seção fica para quando valer a pena levar o pipeline para a nuvem.

> ⚠️ **Leia antes.** Criar uma AWS Organization a partir de uma conta do plano gratuito
> converte a conta para o plano pago, e os créditos promocionais podem deixar de valer.
> Confira em **Billing → Free Tier / Credits** antes do passo 2. Se quiser preservar os
> créditos, aplique só o `workload_baseline` numa conta única até eles expirarem
> ([ADR 0001](docs/adr/0001-multi-conta-com-organizations.md)).

Requisitos: Terraform ≥ 1.10 e AWS CLI v2, autenticado na conta management com um usuário
administrativo temporário ou pelo Identity Center. Não crie chaves de acesso do root.

```powershell
# 1. Bucket do state (state local, uma vez só)
cd infra/terraform/bootstrap
terraform init; terraform apply

# 2. Organization, contas e guardrails (revise o plan com calma: criar contas é irreversível por 90 dias)
cd ../organization
Copy-Item backend.hcl.example backend.hcl; Copy-Item terraform.tfvars.example terraform.tfvars  # e edite os dois
terraform init -backend-config=backend.hcl
terraform plan -out=tfplan; terraform apply tfplan

# 3. Ambiente dev (repita para qa e prod, ou deixe o GitHub Actions fazer)
cd ../envs/dev
Copy-Item backend.hcl.example backend.hcl; Copy-Item terraform.tfvars.example terraform.tfvars
terraform init -backend-config=backend.hcl
terraform apply
```

Depois:

- **IAM Identity Center**: ative no console da conta management. O Terraform não consegue criar a
  instância. Dê a você mesmo acesso às três contas.
- **GitHub**: crie os Environments `dev`, `qa` e `prod`, com aprovação obrigatória em `prod`, e as
  variáveis listadas no topo de [`terraform.yml`](.github/workflows/terraform.yml).

### Quanto custa

Se for aplicado, com execução semanal e o volume atual (MBs):

| Item | US$/mês |
|---|---|
| Organizations, IAM, Identity Center, SCPs, OIDC | 0 |
| S3 (lake + state, < 1 GB) | < 0,05 |
| Athena (US$ 5/TB lido; o workgroup corta consultas acima de 1 GB) | < 0,10 |
| Glue Data Catalog (< 1 milhão de objetos) | 0 |
| AWS Budgets (sem ações) | 0 |
| MWAA Serverless + Fargate Spot (roadmap, ~10 min/semana) | ~ 0,50–2 |
| **Total estimado** | **~ US$ 1–3** |

Itens deixados de fora de propósito: NAT Gateway (~US$ 32/mês, bloqueado por SCP em
dev/qa), chaves KMS próprias (US$ 1/mês cada), Control Tower e AWS Config.

## Status

O que funciona hoje, tudo localmente:

- Ingestão de 5 fontes (BCB SGS, BCB Focus, IBGE SIDRA, IBGE IPCA e Ipeadata): 34 séries no
  catálogo desde 2000, PIB trimestral por setor e componente desde 1996 e ~450 categorias do IPCA
  e do IPCA-15 desde 2020
- `dbt build`: 5 seeds, 23 modelos e 80 testes passando
- Idempotência: uma segunda execução não cria versões duplicadas
- Painel HTML com risco de recessão, PIB, atividade, inflação, CAGED, endividamento, situação dos
  indicadores e Focus (`pulso atualizar`)
- Docker e Airflow 3: a DAG semanal roda de ponta a ponta no `docker compose`
- 50 testes em pytest (fontes, lógica incremental, CLI, painel) e CI com pipeline real

O Terraform e o workflow de deploy estão escritos e validados, mas não foram aplicados: a AWS é
opcional. O que falta está no [roadmap](docs/roadmap.md).

## Fontes dos dados

- [Banco Central — SGS](https://www3.bcb.gov.br/sgspub/) e
  [Expectativas de Mercado (Focus)](https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/aplicacao#!/recursos)
- [IBGE — SIDRA](https://sidra.ibge.gov.br/): Contas Nacionais Trimestrais
  ([5932](https://sidra.ibge.gov.br/tabela/5932)), PIM-PF, PMC, PMS, IPCA
  ([7060](https://sidra.ibge.gov.br/tabela/7060)) e IPCA-15 ([7062](https://sidra.ibge.gov.br/tabela/7062))
- [Ipeadata](https://www.ipeadata.gov.br/): Novo CAGED (Ministério do Trabalho e Emprego)
- [CODACE/FGV IBRE](https://portalibre.fgv.br/codace): datação dos ciclos de negócios brasileiros

O catálogo completo, com o código de cada série, está em [docs/fontes-e-series.md](docs/fontes-e-series.md).

Os dados são públicos. Este projeto não é afiliado a nenhuma dessas instituições.
