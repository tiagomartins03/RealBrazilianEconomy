-- PIB trimestral do IBGE como sai na imprensa: uma linha por trimestre e componente,
-- com as quatro taxas de variação lado a lado (valores vigentes, já revisados).
with vigente as (
    select variavel, categoria, periodo, valor
    from {{ ref('int_sidra_versoes') }}
    where vigente_ate is null
        and tabela = '5932'
),

pivotado as (
    select
        categoria,
        periodo,
        max(case when variavel = '6564' then valor end) as var_tri_anterior,
        max(case when variavel = '6561' then valor end) as var_ano_anterior,
        max(case when variavel = '6563' then valor end) as acumulado_ano,
        max(case when variavel = '6562' then valor end) as acumulado_4_tri
    from vigente
    group by categoria, periodo
)

select
    p.periodo,
    c.componente_id,
    c.nome,
    c.grupo,
    c.ordem,
    p.var_tri_anterior,
    p.var_ano_anterior,
    p.acumulado_ano,
    p.acumulado_4_tri
from pivotado as p
inner join {{ ref('dim_pib_componente') }} as c
    on c.categoria_ibge = p.categoria
