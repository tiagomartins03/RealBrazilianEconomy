-- Uma linha por indicador, data de coleta e ano de referência: a ingestão mais recente.
with numerado as (
    select
        *,
        row_number() over (
            partition by indicador, data_coleta, ano_referencia
            order by ingerido_em desc
        ) as ordem
    from {{ ref('stg_bcb__focus') }}
)

select
    indicador,
    data_coleta,
    ano_referencia,
    mediana,
    media,
    desvio_padrao,
    minimo,
    maximo,
    respondentes
from numerado
where ordem = 1
