-- IPCA e IPCA-15 por categoria e mês: variações, peso e impacto no índice geral.
--   impacto_pp     = variação do mês × peso / 100: quantos pontos percentuais do índice do
--                    mês vieram da categoria (como o IBGE divulga)
--   impacto_12m_pp = soma dos impactos dos últimos 12 meses: aproximação da contribuição
--                    para a inflação em 12 meses (ignora a composição entre os meses)
-- O IBGE não revisa o IPCA: vale a ingestão mais recente de cada número.
with ultima as (
    select *
    from (
        select
            *,
            row_number() over (
                partition by indice, categoria, periodo, variavel
                order by ingerido_em desc
            ) as rn
        from {{ ref('stg_ibge__ipca') }}
    ) as x
    where rn = 1
),

pivotado as (
    select
        indice,
        categoria,
        max(codigo) as codigo,
        max(nome) as nome,
        max(nivel) as nivel,
        periodo,
        max(case when variavel = 'variacao_mensal' then valor end) as variacao_mensal,
        max(case when variavel = 'variacao_ano' then valor end) as variacao_ano,
        max(case when variavel = 'variacao_12m' then valor end) as variacao_12m,
        max(case when variavel = 'peso' then valor end) as peso
    from ultima
    group by indice, categoria, periodo
),

com_impacto as (
    select
        *,
        variacao_mensal * peso / 100 as impacto_pp
    from pivotado
),

com_12m as (
    select
        *,
        case
            when lag(periodo, 11) over (
                partition by indice, categoria order by periodo
            ) = {{ dbt.dateadd('month', '-11', 'periodo') }}
                then sum(impacto_pp) over (
                    partition by indice, categoria
                    order by periodo
                    rows between 11 preceding and current row
                )
        end as impacto_12m_pp
    from com_impacto
)

select
    c.indice,
    c.periodo,
    c.categoria,
    c.codigo,
    c.nome,
    c.nivel,
    g.nome as grupo,
    c.variacao_mensal,
    c.variacao_ano,
    c.variacao_12m,
    c.peso,
    c.impacto_pp,
    c.impacto_12m_pp
from com_12m as c
left join pivotado as g
    on g.indice = c.indice
    and g.periodo = c.periodo
    and g.nivel = 1
    and g.codigo = substr(c.codigo, 1, 1)
    and c.nivel >= 1
