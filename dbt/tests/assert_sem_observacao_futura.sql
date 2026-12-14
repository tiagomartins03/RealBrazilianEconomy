-- Nenhuma observação oficial pode ter data de referência no futuro.
select serie_id, data_referencia
from {{ ref('fct_observacao') }}
where data_referencia > current_date
