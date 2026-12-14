select
    cast(indicador as varchar) as indicador,
    cast(data_coleta as date) as data_coleta,
    cast(ano_referencia as integer) as ano_referencia,
    cast(mediana as double) as mediana,
    cast(media as double) as media,
    cast(desvio_padrao as double) as desvio_padrao,
    cast(minimo as double) as minimo,
    cast(maximo as double) as maximo,
    cast(respondentes as integer) as respondentes,
    cast(ingerido_em as timestamp) as ingerido_em
from {{ source('landing', 'bcb_focus') }}
