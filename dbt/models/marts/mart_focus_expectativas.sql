-- Expectativas do Focus prontas para o painel (ex.: PIB esperado para o ano, por semana).
select
    indicador,
    data_coleta,
    ano_referencia,
    mediana,
    media,
    desvio_padrao,
    minimo,
    maximo,
    respondentes
from {{ ref('int_focus_ultima_versao') }}
