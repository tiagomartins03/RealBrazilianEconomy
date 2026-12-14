"""Gera o painel: um único HTML estático com os dados dos marts gold embutidos.

Sem servidor e sem banco no navegador. O mesmo arquivo serve para abrir localmente e
para publicar num bucket S3 atrás do CloudFront.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path

import duckdb

from pulso.config import RAIZ_PROJETO, Settings, carregar_settings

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
    "series": """
        select serie_id, nome, unidade, frequencia, pilar, polaridade, tipo_indicador
        from gold.dim_serie
    """,
    "situacao": """
        select serie_id, periodo, valor, direcao, avaliacao, variacao_padronizada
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
    html = renderizar(coletar_dados(Path(settings.duckdb_path)))
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(html, encoding="utf-8")
    return saida
