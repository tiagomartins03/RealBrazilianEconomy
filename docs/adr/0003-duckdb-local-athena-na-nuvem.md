# ADR 0003 — DuckDB no desenvolvimento local, Athena na nuvem

**Status:** aceito · **Data:** 2026-12

## Contexto

Desenvolver direto contra o Athena tem custo por consulta, depende de credenciais e torna o ciclo
de feedback mais lento. O projeto precisa rodar de ponta a ponta numa máquina comum, sem conta na
nuvem, para que qualquer pessoa consiga reproduzi-lo.

## Decisão

Um único projeto dbt, com dois adapters escolhidos pela variável `DBT_TARGET`:

| Target | Adapter | Lê de | Grava em |
|---|---|---|---|
| `local` (padrão) | dbt-duckdb | `data/lake/landing/**/*.parquet` | `data/warehouse/pulso.duckdb` |
| `dev`/`qa`/`prod` | dbt-athena | `s3://pulso-<amb>-lake-*/landing/` via Glue | Iceberg em `s3://.../warehouse/` |

O código Python é o mesmo nos dois casos. Só muda `PULSO_LAKE_URI`: um caminho local ou `s3://`,
abstraído por `pyarrow.fs` em `src/pulso/lake.py`.

## Como as diferenças ficam isoladas

- **Fontes:** com `meta.external_location`, o dbt-duckdb lê os Parquets direto. No Athena, a
  mesma source aponta para a tabela Glue criada pelo Terraform.
- **Schemas:** a macro `generate_schema_name` gera `bronze/silver/gold` localmente e
  `pulso_<amb>_<camada>` no Athena.
- **Tipos nos seeds:** `column_types` condicionais a `target.type` (`varchar` vs `string`).
- **SQL:** só funções que existem nos dois motores (`date_trunc`, `lag`/`lead`, `stddev_samp`,
  `row_number`). Nada de `QUALIFY` nos modelos, porque o Athena não suporta.

## Consequências

- O CI roda o pipeline inteiro contra as APIs reais em poucos minutos e sem custo.
- O risco é uma diferença de dialeto passar despercebida localmente. A mitigação é o `dbt build`
  em dev (Athena) antes de promover para qa e prod.
