-- Curva ROC de cada índice e horizonte, com o ponto de corte ótimo pelo índice de Youden.
--
-- Cada valor observado do índice é um corte candidato c, e a regra é "alerta se índice ≥ c":
--   sensibilidade (TPR)   = meses positivos com índice ≥ c / meses positivos
--   falso alarme  (FPR)   = meses negativos com índice ≥ c / meses negativos
--   especificidade        = 1 − FPR
--   Youden J              = sensibilidade + especificidade − 1 = TPR − FPR
--
-- O corte ótimo é o de maior J. Nos empates, vence o de menos falso alarme e depois o
-- corte mais alto (mais conservador).
--
-- Ressalva: o corte é escolhido dentro da própria amostra (3 recessões). Ele descreve o
-- histórico; não é garantia de desempenho futuro.

with rotulado as (
    select indice, horizonte_meses, valor, positivo
    from {{ ref('int_validacao_rotulos') }}
),

totais as (
    select
        indice,
        horizonte_meses,
        sum(case when positivo then 1 else 0 end) as positivos,
        sum(case when positivo then 0 else 1 end) as negativos
    from rotulado
    group by indice, horizonte_meses
),

cortes as (
    select distinct indice, horizonte_meses, valor as corte
    from rotulado
),

contagens as (
    select
        c.indice,
        c.horizonte_meses,
        c.corte,
        sum(case when r.positivo and r.valor >= c.corte then 1 else 0 end) as verdadeiros_positivos,
        sum(case when not r.positivo and r.valor >= c.corte then 1 else 0 end) as falsos_positivos
    from cortes as c
    inner join rotulado as r
        on r.indice = c.indice
        and r.horizonte_meses = c.horizonte_meses
    group by c.indice, c.horizonte_meses, c.corte
),

curva as (
    select
        c.indice,
        c.horizonte_meses,
        c.corte,
        c.verdadeiros_positivos,
        c.falsos_positivos,
        t.positivos,
        t.negativos,
        1.0 * c.verdadeiros_positivos / t.positivos as sensibilidade,
        1.0 - 1.0 * c.falsos_positivos / t.negativos as especificidade
    from contagens as c
    inner join totais as t
        on t.indice = c.indice
        and t.horizonte_meses = c.horizonte_meses
    where t.positivos > 0
        and t.negativos > 0
),

com_youden as (
    select
        *,
        sensibilidade + especificidade - 1 as youden_j,
        row_number() over (
            partition by indice, horizonte_meses
            order by sensibilidade + especificidade - 1 desc, especificidade desc, corte desc
        ) as ordem_youden
    from curva
)

select
    indice,
    horizonte_meses,
    corte,
    positivos,
    negativos,
    verdadeiros_positivos,
    falsos_positivos,
    sensibilidade,
    especificidade,
    youden_j,
    ordem_youden = 1 as corte_otimo
from com_youden
