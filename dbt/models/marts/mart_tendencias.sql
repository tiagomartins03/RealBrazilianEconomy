{%- set janela = var('janela_media') -%}
{%- set limiar = var('limiar_tendencia') -%}

-- Tendência de cada série em cada período:
--   1. média móvel de N períodos (tira o ruído)
--   2. variação dessa média contra N períodos antes
--   3. padroniza a variação pelo desvio padrão das variações *até aquele período*
--      (janela expansiva: nunca usa dado futuro, o que mantém o backtest honesto),
--      só depois de um mínimo de variações observadas
--   4. traduz em direção (subindo/caindo) e avaliação (melhorando/piorando) via polaridade

with medias as (
    select
        p.serie_id,
        p.periodo,
        p.valor,
        avg(p.valor) over (
            partition by p.serie_id
            order by p.periodo
            rows between {{ janela - 1 }} preceding and current row
        ) as media_movel
    from {{ ref('int_obs_periodo') }} as p
),

variacoes as (
    select
        *,
        media_movel - lag(media_movel, {{ janela }}) over (
            partition by serie_id
            order by periodo
        ) as variacao
    from medias
),

padronizado as (
    select
        *,
        stddev_samp(variacao) over (
            partition by serie_id
            order by periodo
            rows between unbounded preceding and current row
        ) as desvio_historico,
        count(variacao) over (
            partition by serie_id
            order by periodo
            rows between unbounded preceding and current row
        ) as variacoes_observadas
    from variacoes
),

final as (
    select
        p.serie_id,
        s.nome,
        s.pilar,
        s.tipo_indicador,
        s.polaridade,
        p.periodo,
        p.valor,
        p.media_movel,
        p.variacao,
        case
            when p.desvio_historico > 0
                and p.variacoes_observadas >= {{ var('min_observacoes_padronizacao') }}
                then p.variacao / p.desvio_historico
        end as variacao_padronizada
    from padronizado as p
    inner join {{ ref('dim_serie') }} as s
        on s.serie_id = p.serie_id
    where s.nas_tendencias
)

select
    *,
    case
        when variacao_padronizada is null then null
        when variacao_padronizada > {{ limiar }} then 'subindo'
        when variacao_padronizada < -{{ limiar }} then 'caindo'
        else 'estavel'
    end as direcao,
    case
        when variacao_padronizada is null then null
        when variacao_padronizada * polaridade > {{ limiar }} then 'melhorando'
        when variacao_padronizada * polaridade < -{{ limiar }} then 'piorando'
        else 'estavel'
    end as avaliacao
from final
