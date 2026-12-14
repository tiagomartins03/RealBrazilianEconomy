-- Todas as versões de cada observação. Responde "qual valor era conhecido na data X?":
--   where vigente_desde <= X and (vigente_ate is null or vigente_ate > X)
-- É a base do backtest sem olhar o futuro (point-in-time).
select
    v.serie_id,
    s.nome,
    v.data_referencia,
    v.valor,
    v.vigente_desde,
    v.vigente_ate,
    v.vigente_ate is null as is_vigente
from {{ ref('int_obs_versoes') }} as v
inner join {{ ref('dim_serie') }} as s
    on s.serie_id = v.serie_id
