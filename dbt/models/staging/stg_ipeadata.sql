select
    cast(serie_id as varchar) as serie_id,
    cast(codigo_origem as varchar) as codigo_origem,
    cast(data_referencia as date) as data_referencia,
    cast(valor as double) as valor,
    cast(ingerido_em as timestamp) as ingerido_em
from {{ source('landing', 'ipeadata') }}
