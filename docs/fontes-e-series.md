# Fontes e séries

Todos os dados são públicos e vêm de APIs oficiais, sem chave de acesso. O projeto não é afiliado
a nenhuma das instituições.

## Fontes

| Fonte | Instituição | API | Módulo | O que traz |
|---|---|---|---|---|
| **BCB SGS** | Banco Central | `api.bcb.gov.br/dados/serie/bcdata.sgs.{código}/dados` | `fontes/bcb_sgs.py` | Selic, dólar, crédito, inadimplência, IBC-Br, IPCA agregado, PIB, desemprego, endividamento, estoque do CAGED, resultado das estatais, juros de 12 meses até 2019 |
| **BCB Focus** | Banco Central | Olinda OData, `ExpectativasMercadoAnuais` | `fontes/bcb_focus.py` | medianas das expectativas de PIB, IPCA, Selic e câmbio |
| **IBGE SIDRA** | IBGE | `apisidra.ibge.gov.br/values/t/{tabela}/...` | `fontes/ibge_sidra.py` | PIB trimestral (5932), produção industrial (8887, 8888), varejo (8880, 8881), serviços (5906, 8688) |
| **IBGE IPCA** | IBGE | SIDRA, tabelas 7060 (IPCA) e 7062 (IPCA-15) | `fontes/ibge_ipca.py` | variação, peso e acumulados de cada grupo, subgrupo, item e subitem |
| **Ipeadata** | Ipea | OData v4, `ValoresSerie(SERCODIGO='...')` | `fontes/ipeadata.py` | Novo CAGED: admissões, desligamentos e saldo; Ibovespa (fechamento diário da B3); juros prefixados de 12 meses (Anbima) |
| **MTE** | Ministério do Trabalho | FTP `ftp.mtps.gov.br/pdet/microdados/NOVO CAGED` | `fontes/mte_caged.py` | os mesmos números do Novo CAGED, a partir dos microdados, no dia da divulgação |
| **CODACE** | FGV IBRE | seed `codace_recessoes` (manual) | — | datas oficiais das recessões |
| **Metas de inflação** | CMN | seed `metas_inflacao` (manual) | — | meta e tolerância por ano |

### Quando cada fonte atualiza

A DAG principal roda toda terça. A tabela mostra a cadência de publicação de cada órgão, isto é, quando o
dado novo realmente aparece.

| Indicadores | Frequência | Atraso típico |
|---|---|---|
| Dólar (PTAX), Ibovespa, juros futuros | diária, em dias úteis | 1 dia |
| Meta Selic | diária; muda nas reuniões do Copom (~45 dias) | imediato |
| Boletim Focus | semanal, às segundas | dias |
| IPCA | mensal | ~10 dias após o mês |
| IPCA-15 | mensal | sai no fim do próprio mês |
| PIM, PMC, PMS | mensal | ~5 a 6 semanas |
| Novo CAGED, crédito, inadimplência, desocupação, estatais | mensal | ~1 mês |
| IBC-Br | mensal | ~2,5 meses |
| Endividamento e comprometimento de renda | mensal | ~2 a 3 meses |
| PIB trimestral | trimestral | ~2 meses após o trimestre |
| CODACE | sem calendário | anos depois do fato |

Esses atrasos explicam por que o mês mais recente do risco de recessão começa com menos sinais
avaliados: os indicadores divulgados mais tarde entram nas semanas seguintes.

### Novo CAGED: duas fontes, vale a mais nova

A cada execução, `src/pulso/caged.py` compara o último mês do Ipeadata com o do MTE:

| Situação | O que entra |
|---|---|
| Ipeadata tem mês igual ou mais novo | a série inteira do Ipeadata |
| MTE está na frente | os meses que faltam, somados à série que já se tem, com as revisões dos meses anteriores |
| nenhuma das duas tem novidade | nada é gravado nem baixado |
| uma das fontes está fora do ar | vale a outra |

Os microdados são ~45 MB por mês e só os totais ficam guardados. A conta é `MOV + FOR − EXC`
(declaradas no prazo, mais as atrasadas, menos as excluídas). Conferido em nov/2026 com o sumário
do MTE: mês, acumulado no ano e 12 meses iguais. O estoque de empregos continua vindo do BCB e
pode ficar um mês atrás. O último resultado fica em `data/lake/_estado/caged.json`.

