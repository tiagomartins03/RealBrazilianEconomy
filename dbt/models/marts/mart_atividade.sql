-- Indicadores de atividade como saem nas divulgações do IBGE e do BCB: variação (%) do
-- índice com ajuste sazonal contra o mês anterior e contra o trimestre anterior.
-- A variação trimestral compara a média dos três meses de cada trimestre, e só entra
-- trimestre completo. Valores vigentes, já com as revisões do ajuste sazonal.
with indices as (
    select p.serie_id, p.periodo, p.valor
    from {{ ref('int_obs_periodo') }} as p
    inner join {{ ref('dim_atividade') }} as a
        on a.serie_id = p.serie_id
    where p.frequencia = 'M'
),

mensal as (
    select
        serie_id,
        'M' as frequencia,
        periodo,
        valor,
        lag(valor) over (partition by serie_id order by periodo) as valor_anterior,
        lag(periodo) over (partition by serie_id order by periodo) as periodo_anterior
    from indices
),

trimestres as (
    select
        serie_id,
        cast(date_trunc('quarter', periodo) as date) as periodo,
        avg(valor) as valor,
        count(*) as meses
    from indices
    group by serie_id, cast(date_trunc('quarter', periodo) as date)
),

trimestral as (
    select
        serie_id,
        'T' as frequencia,
        periodo,
        valor,
        lag(valor) over (partition by serie_id order by periodo) as valor_anterior,
        lag(periodo) over (partition by serie_id order by periodo) as periodo_anterior
    from trimestres
    where meses = 3
),

unido as (
    select * from mensal
    where periodo_anterior = {{ dbt.dateadd('month', '-1', 'periodo') }}

    union all

    select * from trimestral
    where periodo_anterior = {{ dbt.dateadd('month', '-3', 'periodo') }}
)

select
    a.serie_id,
    a.rotulo,
    a.bloco,
    a.ordem,
    a.subitem,
    u.frequencia,
    u.periodo,
    100 * (u.valor / u.valor_anterior - 1) as variacao_pct
from unido as u
inner join {{ ref('dim_atividade') }} as a
    on a.serie_id = u.serie_id
