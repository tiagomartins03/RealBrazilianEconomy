"""IPCA e IPCA-15 do IBGE abertos por grupo, subgrupo, item e subitem (SIDRA).

Tabelas 7060 (IPCA, desde jan/2020) e 7062 (IPCA-15, desde fev/2020), com a
classificação 315: índice geral, 9 grupos, 19 subgrupos, ~50 itens e ~380 subitens.
Para cada categoria e mês vêm a variação mensal, a acumulada no ano, a acumulada em
12 meses e o peso; com variação e peso o dbt calcula o impacto de cada item no índice.

A API do SIDRA recusa consultas com mais de 100 mil valores, então a busca é feita ano a
ano (cerca de 21 mil valores cada). O nome e o código da categoria vão junto no landing:
a estrutura da cesta muda quando o IBGE atualiza a POF.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

import pyarrow as pa
import requests

from pulso.http import TIMEOUT_SEGUNDOS

URL = (
    "https://apisidra.ibge.gov.br/values/t/{tabela}/n1/all/v/{variaveis}/p/{inicio}-{fim}/c315/all"
)


@dataclass(frozen=True)
class Indice:
    nome: str
    tabela: str
    variaveis: dict[str, str]  # código SIDRA → nome da variável no landing
    primeiro_ano: int = 2020


INDICES = {
    "ipca": Indice(
        "ipca",
        "7060",
        {"63": "variacao_mensal", "69": "variacao_ano", "2265": "variacao_12m", "66": "peso"},
    ),
    "ipca15": Indice(
        "ipca15",
        "7062",
        {"355": "variacao_mensal", "356": "variacao_ano", "1120": "variacao_12m", "357": "peso"},
    ),
}

# Quantos dígitos tem o código de cada nível da classificação 315.
NIVEL_POR_DIGITOS = {1: 1, 2: 2, 4: 3, 7: 4}

# Contrato do landing. Espelhado em infra/terraform/modules/workload_baseline/catalogo.tf.
SCHEMA = pa.schema(
    [
        ("indice", pa.string()),
        ("categoria", pa.string()),
        ("codigo", pa.string()),
        ("nome", pa.string()),
        ("nivel", pa.int32()),
        ("periodo", pa.date32()),
        ("variavel", pa.string()),
        ("valor", pa.float64()),
        ("ingerido_em", pa.timestamp("ms")),
    ]
)


def separar_nome(rotulo: str) -> tuple[str, str, int]:
    """'1101002.Arroz' → ('1101002', 'Arroz', 4); 'Índice geral' → ('', 'Índice geral', 0)."""
    codigo, ponto, nome = rotulo.partition(".")
    if not ponto or not codigo.isdigit():
        return "", rotulo.strip(), 0
    if len(codigo) not in NIVEL_POR_DIGITOS:
        raise ValueError(f"Código de categoria inesperado: {rotulo!r}")
    return codigo, nome.strip(), NIVEL_POR_DIGITOS[len(codigo)]


def buscar_ano(sessao: requests.Session, indice: Indice, ano: int) -> list[dict[str, str]]:
    url = URL.format(
        tabela=indice.tabela,
        variaveis=",".join(indice.variaveis),
        inicio=f"{ano}01",
        fim=f"{ano}12",
    )
    resposta = sessao.get(url, timeout=TIMEOUT_SEGUNDOS)
    resposta.raise_for_status()
    # A primeira linha é o cabeçalho; um ano sem nenhum mês divulgado vem só com ela.
    return resposta.json()[1:]


def _numero(texto: str | None) -> float | None:
    # O SIDRA usa "...", "-", "X" etc. para valor indisponível, zero absoluto ou sigilo.
    try:
        return float(texto)
    except (TypeError, ValueError):
        return None


def para_tabela(registros: list[dict[str, str]], indice: Indice, ingerido_em: datetime) -> pa.Table:
    linhas = {}
    for registro in registros:
        valor = _numero(registro.get("V"))
        variavel = indice.variaveis.get(registro["D2C"])
        if valor is None or variavel is None:
            continue
        codigo, nome, nivel = separar_nome(registro["D4N"])
        periodo = date(int(registro["D3C"][:4]), int(registro["D3C"][4:]), 1)
        linhas[(registro["D4C"], periodo, variavel)] = (codigo, nome, nivel, valor)

    chaves = sorted(linhas)
    return pa.table(
        {
            "indice": [indice.nome] * len(chaves),
            "categoria": [c[0] for c in chaves],
            "codigo": [linhas[c][0] for c in chaves],
            "nome": [linhas[c][1] for c in chaves],
            "nivel": [linhas[c][2] for c in chaves],
            "periodo": [c[1] for c in chaves],
            "variavel": [c[2] for c in chaves],
            "valor": [linhas[c][3] for c in chaves],
            "ingerido_em": [ingerido_em.replace(tzinfo=None)] * len(chaves),
        },
        schema=SCHEMA,
    )
