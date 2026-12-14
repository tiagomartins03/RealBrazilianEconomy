-- Dois resumos dos indicadores antecedentes em cada mês:
--
-- 1. Difusão: quantos % estão piorando. Simples de explicar, mas trata uma piora
--    marginal igual a um colapso.
-- 2. Intensidade: média da variação padronizada (z-score) ajustada pela polaridade,
--    com sinal trocado para que "maior = pior", como na difusão. Cada série é limitada
--    a ±{{ var('limite_intensidade') }} desvios para um choque isolado (ex.: 2020) não dominar o índice.
{%- set limite = var('limite_intensidade') %}

with avaliadas as (
    select
        periodo,
        avaliacao,
        -1 * greatest(
            least(variacao_padronizada * polaridade, {{ limite }}),
            -{{ limite }}
        ) as piora_padronizada
    from {{ ref('mart_tendencias') }}
    where tipo_indicador = 'antecedente'
        and avaliacao is not null
)

select
    periodo,
    count(*) as indicadores_avaliados,
    sum(case when avaliacao = 'piorando' then 1 else 0 end) as indicadores_piorando,
    sum(case when avaliacao = 'melhorando' then 1 else 0 end) as indicadores_melhorando,
    100.0 * sum(case when avaliacao = 'piorando' then 1 else 0 end) / count(*) as indice_difusao,
    avg(piora_padronizada) as indice_intensidade
from avaliadas
group by periodo
having count(*) >= 3
