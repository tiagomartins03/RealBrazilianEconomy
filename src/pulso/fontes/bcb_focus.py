"""Boletim Focus: expectativas de mercado anuais (API Olinda/OData do Banco Central)."""

from __future__ import annotations

from datetime import date, datetime
from urllib.parse import quote

import pyarrow as pa
import requests

from pulso.http import TIMEOUT_SEGUNDOS

URL = (
    "https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/"
    "ExpectativasMercadoAnuais"
)
TAMANHO_PAGINA = 1000
CAMPOS = (
    "Indicador,Data,DataReferencia,Media,Mediana,DesvioPadrao,Minimo,Maximo,numeroRespondentes"
)

# Contrato do landing. Espelhado em infra/terraform/modules/workload_baseline/catalogo.tf.
SCHEMA = pa.schema(
    [
        ("indicador", pa.string()),
        ("data_coleta", pa.date32()),
        ("ano_referencia", pa.int32()),
        ("media", pa.float64()),
        ("mediana", pa.float64()),
        ("desvio_padrao", pa.float64()),
        ("minimo", pa.float64()),
        ("maximo", pa.float64()),
        ("respondentes", pa.int32()),
        ("ingerido_em", pa.timestamp("ms")),
    ]
)


def montar_url(indicador: str, desde: date, pular: int) -> str:
    # baseCalculo 0 = todas as respostas válidas (1 = só as dos últimos 30 dias)
    filtro = f"Indicador eq '{indicador}' and Data ge '{desde.isoformat()}' and baseCalculo eq 0"
    parametros = {
        "$filter": filtro,
        "$select": CAMPOS,
        "$orderby": "Data",
        "$top": str(TAMANHO_PAGINA),
        "$skip": str(pular),
        "$format": "json",
    }
    # O OData do BCB não aceita '+' como espaço, então a codificação é feita à mão.
    query = "&".join(f"{chave}={quote(valor, safe=',')}" for chave, valor in parametros.items())
    return f"{URL}?{query}"


def buscar(sessao: requests.Session, indicador: str, desde: date) -> list[dict]:
    registros: list[dict] = []
    pular = 0
    while True:
        resposta = sessao.get(montar_url(indicador, desde, pular), timeout=TIMEOUT_SEGUNDOS)
        resposta.raise_for_status()
        pagina = resposta.json().get("value", [])
        registros.extend(pagina)
        if len(pagina) < TAMANHO_PAGINA:
            return registros
        pular += TAMANHO_PAGINA


def para_tabela(registros: list[dict], ingerido_em: datetime) -> pa.Table:
    def numero(valor):
        return None if valor is None else float(valor)

    linhas = [
        r for r in registros if str(r.get("DataReferencia", "")).isdigit()
    ]
    return pa.table(
        {
            "indicador": [r["Indicador"] for r in linhas],
            "data_coleta": [date.fromisoformat(r["Data"]) for r in linhas],
            "ano_referencia": [int(r["DataReferencia"]) for r in linhas],
            "media": [numero(r.get("Media")) for r in linhas],
            "mediana": [numero(r.get("Mediana")) for r in linhas],
            "desvio_padrao": [numero(r.get("DesvioPadrao")) for r in linhas],
            "minimo": [numero(r.get("Minimo")) for r in linhas],
            "maximo": [numero(r.get("Maximo")) for r in linhas],
            "respondentes": [r.get("numeroRespondentes") for r in linhas],
            "ingerido_em": [ingerido_em.replace(tzinfo=None)] * len(linhas),
        },
        schema=SCHEMA,
    )