**Datas exatas no painel.** A seção "Frequência de atualização das fontes" mostra a última e a
próxima divulgação de cada indicador (`src/pulso/calendario.py`). A agenda é buscada na ingestão
de cada fonte e salva em `data/lake/_estado/calendario/<fonte>.json`; se a consulta falhar, vale a
última salva.

| Agenda | Origem | Indicadores |
|---|---|---|
| IBGE | `servicodados.ibge.gov.br/api/v3/calendario/{produto}` | IPCA, IPCA-15, PIM, PMC, PMS, PIB, desocupação |
| Banco Central | arquivos `.ics` do [Calendário do BC](https://www.bcb.gov.br/acessoinformacao/calendariobc_ics) | Focus, Copom, IBC-Br, crédito, endividamento, resultado das estatais |
| MTE | data da pasta do mês no FTP | Novo CAGED (próxima: estimada, 30 dias depois) |
| — | último dado recebido | dólar, Ibovespa e juros futuros (próxima: estimada, dia útil seguinte) |

Quando a agenda oficial ainda não traz a próxima data, o painel estima pelo intervalo típico (7, 30
ou 91 dias) e marca como estimativa.

## Catálogo de séries (`dbt/seeds/dim_serie.csv`)

O catálogo é a fonte da verdade do projeto. Cada linha diz de onde buscar a série e como
interpretá-la:

| Coluna | Significado |
|---|---|
| `serie_id` | identificador interno, usado em todo o projeto |
| `fonte`, `codigo_origem` | de onde buscar; no SIDRA, `tabela/variável/classificação/categoria` (ou 6 partes, com uma segunda classificação fixa) |
| `frequencia` | D, S, M ou T; define a janela de revisão |
| `pilar` | juros, externo, crédito, atividade, inflação, emprego |
| `polaridade` | +1 se subir é bom para a economia, −1 se subir é ruim |
| `tipo_indicador` | antecedente, coincidente ou defasado; só os antecedentes entram no risco de recessão |
| `nas_tendencias` | se a série entra na tabela de situação e na análise de tendência |
| `explicacao` | texto para leigos, mostrado nos tooltips do painel |

### Antecedentes (entram no risco de recessão)

| Série (`serie_id`) | Nome | Fonte · código | Freq. | Unidade | Pilar | Subir é | Na análise de tendência |
|---|---|---|---|---|---|---|---|
| `selic_meta` | Meta da taxa Selic | BCB SGS · [432](https://www3.bcb.gov.br/sgspub/consultarvalores/consultarValoresSeries.do?method=consultarValores&optSelecionaSerie=432) | diária | % a.a. | Juros | ruim | sim |
| `dolar_venda` | Dólar americano (venda) | BCB SGS · [1](https://www3.bcb.gov.br/sgspub/consultarvalores/consultarValoresSeries.do?method=consultarValores&optSelecionaSerie=1) | diária | R$/US$ | Setor externo | ruim | sim |
| `concessoes_credito` | Concessões de crédito - total | BCB SGS · [20631](https://www3.bcb.gov.br/sgspub/consultarvalores/consultarValoresSeries.do?method=consultarValores&optSelecionaSerie=20631) | mensal | R$ milhões | Crédito | bom | sim |
| `focus_pib` | Focus: PIB do ano corrente (mediana) | BCB Focus · `PIB Total` | semanal | % a.a. | Atividade | bom | sim |
| `focus_ipca` | Focus: IPCA do ano corrente (mediana) | BCB Focus · `IPCA` | semanal | % | Inflação | ruim | sim |
| `focus_selic` | Focus: Selic no fim do ano corrente (mediana) | BCB Focus · `Selic` | semanal | % a.a. | Juros | ruim | sim |
| `focus_cambio` | Focus: câmbio no fim do ano corrente (mediana) | BCB Focus · `Câmbio` | semanal | R$/US$ | Setor externo | ruim | sim |
| `prod_bens_capital` | Produção industrial - bens de capital (dessaz.) | IBGE SIDRA · [8887/12607/543/129278](https://sidra.ibge.gov.br/tabela/8887) | mensal | índice | Atividade | bom | sim |
| `prod_bens_duraveis` | Produção industrial - bens de consumo duráveis (dessaz.) | IBGE SIDRA · [8887/12607/543/129301](https://sidra.ibge.gov.br/tabela/8887) | mensal | índice | Atividade | bom | sim |
| `ibovespa` | Ibovespa - fechamento | Ipeadata · `GM366_IBVSP366` | diária | pontos | Mercado | bom | não |
| `juros_12m_swap` | Juros de 12 meses - swap DI x pré 360 dias (até set/2019) | BCB SGS · [7806](https://www3.bcb.gov.br/sgspub/consultarvalores/consultarValoresSeries.do?method=consultarValores&optSelecionaSerie=7806) | diária | % a.a. | Juros | ruim | não |
| `juros_12m_ltn` | Juros de 12 meses - taxa prefixada das LTN | Ipeadata · `ANBIMA366_TJTLN12366` | diária | % a.a. | Juros | ruim | não |

O Ibovespa e os juros de 12 meses ficam fora da análise de tendência e do risco de recessão: servem só à aba
Desempenho.

**Por que duas séries de juros.** O Banco Central parou de publicar a taxa de swap em 30/09/2019. A das LTN segue
até hoje, mas as datas dela no Ipeadata estão embaralhadas de 2002 a 2018 (há taxas em fins de semana). O painel
usa o swap até setembro de 2019 e a LTN depois. Em 2019, quando as duas existem e estão corretas, a diferença
média entre elas foi de 0,02 ponto percentual.

### Coincidentes

| Série (`serie_id`) | Nome | Fonte · código | Freq. | Unidade | Pilar | Subir é | Na análise de tendência |
|---|---|---|---|---|---|---|---|
| `ibc_br` | IBC-Br com ajuste sazonal | BCB SGS · [24364](https://www3.bcb.gov.br/sgspub/consultarvalores/consultarValoresSeries.do?method=consultarValores&optSelecionaSerie=24364) | mensal | índice | Atividade | bom | sim |
| `ipca_mensal` | IPCA - variação mensal | BCB SGS · [433](https://www3.bcb.gov.br/sgspub/consultarvalores/consultarValoresSeries.do?method=consultarValores&optSelecionaSerie=433) | mensal | % a.m. | Inflação | ruim | sim |
| `ipca_12m` | IPCA acumulado em 12 meses | BCB SGS · [13522](https://www3.bcb.gov.br/sgspub/consultarvalores/consultarValoresSeries.do?method=consultarValores&optSelecionaSerie=13522) | mensal | % | Inflação | ruim | sim |
| `prod_industria_geral` | Produção industrial - indústria geral (dessaz.) | IBGE SIDRA · [8888/12607/544/129314](https://sidra.ibge.gov.br/tabela/8888) | mensal | índice | Atividade | bom | sim |
| `ibc_br_agropecuaria` | IBC-Br Agropecuária com ajuste sazonal | BCB SGS · [29602](https://www3.bcb.gov.br/sgspub/consultarvalores/consultarValoresSeries.do?method=consultarValores&optSelecionaSerie=29602) | mensal | índice | Atividade | bom | sim |
| `ibc_br_industria` | IBC-Br Indústria com ajuste sazonal | BCB SGS · [29604](https://www3.bcb.gov.br/sgspub/consultarvalores/consultarValoresSeries.do?method=consultarValores&optSelecionaSerie=29604) | mensal | índice | Atividade | bom | sim |
| `ibc_br_servicos` | IBC-Br Serviços com ajuste sazonal | BCB SGS · [29606](https://www3.bcb.gov.br/sgspub/consultarvalores/consultarValoresSeries.do?method=consultarValores&optSelecionaSerie=29606) | mensal | índice | Atividade | bom | sim |
| `prod_industria_transformacao` | Produção industrial - indústria de transformação (dessaz.) | IBGE SIDRA · [8888/12607/544/129316](https://sidra.ibge.gov.br/tabela/8888) | mensal | índice | Atividade | bom | sim |
| `pmc_restrita` | Vendas no varejo restrito - volume (dessaz.) | IBGE SIDRA · [8880/7170/11046/56734](https://sidra.ibge.gov.br/tabela/8880) | mensal | índice | Atividade | bom | sim |
| `pmc_ampliada` | Vendas no varejo ampliado - volume (dessaz.) | IBGE SIDRA · [8881/7170/11046/56736](https://sidra.ibge.gov.br/tabela/8881) | mensal | índice | Atividade | bom | sim |
| `pms_total` | Volume de serviços - total (dessaz.) | IBGE SIDRA · [5906/7168/11046/56726](https://sidra.ibge.gov.br/tabela/5906) | mensal | índice | Atividade | bom | sim |
| `pms_familias` | Volume de serviços prestados às famílias (dessaz.) | IBGE SIDRA · [8688/7168/12355/106869/11046/56726](https://sidra.ibge.gov.br/tabela/8688) | mensal | índice | Atividade | bom | sim |
| `caged_admissoes` | Novo CAGED - admissões | Ipeadata · `CAGED12_ADMISNAJU12` | mensal | pessoas | Emprego | bom | não |
| `caged_desligamentos` | Novo CAGED - desligamentos | Ipeadata · `CAGED12_DESLIGNAJU12` | mensal | pessoas | Emprego | ruim | não |
| `caged_saldo` | Novo CAGED - saldo de empregos formais | Ipeadata · `CAGED12_SALDONAJU12` | mensal | pessoas | Emprego | bom | não |
| `caged_estoque` | Novo CAGED - estoque de empregos formais | BCB SGS · [28763](https://www3.bcb.gov.br/sgspub/consultarvalores/consultarValoresSeries.do?method=consultarValores&optSelecionaSerie=28763) | mensal | pessoas | Emprego | bom | não |
| `caged_estoque_dessaz` | Empregos formais - estoque com ajuste sazonal | BCB SGS · [28784](https://www3.bcb.gov.br/sgspub/consultarvalores/consultarValoresSeries.do?method=consultarValores&optSelecionaSerie=28784) | mensal | pessoas | Emprego | bom | não |
| `estatais_nfsp_total` | Estatais - necessidade de financiamento primária - total | BCB SGS · [4645](https://www3.bcb.gov.br/sgspub/consultarvalores/consultarValoresSeries.do?method=consultarValores&optSelecionaSerie=4645) | mensal | R$ milhões | Fiscal | ruim | não |
| `estatais_nfsp_federais` | Estatais - necessidade de financiamento primária - federais | BCB SGS · [4646](https://www3.bcb.gov.br/sgspub/consultarvalores/consultarValoresSeries.do?method=consultarValores&optSelecionaSerie=4646) | mensal | R$ milhões | Fiscal | ruim | não |
| `estatais_nfsp_estaduais` | Estatais - necessidade de financiamento primária - estaduais | BCB SGS · [4647](https://www3.bcb.gov.br/sgspub/consultarvalores/consultarValoresSeries.do?method=consultarValores&optSelecionaSerie=4647) | mensal | R$ milhões | Fiscal | ruim | não |
| `estatais_nfsp_municipais` | Estatais - necessidade de financiamento primária - municipais | BCB SGS · [4648](https://www3.bcb.gov.br/sgspub/consultarvalores/consultarValoresSeries.do?method=consultarValores&optSelecionaSerie=4648) | mensal | R$ milhões | Fiscal | ruim | não |

### Defasados

| Série (`serie_id`) | Nome | Fonte · código | Freq. | Unidade | Pilar | Subir é | Na análise de tendência |
|---|---|---|---|---|---|---|---|
| `pib_trimestral` | PIB trimestral - índice com ajuste sazonal | BCB SGS · [22109](https://www3.bcb.gov.br/sgspub/consultarvalores/consultarValoresSeries.do?method=consultarValores&optSelecionaSerie=22109) | trimestral | índice | Atividade | bom | sim |
| `desocupacao` | Taxa de desocupação (PNAD Contínua) | BCB SGS · [24369](https://www3.bcb.gov.br/sgspub/consultarvalores/consultarValoresSeries.do?method=consultarValores&optSelecionaSerie=24369) | mensal | % | Emprego | ruim | sim |
| `inadimplencia` | Inadimplência da carteira de crédito - total | BCB SGS · [21082](https://www3.bcb.gov.br/sgspub/consultarvalores/consultarValoresSeries.do?method=consultarValores&optSelecionaSerie=21082) | mensal | % | Crédito | ruim | sim |
| `endividamento_familias` | Endividamento das famílias (% da renda de 12 meses) | BCB SGS · [29037](https://www3.bcb.gov.br/sgspub/consultarvalores/consultarValoresSeries.do?method=consultarValores&optSelecionaSerie=29037) | mensal | % da renda | Crédito | ruim | sim |
| `endividamento_familias_ex_hab` | Endividamento das famílias sem crédito habitacional (% da renda de 12 meses) | BCB SGS · [29038](https://www3.bcb.gov.br/sgspub/consultarvalores/consultarValoresSeries.do?method=consultarValores&optSelecionaSerie=29038) | mensal | % da renda | Crédito | ruim | sim |
| `comprometimento_renda` | Comprometimento de renda das famílias com dívidas (dessaz.) | BCB SGS · [29034](https://www3.bcb.gov.br/sgspub/consultarvalores/consultarValoresSeries.do?method=consultarValores&optSelecionaSerie=29034) | mensal | % da renda | Crédito | ruim | sim |
| `comprometimento_renda_ex_hab` | Comprometimento de renda sem crédito habitacional (dessaz.) | BCB SGS · [29035](https://www3.bcb.gov.br/sgspub/consultarvalores/consultarValoresSeries.do?method=consultarValores&optSelecionaSerie=29035) | mensal | % da renda | Crédito | ruim | sim |
| `comprometimento_renda_juros` | Comprometimento de renda com juros (dessaz.) | BCB SGS · [29033](https://www3.bcb.gov.br/sgspub/consultarvalores/consultarValoresSeries.do?method=consultarValores&optSelecionaSerie=29033) | mensal | % da renda | Crédito | ruim | sim |
| `comprometimento_renda_amortizacao` | Comprometimento de renda com amortização (dessaz.) | BCB SGS · [29036](https://www3.bcb.gov.br/sgspub/consultarvalores/consultarValoresSeries.do?method=consultarValores&optSelecionaSerie=29036) | mensal | % da renda | Crédito | ruim | sim |

Admissões, desligamentos, saldo e estoque do CAGED ficam fora da análise de tendência: não têm ajuste
sazonal e são mostrados na seção própria do painel. O estoque com ajuste (`caged_estoque_dessaz`)
também fica fora e serve à comparação entre governos, na aba Desempenho. As séries das estatais só
alimentam a aba Estatais.

## Outros conjuntos

| Conjunto | Origem | Detalhe |
|---|---|---|
| PIB por componente | SIDRA 5932 | 4 taxas × PIB, agropecuária, indústria, serviços, consumo das famílias, governo, investimento, exportações e importações, desde 1996, com todas as revisões |
| IPCA e IPCA-15 por item | SIDRA 7060 e 7062 | ~450 categorias (9 grupos, 19 subgrupos, 51 itens, 377 subitens), desde 2020: variação no mês, no ano e em 12 meses, e peso |

## Como incluir uma série nova

Para as fontes já suportadas, basta uma linha no CSV, sem código novo:

1. Ache o código:
   - **SGS:** busque no [SGS](https://www3.bcb.gov.br/sgspub/) o número da série.
   - **SIDRA:** na página da tabela, anote tabela, variável, classificação e categoria.
   - **Ipeadata:** use o `SERCODIGO`.
2. Adicione a linha em `dbt/seeds/dim_serie.csv`, com polaridade, tipo e uma `explicacao`
   simples.
3. Rode `uv run pulso atualizar`. A ingestão busca o histórico da série nova, e o dbt a inclui
   na análise.

Se a série for **antecedente**, ela passa a compor o risco de recessão. Depois de incluir, confira
em `mart_validacao_sinal` se a nota (AUC) melhorou.

> Se você mudar as **colunas** de um seed (não só as linhas), rode
> `uv run pulso transformar --full-refresh`. Sem isso, o dbt tenta reaproveitar a tabela antiga
> do seed e falha.

Para uma **fonte nova**, os passos são:

1. Escreva um módulo em `src/pulso/fontes/` que monte a URL e devolva uma tabela pyarrow com o
   mesmo esquema das outras: `serie_id`, `codigo_origem`, `data_referencia`, `valor`,
   `ingerido_em`.
2. Registre a função em `INGESTORES` (`ingestao.py`) e o nome em `FONTES_SUPORTADAS`
   (`catalogo.py`).
3. Inclua a fonte em `FONTES` na DAG; um teste garante que as duas listas batem.
4. Crie o `stg_*` no dbt e una ao `int_obs_versoes`.
