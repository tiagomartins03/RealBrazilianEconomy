-- Faixas oficiais de risco do painel (baixo / atenção / alto), tiradas da curva ROC
-- de "está em recessão agora?" (horizonte 0). Nenhum número é escolhido à mão:
--
--   alto     índice ≥ corte ótimo de Youden (melhor equilíbrio entre detectar recessões
--            e evitar falso alarme);
--   atenção  índice ≥ maior corte que ainda pega {{ (var('sensibilidade_faixa_atencao') * 100) | int }}% dos meses de recessão;
--   baixo    abaixo disso.
--
-- Também informa a faixa de cortes "equivalentes" (J a até {{ var('tolerancia_youden') }} do máximo):
-- se ela é larga, o corte exato importa pouco, e o painel deve dizer isso.
{%- set sens_atencao = var('sensibilidade_faixa_atencao') %}
{%- set tolerancia = var('tolerancia_youden') %}

with roc as (
    select *
    from {{ ref('mart_roc') }}
    where horizonte_meses = 0
),

alto as (
    select
        indice,
        corte as corte_alto,
        sensibilidade as sensibilidade_alto,
        1 - especificidade as falso_alarme_alto,
        youden_j,
        positivos as meses_recessao,
        negativos as meses_normais
    from roc
    where corte_otimo
),

equivalentes as (
    select
        r.indice,
        min(r.corte) as corte_equivalente_min,
        max(r.corte) as corte_equivalente_max
    from roc as r
    inner join alto as a
        on a.indice = r.indice
    where r.youden_j >= a.youden_j - {{ tolerancia }}
    group by r.indice
),

corte_atencao as (
    select r.indice, max(r.corte) as corte_atencao
    from roc as r
    inner join alto as a
        on a.indice = r.indice
    where r.sensibilidade >= {{ sens_atencao }}
        and r.corte < a.corte_alto
    group by r.indice
),

atencao as (
    select
        c.indice,
        c.corte_atencao,
        r.sensibilidade as sensibilidade_atencao,
        1 - r.especificidade as falso_alarme_atencao
    from corte_atencao as c
    inner join roc as r
        on r.indice = c.indice
        and r.corte = c.corte_atencao
)

select
    a.indice,
    t.corte_atencao,
    t.sensibilidade_atencao,
    t.falso_alarme_atencao,
    a.corte_alto,
    a.sensibilidade_alto,
    a.falso_alarme_alto,
    a.youden_j,
    e.corte_equivalente_min,
    e.corte_equivalente_max,
    a.meses_recessao,
    a.meses_normais
from alto as a
inner join atencao as t
    on t.indice = a.indice
inner join equivalentes as e
    on e.indice = a.indice
