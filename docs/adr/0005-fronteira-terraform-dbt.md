# ADR 0005 — O que é do Terraform e o que é do dbt

**Status:** aceito · **Data:** 2026-12

## Contexto

Terraform e dbt-athena podem criar tabelas no Glue. Se os dois gerenciarem o mesmo objeto, um
desfaz o trabalho do outro: o `terraform plan` passa a mostrar drift a cada `dbt run`.

## Decisão

| Dono | Objetos | Critério |
|---|---|---|
| **Terraform** | Contas, OUs, SCPs, orçamentos, buckets, workgroup do Athena, databases Glue, tabelas do **landing**, roles IAM, OIDC | Existe antes de qualquer dado; muda raramente; o schema vem do código Python de ingestão |
| **dbt** | Todas as tabelas e views de bronze, silver e gold, e os seeds | O schema nasce do SQL e muda a cada PR |

Regra prática: **se o schema está num `.sql`, é do dbt; se está num `.py` ou é infraestrutura,
é do Terraform.**

## Consequências

- O schema das tabelas do landing aparece duas vezes: em `src/pulso/fontes/*.py` (pyarrow) e em
  `infra/terraform/modules/workload_baseline/catalogo.tf`. Um teste que compara os dois está no
  roadmap. Por enquanto, um comentário em cada lado aponta para o outro.
- A role de deploy do pipeline pode criar e alterar tabelas Glue, porque o dbt precisa disso, mas
  não pode apagar objetos do `landing/` no S3. O histórico fica protegido até do próprio pipeline.
