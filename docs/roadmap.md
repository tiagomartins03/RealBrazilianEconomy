# Roadmap

Estado em dezembro de 2026. As fases estão na ordem em que fazem sentido. Cada uma pode virar um PR
com um resultado visível.

## Fase 0: fundação local ✅

- [x] Ingestão BCB SGS (9 séries) e Focus (4 indicadores), incremental, com janela de revisão
- [x] PIB trimestral do IBGE (SIDRA 5932): 4 taxas × PIB, setores e demanda, com histórico de revisões
- [x] Landing append-only com `ingerido_em` e versões reconstruídas no dbt ([ADR 0004](adr/0004-landing-append-only-bitemporal.md))
- [x] dbt: staging → intermediate → marts, com 59 testes
- [x] Índice de difusão + recessões CODACE como referência
- [x] DAG Airflow (TaskFlow, compatível com Airflow 2 e 3)
- [x] Painel HTML estático gerado a partir dos marts gold (`pulso painel`)
- [x] Terraform: Organization, SCPs, orçamentos, OIDC e baseline por ambiente (escrito, ainda não aplicado)
- [x] CI: lint, testes, pipeline de ponta a ponta, `terraform validate`
- [x] `pulso atualizar`: ingestão + dbt + painel num comando; local como modo oficial ([ADR 0007](adr/0007-execucao-local-como-padrao.md))
- [x] Docker: imagem do pipeline e Airflow 3 local com a DAG semanal ([ADR 0008](adr/0008-docker-e-airflow-local.md))

## Fase 1: subir na AWS (opcional)

> As fases 1, 2 e 5 só valem se o projeto for para a nuvem. Hoje ele roda localmente
> ([ADR 0007](adr/0007-execucao-local-como-padrao.md)), e as fases 3 e 4 não dependem delas.

- [ ] Aplicar `bootstrap` → `organization` → `envs/dev` (ver README, seção "Opcional: deploy na AWS")
- [ ] Rodar `pulso executar` contra dev com `DBT_TARGET=dev` e corrigir diferenças de dialeto
- [ ] Teste que compara o schema pyarrow do landing com as colunas do `catalogo.tf` ([ADR 0005](adr/0005-fronteira-terraform-dbt.md))
- [ ] Workflow `pipeline.yml`: ingestão + `dbt build` semanal via OIDC (`github-deploy-<amb>`)

## Fase 2: orquestração serverless (opcional)

- [ ] Publicar a imagem `pulso` do `Dockerfile` no ECR e rodá-la como task ECS Fargate Spot
- [ ] Trocar as tasks Python do DAG por `EcsRunTaskOperator`
- [ ] Rodar o DAG no MWAA Serverless, disparado pelo EventBridge Scheduler toda terça
      (o Focus sai na segunda)
- [ ] Task semanal de manutenção Iceberg: `OPTIMIZE ... REWRITE DATA USING BIN_PACK` e `VACUUM`
- [ ] Alerta de falha (SNS → e-mail)

## Fase 3: mais sinais

| Fonte | O que entra | Por que é difícil |
|---|---|---|
| IBGE SIDRA | Produção industrial (PIM), varejo (PMC), serviços (PMS); vintages antigas do PIB | Tabelas diferentes por pesquisa; o conector da 5932 já existe |
| Novo CAGED | Saldo de empregos formais por mês | Arquivos grandes (FTP) → Fargate |
| Receita Federal (CNPJ) | Abertura e fechamento de empresas por mês | ~5 GB zipados → Fargate + particionamento |
| ONS | Carga de energia (proxy de atividade em tempo quase real) | Série diária, boa para nowcasting |
| Tesouro Nacional | Curva de juros (inclinação 10a–1a: inversão antecede recessões) | Montar a curva a partir dos títulos |
| ABECIP / FipeZap | Financiamento imobiliário e preço de imóveis | Planilhas sem API |

- [ ] Deflacionar as concessões de crédito pelo IPCA (hoje estão em R$ correntes)
- [x] Cronologia oficial do CODACE de 1995 em diante no seed `codace_recessoes`
- [x] Produção industrial (PIM-PF): bens de capital e duráveis como antecedentes de atividade real
- [ ] Confiança da indústria e do consumidor (FGV): sem API aberta; avaliar acesso ao FGV Dados
- [ ] Expedição de papelão ondulado (Empapel) e horas trabalhadas (CNI): só planilhas/PDF
- [ ] Inclinação da curva de juros (DI longo − DI curto): o antecedente mais citado na literatura

## Fase 4: horizonte de recessão

- [x] Teste de antecedência por horizonte (0/3/6/12 meses) com AUC: `mart_validacao_sinal`
- [x] Índice de intensidade (z-score ajustado pela polaridade) comparado à difusão
- [ ] Backtest **point-in-time** usando `fct_observacao_historico`: o índice de cada mês
      calculado só com o que se sabia naquele mês (hoje usa os valores já revisados)
- [ ] Modelo logístico/probit, só depois de haver antecedentes que de fato antecipem
      (ver [ADR 0006](adr/0006-validacao-do-sinal.md)); validação deixando uma recessão de fora por vez
- [ ] Página no painel com a probabilidade e o desempenho histórico

## Fase 5: painel público (opcional)

- [ ] `pulso painel` lendo do Athena (via `pyathena`/`awswrangler`) no CI após o `dbt build` de prod
- [ ] S3 privado + CloudFront com Origin Access Control
- [ ] `dbt docs` publicado junto, com a linhagem
