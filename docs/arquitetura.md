# Arquitetura

Como os dados saem das APIs públicas e chegam ao painel, e por que cada peça é como é. As
decisões com trade-offs relevantes estão registradas nos [ADRs](adr/).

## Visão geral

```mermaid
flowchart LR
    subgraph Fontes["APIs públicas"]
        SGS[BCB SGS<br/>juros, câmbio, crédito, IBC-Br,<br/>dívidas, CAGED, estatais]
        FOCUS[BCB Focus<br/>expectativas]
        SIDRA[IBGE SIDRA<br/>PIB, PIM, PMC, PMS]
        IPCA[IBGE SIDRA 7060/7062<br/>IPCA e IPCA-15 por item]
        IPEA[Ipeadata<br/>Novo CAGED, Ibovespa, juros futuros]
    end
    subgraph Orquestração
        CLI[pulso atualizar]
        AF[Airflow 3<br/>semanal e CAGED diário]
    end
    subgraph Lake["data/ (disco local)"]
        LAND[(landing<br/>Parquet append-only)]
        EST[(_estado<br/>marcas d'água)]
        WH[(DuckDB<br/>bronze · silver · gold)]
    end
    Fontes -->|ingestão incremental<br/>+ janela de revisão| LAND
    LAND --- EST
    LAND -->|dbt build<br/>23 modelos, 80 testes| WH
    WH -->|pulso painel| HTML[Painel HTML<br/>estático]
    CLI -.dispara.-> LAND
    AF -.dispara.-> LAND
```

O pipeline tem três etapas, e cada uma pode rodar sozinha:

| Etapa | Comando | O que faz |
|---|---|---|
| Ingestão | `pulso ingerir` | Busca o que há de novo em cada API e grava arquivos Parquet na landing |
| Transformação | `pulso transformar` | Roda `dbt build`: seeds, modelos e testes de qualidade no DuckDB |
| Publicação | `pulso painel` | Consulta as tabelas gold e gera o HTML com os dados embutidos |

O `pulso atualizar` roda as três em sequência. Se algum teste do dbt falhar, o painel **não** é
regerado e continua mostrando a última versão boa.

## Componentes

```
src/pulso/
  cli.py            linha de comando (argparse): atualizar, ingerir, transformar, executar, painel
  config.py         configuração por variáveis de ambiente (PULSO_*), com padrões locais
  http.py           sessão HTTP com retentativas (5 tentativas, backoff exponencial, 429/5xx)
  lake.py           leitura e escrita no lake (pyarrow.fs)
  catalogo.py       lê o seed dim_serie.csv e diz quais séries cada fonte deve buscar
  ingestao.py       orquestra as fontes, as marcas d'água e a janela de revisão
  caged.py          compara o CAGED do Ipeadata com o do MTE e fica com o mais novo
  calendario.py     agenda de divulgação de cada fonte (última e próxima data)
  fontes/           um módulo por API: monta a URL, pagina e converte para tabela pyarrow
    bcb_sgs.py      Sistema Gerenciador de Séries do Banco Central (consultas em janelas de 10 anos)
    bcb_focus.py    Expectativas de Mercado (OData, paginado)
    ibge_sidra.py   API de agregados do IBGE (tabela/variável/classificação/categoria)
    ibge_ipca.py    IPCA e IPCA-15 com toda a árvore de grupos, itens e subitens
    ipeadata.py     API OData do Ipeadata
    mte_caged.py    microdados do Novo CAGED no FTP do MTE
  transformacao.py  chama o dbt em processo (dbtRunner) com o ambiente certo
  painel.py         consultas SQL nas tabelas gold → JSON embutido no template
  painel.html       template do painel (HTML + CSS + JavaScript + ECharts)
dbt/                projeto dbt (models, seeds, macros, testes)
airflow/dags/       DAGs pulso_semanal e caged_diario
Dockerfile, compose.yaml   imagens e serviços Docker
infra/terraform/    código de infraestrutura, não aplicado
```

## Ingestão

### Incremental com janela de revisão

Cada série guarda uma **marca d'água**: a última data recebida. A execução seguinte não começa
nessa data, e sim um pouco antes, para capturar os valores que os órgãos revisam:

| Frequência | Volta | Por quê |
|---|---|---|
| Diária (D) | 15 dias | correções pontuais |
| Semanal (S) | 21 dias | o Focus reprocessa coletas recentes |
| Mensal (M) | 400 dias | CAGED e IBC-Br revisam meses anteriores. Exceção: `caged_estoque_dessaz` e `pib_trimestral` são buscadas inteiras, porque o ajuste sazonal refaz a série toda |
| Trimestral (T) | 3 anos | o IBGE revisa vários trimestres do PIB |

Na primeira execução, a busca começa em `PULSO_INICIO_HISTORICO` (padrão: 2000-01-01).

As marcas ficam em `data/lake/_estado/marcas_dagua/<fonte>.json`, **um arquivo por fonte**. No
Airflow, as fontes são ingeridas em paralelo. Com um arquivo único, duas tarefas leriam o mesmo
conteúdo e a última a gravar apagaria as marcas da outra
([ADR 0008](adr/0008-docker-e-airflow-local.md)).

