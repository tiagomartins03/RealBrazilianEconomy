# ADR 0007 — Execução local como modo principal

**Status:** aceito · **Data:** 2026-12

## Contexto

O volume é pequeno (cerca de 14 MB de dados, `dbt build` em poucos segundos), então a nuvem não
resolve nenhum problema de escala e só acrescentaria custo e contas para administrar. Orquestrar com
Airflow exige Docker ou WSL no Windows, o que pesa numa máquina de 8 GB.

## Decisão

1. **O modo local é o oficial.** Um comando faz tudo: `pulso atualizar` busca os dados novos,
   roda o `dbt build` (com os testes de qualidade) e gera o painel. Se algum teste falhar, o
   painel não é regerado e continua mostrando a última versão boa.
2. **Sem agendamento.** A atualização é feita à mão, quando se quer ver os dados novos. O Focus
   sai às segundas, então terça ou depois é um bom momento.
3. **A DAG do Airflow fica como referência** de como o pipeline seria orquestrado. O CI continua
   validando que ela importa sem erro.

## Consequências

- Rodar o projeto exige só o `uv` e internet para as APIs do BCB e do IBGE. Nenhuma conta na nuvem.
- Tudo fica em `data/` (landing em Parquet + `pulso.duckdb`). Para recomeçar do zero, basta apagar
  essa pasta: a próxima execução refaz a carga histórica.
- Sem agendamento, o painel só fica tão atual quanto a última vez em que se rodou o comando. A
  data da última atualização aparece no próprio painel.
