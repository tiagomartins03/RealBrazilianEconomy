-- A faixa de atenção tem de começar abaixo da faixa alta.
select *
from {{ ref('mart_faixas_risco') }}
where corte_atencao >= corte_alto
