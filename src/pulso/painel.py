"""Gera o painel: um único HTML estático com os dados dos marts gold embutidos.

Sem servidor e sem banco no navegador. O mesmo arquivo serve para abrir localmente e
para publicar num bucket S3 atrás do CloudFront.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path

import duckdb

from pulso import calendario
from pulso.config import RAIZ_PROJETO, Settings, carregar_settings
from pulso.lake import Lake

TEMPLATE = Path(__file__).with_name("painel.html")
MARCADOR = "/*__DADOS__*/null"
SAIDA_PADRAO = RAIZ_PROJETO / "dashboard" / "build" / "index.html"

CONSULTAS = {
    "risco": """
        select periodo, indice_difusao, indice_difusao_mm3,
               indice_intensidade, indice_intensidade_mm3,
               indicadores_avaliados, indicadores_piorando, em_recessao
        from gold.mart_risco_recessao
        order by periodo
    """,
    # Como cada sinal antecedente estava no último mês do índice de risco (para a leitura de hoje).
    "risco_sinais": """
        select serie_id, avaliacao
        from gold.mart_tendencias
        where tipo_indicador = 'antecedente'
            and periodo = (select max(periodo) from gold.mart_risco_recessao)
        order by serie_id
    """,
    "recessoes": "select inicio, fim, trimestres from gold.codace_recessoes order by inicio",
    "validacao": """
        select indice, horizonte_meses, primeiro_mes, ultimo_mes, recessoes_cobertas,
               meses_positivos, meses_negativos, media_positivos, media_negativos, auc
        from gold.mart_validacao_sinal
        order by indice, horizonte_meses
    """,
    "faixas": """
        select indice, corte_atencao, sensibilidade_atencao, falso_alarme_atencao,
               corte_alto, sensibilidade_alto, falso_alarme_alto, youden_j,
               corte_equivalente_min, corte_equivalente_max, meses_recessao, meses_normais
        from gold.mart_faixas_risco
    """,
    "pib": """
        select periodo, componente_id, nome, grupo, ordem,
               var_tri_anterior, var_ano_anterior, acumulado_ano, acumulado_4_tri
        from gold.mart_pib
        order by periodo, ordem
    """,
    # A tabela mostra só os últimos trimestres; dois anos bastam e mantêm o HTML pequeno.
    "atividade": """
        select serie_id, frequencia, periodo, variacao_pct
        from gold.mart_atividade
        where periodo >= (select max(periodo) from gold.mart_atividade) - interval 2 year
        order by ordem, frequencia, periodo
    """,
    "atividade_linhas": """
        select a.serie_id, a.rotulo, a.bloco, a.subitem, s.explicacao
        from gold.dim_atividade as a
        inner join gold.dim_serie as s on s.serie_id = a.serie_id
        order by a.ordem
    """,
    "inflacao_geral": """
        select indice, periodo, variacao_mensal, variacao_ano, variacao_12m
        from gold.mart_inflacao
        where nivel = 0
        order by indice, periodo
    """,
    "metas_inflacao": "select ano, meta, tolerancia from gold.metas_inflacao order by ano",
    # Grupos e subitens de todos os meses (~60 mil linhas): vão compactados, ver
    # compactar_itens_inflacao.
    "inflacao_itens": """
        select indice, periodo, categoria, nivel, codigo, nome, grupo, variacao_mensal,
               variacao_12m, peso, impacto_pp, impacto_12m_pp
        from gold.mart_inflacao
        where nivel in (1, 4)
        order by indice, periodo, nivel, codigo
    """,
    # CAGED não tem ajuste sazonal e fica fora de mart_tendencias: vem direto do fato.
    "caged": """
        select serie_id, data_referencia as periodo, valor
        from gold.fct_observacao
        where serie_id like 'caged_%'
        order by serie_id, data_referencia
    """,
    # Resultado das estatais (aba própria): também fica fora de mart_tendencias.
    "estatais": """
        select serie_id, data_referencia as periodo, valor
        from gold.fct_observacao
        where serie_id like 'estatais_%'
        order by serie_id, data_referencia
    """,
    # Dólar, bolsa e juros no fim de cada semana (última cotação de segunda a domingo), para a aba
    # Desempenho. Na semana do segundo turno (um domingo), é a última cotação antes da votação.
    # Juros de 12 meses: swap do Banco Central enquanto existe (set/2019) e LTN da Anbima depois.
    # A série da LTN no Ipeadata tem datas trocadas antes de 2019, inclusive em fins de semana.
    "semanal": """
        with diario as (
            select case when serie_id like 'juros_12m_%' then 'juros_12m' else serie_id end
                       as serie_id,
                   data_referencia, valor
            from gold.fct_observacao
            where serie_id in ('dolar_venda', 'ibovespa', 'juros_12m_swap')
                or (serie_id = 'juros_12m_ltn' and data_referencia >= date '2019-10-01')
        )
        select serie_id,
               date_trunc('week', data_referencia)::date as semana,
               max(data_referencia) as data,
               arg_max(valor, data_referencia) as valor
        from diario
        where data_referencia >= date '2002-10-01'
        group by 1, 2
        order by 1, 2
    """,
    "series": """
        select serie_id, nome, fonte, unidade, frequencia, pilar, polaridade, tipo_indicador,
               explicacao
        from gold.dim_serie
    """,
    "situacao": """
        select serie_id, periodo, valor, media_movel, variacao, direcao, avaliacao,
               variacao_padronizada
        from (
            select *, row_number() over (partition by serie_id order by periodo desc) as rn
            from gold.mart_tendencias
            where avaliacao is not null
        )
        where rn = 1
    """,
    "tendencias": """
        select serie_id, periodo, valor, media_movel
        from gold.mart_tendencias
        order by serie_id, periodo
    """,
    # Focus é diário; para o gráfico basta a última coleta de cada semana.
    "focus": """
        select indicador, data_coleta,
               case when ano_referencia = year(data_coleta)
                    then 'corrente' else 'seguinte' end as horizonte,
               ano_referencia, mediana
        from (
            select *, row_number() over (
                partition by indicador, ano_referencia, date_trunc('week', data_coleta)
                order by data_coleta desc
            ) as rn
            from gold.mart_focus_expectativas
            where ano_referencia in (year(data_coleta), year(data_coleta) + 1)
        )
        where rn = 1
        order by indicador, data_coleta
    """,
    # Período mais recente de cada série, para a tabela de atualização das fontes.
    "ultimos_dados": """
        select serie_id, max(data_referencia) as periodo
        from gold.fct_observacao
        group by serie_id
        union all
        select 'focus', max(data_coleta) from gold.mart_focus_expectativas
        union all
        select indice, max(periodo) from gold.mart_inflacao group by indice
        union all
        select 'pib', max(periodo) from gold.mart_pib
    """,
}


def _valor_json(valor):
    if isinstance(valor, (date, datetime)):
        return valor.isoformat()[:10]
    if isinstance(valor, float):
        return round(valor, 4)
    return valor


def _consultar(con: duckdb.DuckDBPyConnection, sql: str) -> list[dict]:
    relacao = con.sql(sql)
    colunas = relacao.columns
    return [
        {coluna: _valor_json(v) for coluna, v in zip(colunas, linha, strict=True)}
        for linha in relacao.fetchall()
    ]


def compactar_itens_inflacao(linhas: list[dict]) -> dict:
    """Tira a repetição dos ~60 mil itens do IPCA/IPCA-15 (cerca de 1/4 do tamanho em JSON).

    Os nomes de cada categoria vão uma vez só, em ``categorias``
    (categoria → [código, nome, nível, grupo], com o nome mais recente). Os números vão em
    ``valores[indice][periodo]``, uma lista por categoria:
    [categoria, variação no mês, variação em 12 meses, peso, impacto, impacto em 12 meses].
    """
    categorias: dict[str, list] = {}
    valores: dict[str, dict[str, list]] = {}
    for x in linhas:
        categorias[x["categoria"]] = [x["codigo"], x["nome"], x["nivel"], x["grupo"]]
        numeros = [
            None if x[c] is None else round(x[c], casas)
            for c, casas in (
                ("variacao_mensal", 2),
                ("variacao_12m", 2),
                ("peso", 3),
                ("impacto_pp", 3),
                ("impacto_12m_pp", 3),
            )
        ]
        valores.setdefault(x["indice"], {}).setdefault(x["periodo"], []).append(
            [x["categoria"], *numeros]
        )
    return {"categorias": categorias, "valores": valores}


def coletar_dados(duckdb_path: Path) -> dict:
    if not duckdb_path.exists():
        raise FileNotFoundError(
            f"{duckdb_path} não existe. Rode `pulso atualizar` antes de gerar o painel."
        )
    try:
        con = duckdb.connect(str(duckdb_path), read_only=True)
    except duckdb.ConnectionException:
        # `pulso atualizar` roda o dbt no mesmo processo, e o dbt-duckdb deixa o arquivo
        # aberto em modo leitura e escrita. O DuckDB não abre o mesmo arquivo com outra
        # configuração no mesmo processo, então reaproveita a dele. Só há SELECTs aqui.
        con = duckdb.connect(str(duckdb_path))
    with con:
        dados = {nome: _consultar(con, sql) for nome, sql in CONSULTAS.items()}
    if "inflacao_itens" in dados:
        dados["inflacao_itens"] = compactar_itens_inflacao(dados["inflacao_itens"])
    dados["gerado_em"] = datetime.now(UTC).isoformat(timespec="minutes")
    return dados


def renderizar(dados: dict) -> str:
    template = TEMPLATE.read_text(encoding="utf-8")
    if MARCADOR not in template:
        raise ValueError(f"Marcador {MARCADOR!r} não encontrado em {TEMPLATE}")
    # "</" dentro de JSON fecharia a tag <script> antes da hora.
    carga = json.dumps(dados, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return template.replace(MARCADOR, carga)


def gerar(saida: Path = SAIDA_PADRAO, settings: Settings | None = None) -> Path:
    settings = settings or carregar_settings()
    dados = coletar_dados(Path(settings.duckdb_path))
    ultimos = {x["serie_id"]: x["periodo"] for x in dados.pop("ultimos_dados")}
    dados["atualizacoes"] = calendario.montar(Lake(settings.lake_uri), ultimos, datetime.now(UTC))
    html = renderizar(dados)
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(html, encoding="utf-8")
    return saida