### Landing append-only

Cada execução grava **arquivos novos** (`landing/<fonte>/<id>__<carimbo>.parquet`) com a coluna
`ingerido_em`, e nada é sobrescrito. Assim, o histórico de revisões fica preservado de graça: se o
IBGE revisar o PIB de 2025, as duas versões estão na landing, e o dbt decide qual vale em cada
momento ([ADR 0004](adr/0004-landing-append-only-bitemporal.md)).

Rodar duas vezes no mesmo dia não duplica nada no resultado. A camada silver só mantém as versões
em que o valor de fato mudou.

### Resiliência

- **Retentativas:** cada requisição tenta até 5 vezes, com espera crescente, em erros 429 e 5xx,
  e tem timeout de 60 segundos.
- **Estado parcial:** o estado é gravado após cada fonte. Se o IBGE cair, o que veio do Banco
  Central não se perde.
- **Ipeadata fora do ar:** o CAGED vem do MTE, e o Ibovespa e os juros ficam para a execução seguinte.
  Só a primeira carga depende do Ipeadata, que tem o histórico do CAGED.
- **Airflow:** cada tarefa tem mais 2 tentativas, com 10 minutos de intervalo.

## Transformação (dbt)

O dbt roda sobre DuckDB, um banco analítico em um único arquivo
(`data/warehouse/pulso.duckdb`). A camada bronze lê os Parquet da landing diretamente, sem
cópia.

### Camadas

```mermaid
flowchart LR
    subgraph bronze["bronze (views)"]
        SGS[stg_bcb__sgs]
        IPEA[stg_ipeadata]
        SIDRA[stg_ibge__sidra]
        FOC[stg_bcb__focus]
        IPCA[stg_ibge__ipca]
    end
    subgraph silver["silver (tabelas)"]
        VER[int_obs_versoes]
        PER[int_obs_periodo]
        FUV[int_focus_ultima_versao]
        FSE[int_focus_series]
        SVE[int_sidra_versoes]
        ROT[int_validacao_rotulos]
    end
    subgraph gold["gold (tabelas)"]
        FCT[fct_observacao<br/>fct_observacao_historico]
        TEN[mart_tendencias]
        DIF[mart_indice_difusao]
        RIS[mart_risco_recessao]
        VAL[mart_validacao_sinal]
        ROC[mart_roc] --> FAI[mart_faixas_risco]
        ATI[mart_atividade]
        PIB[mart_pib]
        INF[mart_inflacao]
        EXP[mart_focus_expectativas]
    end
    SGS & IPEA & SIDRA --> VER --> FCT
    FOC --> FUV --> FSE
    VER & FSE --> PER --> TEN --> DIF --> RIS --> ROT
    ROT --> VAL & ROC
    PER --> ATI
    FUV --> EXP
    SIDRA --> SVE --> PIB
    IPCA --> INF
```

O `mart_risco_recessao` gera os rótulos de validação (`int_validacao_rotulos`), que cruzam cada
mês com as recessões do CODACE em cada horizonte. Por isso uma tabela silver vem depois de uma
gold nesse ramo.

| Camada | Schema | Materialização | Papel |
|---|---|---|---|
| Staging | `bronze` | view | tipos e nomes padronizados, um modelo por fonte |
| Intermediate | `silver` | tabela | versões deduplicadas, grade mensal, rótulos de validação |
| Marts | `gold` | tabela | o que o painel consome |

### Seeds (tabelas de referência versionadas no git)

| Seed | Conteúdo |
|---|---|
| `dim_serie` | o catálogo: 42 séries com fonte, código, frequência, unidade, pilar, polaridade, tipo e explicação para leigos |
| `dim_atividade` | linhas e ordem da tabela de atividade |
| `dim_pib_componente` | setores e componentes da demanda do PIB |
| `codace_recessoes` | datas oficiais das recessões brasileiras desde 1995 |
| `metas_inflacao` | meta e tolerância do CMN por ano |

### Marts

| Mart | Grão | O que calcula |
|---|---|---|
| `fct_observacao` | série × data | valor vigente de cada ponto |
| `fct_observacao_historico` | série × data × versão | todas as versões, com `vigente_desde` e `vigente_ate` |
| `mart_tendencias` | série × mês | média móvel, variação, padronização pelo desvio histórico **até aquele mês** e avaliação (melhorando, piorando) |
| `mart_indice_difusao` | mês | % dos antecedentes piorando e intensidade média |
| `mart_risco_recessao` | mês | os índices suavizados (3 meses), a contagem de sinais e a marcação de recessão |
| `mart_validacao_sinal` | índice × horizonte | AUC contra o CODACE com 0, 3, 6 e 12 meses de antecedência |
| `mart_roc`, `mart_faixas_risco` | índice × corte | curva ROC e os cortes de atenção e alto |
| `mart_atividade` | série × mês/trimestre | variação dessazonalizada mensal e trimestral |
| `mart_inflacao` | índice × categoria × mês | variação no mês, no ano e em 12 meses, peso e impacto em p.p. |
| `mart_pib` | componente × trimestre | as 4 taxas oficiais do PIB |
| `mart_focus_expectativas` | indicador × data de coleta | mediana para o ano corrente e o seguinte |

