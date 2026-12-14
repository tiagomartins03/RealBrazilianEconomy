-- Coloca todas as séries na mesma grade temporal: diárias e semanais viram médias
-- mensais; mensais e trimestrais ficam como estão. É a base das tendências.
with atuais as (
    select serie_id, data_referencia, valor
    from {{ ref('int_obs_versoes') }}
    where vigente_ate is null

    union all

    select serie_id, data_referencia, valor
    from {{ ref('int_focus_series') }}
),

com_frequencia as (
    select
        a.serie_id,
        s.frequencia,
        case
            when s.frequencia in ('D', 'S')
                then cast(date_trunc('month', a.data_referencia) as date)
            else a.data_referencia
        end as periodo,
        a.valor
    from atuais as a
    inner join {{ ref('dim_serie') }} as s
        on s.serie_id = a.serie_id
)

select
    serie_id,
    frequencia,
    periodo,
    avg(valor) as valor,
    count(*) as observacoes
from com_frequencia
group by serie_id, frequencia, periodo
