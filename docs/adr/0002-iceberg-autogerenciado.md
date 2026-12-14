# ADR 0002 — Iceberg autogerenciado (Glue + S3) em vez de S3 Tables

**Status:** aceito · **Data:** 2026-12

## Contexto

As camadas silver e gold precisam de atualizações transacionais (`MERGE`), de time travel e de
evolução de schema. O Apache Iceberg resolve isso. Na AWS há dois jeitos de usá-lo:

| | Iceberg autogerenciado | S3 Tables |
|---|---|---|
| Armazenamento | S3 padrão | Bucket de tabela dedicado |
| Catálogo | Glue Data Catalog | Integração própria (via Lake Formation) |
| Compactação | Você roda `OPTIMIZE` / `VACUUM` | Automática, cobrada por objeto processado |
| Custo fixo | Nenhum | Nenhum, mas a manutenção é cobrada |
| Suporte no dbt-athena | Maduro (`table_type='iceberg'`) | Mais recente |

## Decisão

Usar Iceberg autogerenciado: as tabelas ficam no bucket do lake em `warehouse/`, são
registradas no Glue e criadas pelo dbt-athena com `+table_type: iceberg` (ver `dbt_project.yml`).

## Por quê

- **O volume é pequeno** (MBs por semana). A compactação automática não compensa o custo nem
  a complexidade extra.
- **Manutenção explícita é um bom exercício.** Rodar `OPTIMIZE` e `VACUUM` no DAG mostra que
  você entende o que é small files, snapshots e expiração. Esconder isso num serviço gerenciado
  não mostra nada.
- **Portabilidade.** As tabelas no Glue podem ser lidas por Spark, Trino, DuckDB e Snowflake sem
  passar por nenhuma API exclusiva da AWS.

## O que fica de fora do Iceberg

O **landing** continua sendo Parquet append-only, sem Iceberg, porque:

- cada execução da ingestão grava um arquivo novo e nunca sobrescreve nada;
- é o registro bruto e imutável do que a fonte respondeu e quando respondeu (ver ADR 0004);
- não precisa de `MERGE` nem de transação.

## Consequências

- O DAG vai ganhar uma task semanal de manutenção (`OPTIMIZE ... REWRITE DATA`,
  `VACUUM`). Está no roadmap.
- Localmente o dbt-duckdb ignora `table_type`: as tabelas viram tabelas DuckDB comuns.
  É aceitável, porque a lógica SQL é a mesma (ver ADR 0003).
