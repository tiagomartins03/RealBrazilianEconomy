-- Um mês por linha, para cada índice e horizonte, com o rótulo usado na validação:
--   h = 0  → positivo se o mês está dentro de uma recessão do CODACE;
--   h > 0  → positivo se uma recessão começa nos próximos h meses (meses já em
--            recessão ficam de fora: a pergunta é se o índice sobe *antes*).
-- Só entram meses cujo horizonte inteiro o CODACE já datou (var codace_datado_ate).
-- Base comum de mart_validacao_sinal (AUC) e mart_roc (curva e ponto de corte).

{%- set horizontes = var('horizontes_validacao') %}

with indices as (
    select periodo, 'difusao' as indice, indice_difusao_mm3 as valor, em_recessao
    from {{ ref('mart_risco_recessao') }}
    union all
    select periodo, 'intensidade' as indice, indice_intensidade_mm3 as valor, em_recessao
    from {{ ref('mart_risco_recessao') }}
),

horizontes as (
    {%- for h in horizontes %}
    select {{ h }} as meses{% if not loop.last %} union all{% endif %}
    {%- endfor %}
),

rotulado as (
    -- Liga cada mês à recessão que o torna positivo (se houver). Recessões do CODACE
    -- estão a mais de 12 meses umas das outras, então o join não duplica linhas.
    select
        i.indice,
        h.meses as horizonte_meses,
        i.periodo,
        i.valor,
        r.inicio as recessao,
        r.inicio is not null as positivo
    from indices as i
    cross join horizontes as h
    left join {{ ref('codace_recessoes') }} as r
        on (h.meses = 0 and i.periodo between r.inicio and r.fim)
        or (
            h.meses > 0
            and r.inicio > i.periodo
            and r.inicio <= {{ dbt.dateadd('month', 'h.meses', 'i.periodo') }}
        )
    where i.valor is not null
        and (h.meses = 0 or not i.em_recessao)
        and {{ dbt.dateadd('month', 'h.meses', 'i.periodo') }}
            <= cast('{{ var("codace_datado_ate") }}' as date)
)

select * from rotulado
