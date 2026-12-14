-- Versões de cada número do PIB: o IBGE revisa trimestres antigos a cada divulgação.
-- Mesma lógica de int_obs_versoes: só vira versão nova quando o valor muda.
with ordenado as (
    select
        *,
        lag(valor) over (
            partition by tabela, variavel, categoria, periodo
            order by ingerido_em
        ) as valor_anterior
    from {{ ref('stg_ibge__sidra') }}
),

mudancas as (
    select *
    from ordenado
    where valor_anterior is null or valor <> valor_anterior
)

select
    tabela,
    variavel,
    categoria,
    periodo,
    valor,
    ingerido_em as vigente_desde,
    lead(ingerido_em) over (
        partition by tabela, variavel, categoria, periodo
        order by ingerido_em
    ) as vigente_ate
from mudancas
