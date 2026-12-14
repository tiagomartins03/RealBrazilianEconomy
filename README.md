# Pulso Econômico

Como está a economia brasileira e para onde ela está indo, com dados públicos do Banco Central
e do IBGE. Roda inteiro na sua máquina, com um comando e sem conta na nuvem.

O projeto junta juros, câmbio, crédito, atividade, inflação, emprego e as expectativas do mercado
(Boletim Focus) num **índice de difusão**: a porcentagem dos indicadores antecedentes que estão
piorando. As recessões oficiais do CODACE/FGV servem de gabarito para ver se o sinal funciona.

> **Funciona?** Testado contra as 3 recessões do CODACE entre 2004 e 2023
> (`mart_validacao_sinal`), o índice **identifica bem a recessão em curso** (AUC 0,81), mas
> **antecipa pouco**: AUC 0,67 com 3 meses de antecedência, 0,60 com 6 e 0,49 (moeda) com 12.
> A versão por intensidade (z-score) não superou a contagem simples. Detalhes e próximos
> passos no [ADR 0006](docs/adr/0006-validacao-do-sinal.md).
>
> **Como o cálculo funciona, passo a passo e com exemplo real:** [docs/metodologia.md](docs/metodologia.md).

## Como rodar

Requisitos: [uv](https://docs.astral.sh/uv/) e internet (para as APIs do BCB e do IBGE). O uv
instala o Python 3.12 sozinho; o dbt ainda não suporta versões mais novas.

```powershell
uv sync --extra dev
uv run pulso atualizar --abrir
```

O `atualizar` faz tudo em sequência:

1. busca os dados novos do BCB (SGS e Focus) e do IBGE (SIDRA) e grava em `data/lake/`;
2. roda o `dbt build` no DuckDB (`data/warehouse/pulso.duckdb`), com os testes de qualidade;
3. gera o painel em `dashboard/build/index.html` e, com `--abrir`, abre no navegador.

Se algum teste do dbt falhar, o painel não é regerado e continua mostrando a última versão boa.
A primeira execução baixa o histórico desde 2000 e leva alguns minutos; as seguintes só buscam o
que mudou. Não há agendamento: rode o comando quando quiser dados novos. O Focus sai às segundas.

Para recomeçar do zero, apague a pasta `data/`.

## Arquitetura

```mermaid
flowchart LR
    subgraph Fontes
        SGS[BCB SGS<br/>9 séries]
        SIDRA[IBGE SIDRA<br/>PIB trimestral]
        FOCUS[BCB Focus<br/>4 indicadores]
    end
    subgraph Lake["data/ (local)"]
        LAND[(landing<br/>Parquet append-only)]
        WH[(warehouse<br/>DuckDB)]
    end
    SGS & FOCUS & SIDRA -->|pulso atualizar<br/>incremental + janela de revisão| LAND
    LAND -->|dbt build| BRONZE[bronze<br/>staging] --> SILVER[silver<br/>versões, períodos] --> GOLD[gold<br/>tendências, difusão, risco]
    GOLD --- WH
    GOLD -->|pulso painel| PAINEL[Painel HTML estático]
```

| Camada | Local (como roda hoje) | AWS (opcional, não aplicado) |
|---|---|---|
| Orquestração | `pulso atualizar`, à mão | Airflow no MWAA Serverless + EventBridge Scheduler (roadmap) |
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

## Comandos

```powershell
uv run pulso atualizar --abrir                      # tudo: ingestão + dbt build + painel
uv run pulso ingerir --fonte bcb_sgs                # só a ingestão, de uma fonte
uv run pulso ingerir --inicio 2018-01-01            # primeira carga com histórico mais curto
uv run pulso transformar --select +mart_risco_recessao   # só o dbt
uv run pulso painel --abrir                         # só regera o painel
uv run pytest -q; uv run ruff check .               # testes e lint
```

Rodar de novo é seguro. A ingestão retoma da última data vista (`data/lake/_estado/`), relê só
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
- **`fct_observacao_historico`**: todas as versões de cada ponto, com `vigente_desde` e
  `vigente_ate`, a base para o backtest honesto.

## Estrutura

```
src/pulso/            ingestão (fontes/, lake.py, ingestao.py) e CLI
dbt/                  projeto dbt (models/, seeds/, macros/, tests/)
airflow/dags/         DAG semanal (referência; não roda no Windows sem Docker/WSL)
dashboard/build/      painel gerado (ignorado pelo git); template em src/pulso/painel.html
infra/terraform/      opcional, não aplicado (ADR 0007)
  bootstrap/          bucket do state (conta management)
  organization/       Organization, OUs, contas, SCPs, orçamentos, OIDC do Terraform
  modules/workload_baseline/   lake, Glue, Athena, OIDC do pipeline, orçamento por conta
  envs/{dev,qa,prod}/          instâncias do módulo em cada conta
.github/workflows/    ci.yml; terraform.yml (dev → qa → prod, só disparado à mão)
docs/                 ADRs e roadmap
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

- Ingestão de 9 séries SGS e 4 indicadores Focus, desde 2000 (Focus desde 2010), e do PIB trimestral do IBGE (SIDRA 5932) por setor e componente da demanda, desde 1996
- `dbt build`: 3 seeds, 19 modelos e 59 testes passando
- Idempotência: uma segunda execução não cria versões duplicadas
- Painel HTML com tendências, PIB, Focus e risco de recessão com faixas (`pulso atualizar`)
- Testes unitários das fontes e da lógica incremental

O Terraform e o workflow de deploy estão escritos e validados, mas não foram aplicados: a AWS é
opcional. O que falta está no [roadmap](docs/roadmap.md).

## Fontes dos dados

- [IBGE — SIDRA, tabela 5932](https://sidra.ibge.gov.br/tabela/5932) (Contas Nacionais Trimestrais)
- [Banco Central — SGS](https://www3.bcb.gov.br/sgspub/) e
  [Expectativas de Mercado (Focus)](https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/aplicacao#!/recursos)
- [CODACE/FGV IBRE](https://portalibre.fgv.br/codace): datação dos ciclos de negócios brasileiros

Os dados são públicos. Este projeto não é afiliado a nenhuma dessas instituições.
