-- Visão bitemporal das séries do catálogo (SGS, Ipeadata e séries do SIDRA em dim_serie):
-- uma linha por *versão* de cada observação.
-- Como a landing é append-only, cada ingestão traz o valor conhecido naquele momento.
-- Uma versão nova só nasce quando o valor muda (ex.: o IBGE revisou o PIB);
-- reingerir o mesmo valor não cria nada, o que torna o pipeline idempotente.

with landing as (
    select serie_id, data_referencia, valor, ingerido_em
    from {{ ref('stg_bcb__sgs') }}

    union all

    select serie_id, data_referencia, valor, ingerido_em
    from {{ ref('stg_ipeadata') }}

    union all

    -- codigo_origem do SIDRA: tabela/variavel/classificacao/categoria
    select
        s.serie_id,
        x.periodo as data_referencia,
        x.valor,
        x.ingerido_em
    from {{ ref('stg_ibge__sidra') }} as x
    inner join {{ ref('dim_serie') }} as s
        on s.fonte = 'ibge_sidra'
        and split_part(s.codigo_origem, '/', 1) = x.tabela
        and split_part(s.codigo_origem, '/', 2) = x.variavel
        and split_part(s.codigo_origem, '/', 4) = x.categoria
),

ordenado as (
    select
        serie_id,
        data_referencia,
        valor,
        ingerido_em,
        lag(valor) over (
            partition by serie_id, data_referencia
            order by ingerido_em
        ) as valor_anterior
    from landing
),

mudancas as (
    select *
    from ordenado
    where valor_anterior is null or valor <> valor_anterior
)

select
    serie_id,
    data_referencia,
    valor,
    ingerido_em as vigente_desde,
    lead(ingerido_em) over (
        partition by serie_id, data_referencia
        order by ingerido_em
    ) as vigente_ate
from mudancas
