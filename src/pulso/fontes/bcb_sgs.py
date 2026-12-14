"""Sistema Gerenciador de Séries Temporais (SGS) do Banco Central.

A API recusa (HTTP 406) consultas de séries diárias com mais de 10 anos,
por isso o período é dividido em janelas.

Às vezes o cache na frente da API responde HTTP 304 com o corpo vazio, mesmo sem a
requisição ser condicional. O cache é por URL, então a consulta é repetida começando um
dia antes (as datas repetidas são descartadas). Se ainda assim não vier nada, a janela é
pulada com um aviso: a marca d'água não avança e a próxima execução tenta de novo.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from datetime import date, datetime, timedelta

import pyarrow as pa
import requests

from pulso.http import TIMEOUT_SEGUNDOS

URL = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados"
ANOS_POR_JANELA = 10
TENTATIVAS_304 = 3

log = logging.getLogger(__name__)

# Contrato do landing. Espelhado em infra/terraform/modules/workload_baseline/catalogo.tf.
SCHEMA = pa.schema(
    [
        ("serie_id", pa.string()),
        ("codigo_origem", pa.string()),
        ("data_referencia", pa.date32()),
        ("valor", pa.float64()),
        ("ingerido_em", pa.timestamp("ms")),
    ]
)


def _somar_anos(dia: date, anos: int) -> date:
    try:
        return dia.replace(year=dia.year + anos)
    except ValueError:  # 29 de fevereiro
        return dia.replace(year=dia.year + anos, day=28)


def janelas(inicio: date, fim: date, anos: int = ANOS_POR_JANELA) -> Iterator[tuple[date, date]]:
    """Divide [inicio, fim] em janelas contíguas de no máximo ``anos`` anos."""
    atual = inicio
    while atual <= fim:
        limite = min(_somar_anos(atual, anos) - timedelta(days=1), fim)
        yield atual, limite
        atual = limite + timedelta(days=1)


def _consultar(
    sessao: requests.Session, codigo: str, inicio: date, fim: date
) -> requests.Response:
    return sessao.get(
        URL.format(codigo=codigo),
        params={
            "formato": "json",
            "dataInicial": inicio.strftime("%d/%m/%Y"),
            "dataFinal": fim.strftime("%d/%m/%Y"),
        },
        timeout=TIMEOUT_SEGUNDOS,
    )


def buscar(
    sessao: requests.Session, codigo: str, inicio: date, fim: date
) -> list[dict[str, str]]:
    registros: list[dict[str, str]] = []
    for janela_inicio, janela_fim in janelas(inicio, fim):
        resposta = _consultar(sessao, codigo, janela_inicio, janela_fim)
        recuo = 0
        while resposta.status_code == 304 and recuo < TENTATIVAS_304:
            recuo += 1
            novo_inicio = janela_inicio - timedelta(days=recuo)
            if _somar_anos(novo_inicio, ANOS_POR_JANELA) <= janela_fim:
                break  # recuar estouraria o limite de 10 anos da API
            resposta = _consultar(sessao, codigo, novo_inicio, janela_fim)
        if resposta.status_code == 304:
            log.warning(
                "SGS %s: HTTP 304 sem corpo entre %s e %s; janela pulada",
                codigo,
                janela_inicio,
                janela_fim,
            )
            continue
        if resposta.status_code == 404:  # sem dados na janela
            continue
        resposta.raise_for_status()
        registros.extend(resposta.json())
    return registros


def para_tabela(
    registros: list[dict[str, str]], serie_id: str, codigo: str, ingerido_em: datetime
) -> pa.Table:
    vistos: dict[date, float] = {}
    for registro in registros:
        valor = registro.get("valor")
        if valor in (None, ""):
            continue
        dia = datetime.strptime(registro["data"], "%d/%m/%Y").date()
        vistos[dia] = float(valor)  # janelas não se sobrepõem, mas garante 1 linha por data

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
