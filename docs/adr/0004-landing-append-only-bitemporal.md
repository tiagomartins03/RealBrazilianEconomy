# ADR 0004 — Landing append-only e versões derivadas no dbt (em vez de snapshots)

**Status:** aceito · **Data:** 2026-12

## Contexto

Dados econômicos são **revisados**. O PIB de um trimestre muda nas divulgações seguintes, e o
IBC-Br é reestimado todo mês. Para avaliar honestamente um indicador de recessão, é preciso
responder: *"o que se sabia sobre o PIB de 2015-T1 no dia 2015-06-01?"*. Se o backtest usar o
valor revisado de hoje, ele "vê o futuro" e parece melhor do que é.

O caminho comum no dbt seria usar `snapshot`. Mas o snapshot só registra o que mudou entre
duas execuções do dbt. Se o pipeline ficar parado por um mês, as revisões desse período se perdem.

## Decisão

1. A ingestão **nunca sobrescreve**. Cada execução grava um arquivo novo
   `landing/<fonte>/<serie>__<timestamp>.parquet`, e cada linha leva o `ingerido_em`.
2. A ingestão busca de novo uma **janela de revisão** (15 dias para séries diárias, 400 dias
   para mensais e 3 anos para trimestrais), e não só os dados novos. Assim as revisões entram no landing.
3. O dbt reconstrói as versões a partir do landing (`int_obs_versoes`): ordena por `ingerido_em`
   e mantém uma linha só quando o valor mudou, com `vigente_desde` e `vigente_ate`.

## Consequências

- **O histórico é reprocessável.** Apagar o warehouse e rodar `dbt build` recria tudo, versões
  incluídas. Isso não é possível com snapshots.
- **Idempotência verificada.** Rodar a ingestão duas vezes sem mudanças na fonte gera arquivos
  novos, mas nenhuma versão nova, porque o valor não mudou.
- **Consultas point-in-time** viram um filtro simples:
  `where vigente_desde <= :data and (vigente_ate > :data or vigente_ate is null)`.
- **O landing cresce sem parar.** Com o volume do BCB isso é desprezível (KBs por semana).
  Se crescer, dá para compactar os arquivos antigos por série sem perder informação.
- A primeira carga só tem uma versão de cada ponto. O histórico de revisões começa a se acumular
  a partir da primeira execução, o que é uma limitação inerente às fontes que não publicam
  vintages. Para o PIB, o IBGE publica as vintages, o que fica como melhoria futura.
