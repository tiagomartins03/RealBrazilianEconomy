-- O sinal antecipa recessões? Para cada índice e cada horizonte h (meses):
--
--   h = 0  → o mês está em recessão? (sinal coincidente)
--   h > 0  → uma recessão começa nos próximos h meses? Meses já em recessão ficam
--            de fora: a pergunta é se o índice sobe *antes* do início.
--
-- Métricas:
--   - média do índice nos meses positivos vs negativos;
--   - AUC (área sob a curva ROC): probabilidade de um mês positivo ter índice maior
--     que um mês negativo. 0,5 = moeda; 1 = separação perfeita. Calculada pela
--     estatística de Mann-Whitney, com posto médio nos empates.
--
-- Só entram meses cujo horizonte inteiro já foi datado pelo CODACE.
-- Ressalva: são poucas recessões no período. A AUC é um diagnóstico, não uma prova.

with rotulado as (
    select * from {{ ref('int_validacao_rotulos') }}
),

postos as (
    select
        *,
        rank() over (partition by indice, horizonte_meses order by valor)
        + (count(*) over (partition by indice, horizonte_meses, valor) - 1) / 2.0
            as posto
    from rotulado
),

resumo as (
    select
        indice,
        horizonte_meses,
        min(periodo) as primeiro_mes,
        max(periodo) as ultimo_mes,
        count(distinct recessao) as recessoes_cobertas,
        sum(case when positivo then 1 else 0 end) as meses_positivos,
        sum(case when positivo then 0 else 1 end) as meses_negativos,
        avg(case when positivo then valor end) as media_positivos,
        avg(case when not positivo then valor end) as media_negativos,
        sum(case when positivo then posto else 0 end) as soma_postos_positivos
    from postos
    group by indice, horizonte_meses
)

select
    indice,
    horizonte_meses,
    primeiro_mes,
    ultimo_mes,
    recessoes_cobertas,
    meses_positivos,
    meses_negativos,
    media_positivos,
    media_negativos,
    case
        when meses_positivos > 0 and meses_negativos > 0 then
            (soma_postos_positivos - meses_positivos * (meses_positivos + 1) / 2.0)
            / (meses_positivos * meses_negativos)
    end as auc
from resumo
