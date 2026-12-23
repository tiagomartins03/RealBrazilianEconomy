"""Ipeadata (IPEA): API OData com séries de várias fontes oficiais.

Usado para o Novo CAGED do Ministério do Trabalho (admissões, desligamentos e saldo de
empregos formais), que não está no SGS. As séries "com ajuste" incluem as declarações
entregues fora do prazo, então os meses recentes são revisados nas divulgações seguintes.

Cada consulta traz a série inteira (o Novo CAGED começa em 2020: poucas dezenas de
pontos), sem marca d'água: assim nenhuma revisão se perde, e o landing append-only guarda
cada versão.
"""

from __future__ import annotations

from datetime import date, datetime

import pyarrow as pa
import requests

from pulso.http import TIMEOUT_SEGUNDOS

URL = "https://www.ipeadata.gov.br/api/odata4/ValoresSerie(SERCODIGO='{codigo}')"

# Contrato do landing (igual ao do SGS). Espelhado em
# infra/terraform/modules/workload_baseline/catalogo.tf.
SCHEMA = pa.schema(
    [
        ("serie_id", pa.string()),
        ("codigo_origem", pa.string()),
        ("data_referencia", pa.date32()),
        ("valor", pa.float64()),
        ("ingerido_em", pa.timestamp("ms")),
    ]
)


def buscar(sessao: requests.Session, codigo: str) -> list[dict]:
    resposta = sessao.get(URL.format(codigo=codigo), timeout=TIMEOUT_SEGUNDOS)
    resposta.raise_for_status()
    return resposta.json().get("value", [])


def para_tabela(
    registros: list[dict], serie_id: str, codigo: str, ingerido_em: datetime
) -> pa.Table:
    vistos: dict[date, float] = {}
    for registro in registros:
        valor = registro.get("VALVALOR")
        if valor is None:
            continue
        # VALDATA vem como "2026-10-01T00:00:00-03:00": só a data importa.
        vistos[date.fromisoformat(registro["VALDATA"][:10])] = float(valor)

    datas = sorted(vistos)
    return pa.table(
        {
            "serie_id": [serie_id] * len(datas),
            "codigo_origem": [codigo] * len(datas),
            "data_referencia": datas,
            "valor": [vistos[d] for d in datas],
            "ingerido_em": [ingerido_em.replace(tzinfo=None)] * len(datas),
        },
        schema=SCHEMA,
    )
