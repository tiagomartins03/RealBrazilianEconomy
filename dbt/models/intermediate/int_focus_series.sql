-- Transforma o Focus em séries comuns: a mediana da expectativa para o ano corrente,
-- em cada data de coleta. Assim as expectativas entram nas tendências como antecedentes.
select
    s.serie_id,
    f.data_coleta as data_referencia,
    f.mediana as valor
from {{ ref('int_focus_ultima_versao') }} as f
inner join {{ ref('dim_serie') }} as s
    on s.fonte = 'bcb_focus'
    and s.codigo_origem = f.indicador
where f.ano_referencia = extract(year from f.data_coleta)
    and f.mediana is not null
