select
    cast(indice as varchar) as indice,
    cast(categoria as varchar) as categoria,
    cast(codigo as varchar) as codigo,
    cast(nome as varchar) as nome,
    cast(nivel as integer) as nivel,
    cast(periodo as date) as periodo,
    cast(variavel as varchar) as variavel,
    cast(valor as double) as valor,
    cast(ingerido_em as timestamp) as ingerido_em
from {{ source('landing', 'ibge_ipca') }}
