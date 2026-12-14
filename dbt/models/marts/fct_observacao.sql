-- Valor vigente de cada observação oficial (a versão mais recente).
select
    v.serie_id,
    s.nome,
    s.pilar,
    s.unidade,
    s.frequencia,
    v.data_referencia,
    v.valor,
    v.vigente_desde as atualizado_em
from {{ ref('int_obs_versoes') }} as v
inner join {{ ref('dim_serie') }} as s
    on s.serie_id = v.serie_id
where v.vigente_ate is null