### Sem olhar o futuro

Toda padronização usa só o que se sabia **até aquele mês** (janela expansiva). O desvio padrão de
2010 não usa dados de 2020. Sem isso, a validação contra o CODACE seria otimista demais. O teste
`assert_sem_observacao_futura` complementa essa regra: nenhuma observação pode ter data de
referência no futuro.

### Testes de qualidade

São 80 testes que rodam em todo `dbt build`. Se um falhar, o painel não é publicado.

- **Genéricos:** `unique`, `not_null`, `accepted_values`, `relationships` e o teste próprio
  `unique_combination` (chave composta).
- **Singulares:**
  - `assert_faixas_em_ordem`: o corte de atenção fica abaixo do corte alto;
  - `assert_um_corte_otimo_por_curva`: há um único corte ótimo por curva;
  - `assert_sem_observacao_futura`.

### Histórico de revisões

`fct_observacao_historico` permite perguntar "o que se sabia em tal data?". Isso é a base para
um backtest honesto, que use só os dados disponíveis em cada momento, e para auditar quanto o
IBGE revisou o PIB.

## Painel

`painel.py` roda um conjunto de consultas SQL (`CONSULTAS`) nas tabelas gold, converte o
resultado em JSON e o injeta no template `painel.html`, no lugar do marcador
`/*__DADOS__*/null`. O resultado é um arquivo autossuficiente.

- **Abas:** Indicadores, Desempenho e Estatais ficam no mesmo arquivo e abrem pelo endereço
  (`#desempenho`, `#estatais`). Só os gráficos da aba aberta são desenhados.
- **Gráficos:** ECharts 5 com renderizador SVG e localidade `PT-BR` registrada.
- **Tooltips próprios** nas tabelas, com explicações vindas do campo `explicacao` do `dim_serie`.
- **Itens do IPCA compactados:** cerca de 900 categorias × 80 meses viram listas indexadas
  (`compactar_itens_inflacao`) para caberem no HTML sem pesar demais. O arquivo final tem uns
  5 MB.
- **Tema claro e escuro** por variáveis CSS, seguindo o sistema operacional.

## Orquestração

| Modo | Como | Quando usar |
|---|---|---|
| Local | `uv run pulso atualizar` | o modo oficial ([ADR 0007](adr/0007-execucao-local-como-padrao.md)) |
| Docker | `docker compose run --rm pulso` | sem Python na máquina |
| Airflow | `docker compose --profile airflow up -d` | atualização automática toda terça |

### DAG `pulso_semanal`

```mermaid
flowchart LR
    subgraph ingerir["ingerir (5 tarefas em paralelo)"]
        A[bcb_sgs]
        B[bcb_focus]
        C[ibge_sidra]
        D[ibge_ipca]
        E[ipeadata]
    end
    ingerir --> T[transformar<br/>dbt build] --> P[gerar_painel]
```

- **Agenda:** terças, 12h UTC (9h em Brasília), um dia depois do Focus. `catchup=False`,
  uma execução por vez.
- **Ambiente isolado:** dbt e Airflow exigem versões incompatíveis das mesmas bibliotecas.
  Na imagem Docker, o projeto fica num ambiente virtual próprio (`/opt/pulso-venv`), e cada
  tarefa roda nele via `@task.external_python`. Fora do Docker, as tarefas viram `@task` comuns.
- **Airflow em modo `standalone`:** API/UI, scheduler, dag-processor e triggerer num contêiner,
  com `LocalExecutor` e Postgres. Usa uns 1,4 GB de RAM.

### DAG `caged_diario`

Roda nos dias úteis, 20h UTC (17h em Brasília). Compara o CAGED do Ipeadata com o do MTE, busca o
Ibovespa e os juros futuros e, se houver dado novo, grava, roda o `dbt build` e refaz o painel. Sem novidade, para na comparação. Ela carrega
no CI, mas ainda não foi executada no Airflow.

### Imagens Docker

O `Dockerfile` tem dois alvos, construídos a partir do mesmo `uv.lock`:

| Alvo | Base | Uso |
|---|---|---|
| `pulso` | `python:3.12-slim` | CLI do pipeline |
| `airflow` | `apache/airflow:3.4.1-python3.12` | Airflow + o projeto num venv separado |

As duas rodam com o mesmo usuário (uid 50000, grupo 0) e montam `data/` e `dashboard/build/` do
disco. Assim, a execução local e a do Docker compartilham o lake e o painel.

## Integração contínua

O GitHub Actions (`.github/workflows/ci.yml`) roda em todo push e pull request:

| Job | O que valida |
|---|---|
| `python-dbt` | lint (ruff), testes (pytest) e o **pipeline de ponta a ponta** contra as APIs reais desde 2018, publicando o painel como artefato |
| `dag-airflow` | as DAGs importam no Airflow 3 mais recente, sem catchup e com retentativas |
| `docker` | o `compose.yaml` é válido e a imagem `pulso` constrói e roda |
| `terraform` | `fmt` e `validate` de todos os módulos |
