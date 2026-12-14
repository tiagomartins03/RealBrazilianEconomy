-- Base do gráfico principal: os dois índices mês a mês (e suas médias de 3 meses),
-- marcando os meses que o CODACE classificou como recessão.
select
    d.periodo,
    d.indice_difusao,
    avg(d.indice_difusao) over (
        order by d.periodo
        rows between 2 preceding and current row
    ) as indice_difusao_mm3,
    d.indice_intensidade,
    avg(d.indice_intensidade) over (
        order by d.periodo
        rows between 2 preceding and current row
    ) as indice_intensidade_mm3,
    d.indicadores_avaliados,
    d.indicadores_piorando,
    r.inicio is not null as em_recessao
from {{ ref('mart_indice_difusao') }} as d
left join {{ ref('codace_recessoes') }} as r
    on d.periodo between r.inicio and r.fim
