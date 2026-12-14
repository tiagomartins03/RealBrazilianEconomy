select
    cast(tabela as varchar) as tabela,
    cast(variavel as varchar) as variavel,
    cast(categoria as varchar) as categoria,
    cast(periodo as date) as periodo,
    cast(valor as double) as valor,
    cast(ingerido_em as timestamp) as ingerido_em
from {{ source('landing', 'ibge_sidra') }}
