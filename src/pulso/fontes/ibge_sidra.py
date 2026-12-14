"""SIDRA do IBGE: API de tabelas agregadas.

Usado para:
- Contas Nacionais Trimestrais (tabela 5932): as taxas do PIB que a imprensa divulga,
  por setor e por componente da demanda;
- Produção industrial mensal (PIM-PF, tabela 8887): bens de capital e bens de consumo
  duráveis, antecedentes de atividade real, e as séries de ``dim_serie`` com fonte ibge_sidra.

Cada consulta traz a série inteira (poucos milhares de valores), sem marca d'água:
o IBGE revisa períodos antigos (inclusive o ajuste sazonal da série toda), e o landing
append-only guarda cada versão.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

import pyarrow as pa
import requests

from pulso.http import TIMEOUT_SEGUNDOS

URL = (
    "https://apisidra.ibge.gov.br/values/t/{tabela}/n1/all/v/{variaveis}/p/all"
    "/c{classificacao}/{categorias}"
)

TABELA_PIB = "5932"
CLASSIFICACAO_SETORES = "11255"

# Variável SIDRA → nome da coluna no mart.
VARIAVEIS_PIB = {
    "6564": "var_tri_anterior",  # contra o trimestre imediatamente anterior (dessazonalizado)
    "6561": "var_ano_anterior",  # contra o mesmo trimestre do ano anterior
    "6563": "acumulado_ano",
    "6562": "acumulado_4_tri",
}

# Contrato do landing. Espelhado em infra/terraform/modules/workload_baseline/catalogo.tf.
SCHEMA = pa.schema(
    [
        ("tabela", pa.string()),
        ("variavel", pa.string()),
        ("categoria", pa.string()),
        ("periodo", pa.date32()),
        ("valor", pa.float64()),
        ("ingerido_em", pa.timestamp("ms")),
    ]
)


@dataclass(frozen=True)
class Consulta:
    """Um pedido à API: uma tabela, uma classificação, N variáveis e N categorias."""

    tabela: str
    variaveis: tuple[str, ...]
    classificacao: str
    categorias: tuple[str, ...]
    frequencia: str  # "M" ou "T": o SIDRA usa AAAAMM e AAAATT, ambíguos sem isso

    @property
    def nome_arquivo(self) -> str:
        return f"t{self.tabela}_c{self.classificacao}_v{'-'.join(self.variaveis)}"


def consulta_pib(categorias: list[str]) -> Consulta:
    return Consulta(
        TABELA_PIB, tuple(VARIAVEIS_PIB), CLASSIFICACAO_SETORES, tuple(categorias), "T"
    )


def consultas_de_series(series: list[tuple[str, str]]) -> list[Consulta]:
    """Agrupa séries do catálogo num mínimo de chamadas.

    Cada item é (codigo_origem, frequencia), com codigo_origem no formato
    ``tabela/variavel/classificacao/categoria`` (ex.: ``8887/12607/543/129278``).
    """
    grupos: dict[tuple[str, str, str, str], list[str]] = {}
    for codigo, frequencia in series:
        partes = codigo.split("/")
        if len(partes) != 4:
            raise ValueError(f"codigo_origem SIDRA inválido: {codigo!r}")
        tabela, variavel, classificacao, categoria = partes
        grupos.setdefault((tabela, variavel, classificacao, frequencia), []).append(categoria)
    return [
        Consulta(tabela, (variavel,), classificacao, tuple(sorted(set(categorias))), frequencia)
        for (tabela, variavel, classificacao, frequencia), categorias in sorted(grupos.items())
    ]


def periodo_sidra(codigo: str, frequencia: str) -> date:
    """'202603' → 2026-07-01 se trimestral (3º tri) ou 2026-03-01 se mensal (março)."""
    ano, sub = int(codigo[:4]), int(codigo[4:])
    if frequencia == "T":
        if not 1 <= sub <= 4:
            raise ValueError(f"Trimestre inválido: {codigo}")
        return date(ano, 3 * (sub - 1) + 1, 1)
    if frequencia == "M":
        if not 1 <= sub <= 12:
            raise ValueError(f"Mês inválido: {codigo}")
        return date(ano, sub, 1)
    raise ValueError(f"Frequência não suportada pelo SIDRA: {frequencia!r}")


def buscar(sessao: requests.Session, consulta: Consulta) -> list[dict[str, str]]:
    url = URL.format(
        tabela=consulta.tabela,
        variaveis=",".join(consulta.variaveis),
        classificacao=consulta.classificacao,
        categorias=",".join(consulta.categorias),
    )
    resposta = sessao.get(url, timeout=TIMEOUT_SEGUNDOS)
    resposta.raise_for_status()
    linhas = resposta.json()
    return linhas[1:]  # a primeira linha é o cabeçalho com a descrição das colunas


def _numero(texto: str | None) -> float | None:
    # O SIDRA usa "...", "-", "X" etc. para valor indisponível, zero absoluto ou sigilo.
    try:
        return float(texto)
    except (TypeError, ValueError):
        return None


def para_tabela(
    registros: list[dict[str, str]], consulta: Consulta, ingerido_em: datetime
) -> pa.Table:
    tabela = consulta.tabela
    linhas = {}
    for registro in registros:
        valor = _numero(registro.get("V"))
        if valor is None:
            continue
        periodo = periodo_sidra(registro["D3C"], consulta.frequencia)
        linhas[(registro["D2C"], registro["D4C"], periodo)] = valor

    chaves = sorted(linhas)
    return pa.table(
        {
            "tabela": [tabela] * len(chaves),
            "variavel": [c[0] for c in chaves],
            "categoria": [c[1] for c in chaves],
            "periodo": [c[2] for c in chaves],
            "valor": [linhas[c] for c in chaves],
            "ingerido_em": [ingerido_em.replace(tzinfo=None)] * len(chaves),
        },
        schema=SCHEMA,
    )
