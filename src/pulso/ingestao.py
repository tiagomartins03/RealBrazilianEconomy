"""Ingestão incremental e idempotente para a camada landing do lake.

Regras:
- A landing é *append-only*: cada execução grava um arquivo novo com ``ingerido_em``.
  Nada é sobrescrito, então o histórico de revisões (ex.: PIB revisado pelo IBGE)
  fica preservado e o dbt deriva dele a visão bitemporal.
- Cada série guarda uma marca d'água (a última data recebida). A execução seguinte
  volta uma janela de revisão a partir dela, para capturar valores revisados.
- Reprocessar a mesma semana não duplica nada no resultado final: o dbt mantém só
  as versões em que o valor de fato mudou.
"""

from __future__ import annotations

import logging
import unicodedata
from datetime import UTC, date, datetime, timedelta

from pulso.catalogo import FONTES_SUPORTADAS, carregar_catalogo, categorias_pib, series_da_fonte
from pulso.config import Settings, carregar_settings
from pulso.fontes import bcb_focus, bcb_sgs, ibge_sidra
from pulso.http import criar_sessao
from pulso.lake import Lake

log = logging.getLogger(__name__)

ARQUIVO_ESTADO = "_estado/marcas_dagua.json"

# Quanto voltar a partir da última data recebida, para capturar revisões.
JANELA_REVISAO = {
    "D": timedelta(days=15),
    "S": timedelta(days=21),
    "M": timedelta(days=400),  # CAGED/IBC-Br revisam meses anteriores
    "T": timedelta(days=3 * 365),  # o IBGE revisa vários trimestres do PIB
}

INICIO_FOCUS = date(2010, 1, 1)


def inicio_da_busca(marca: str | None, frequencia: str, inicio_historico: date) -> date:
    if marca is None:
        return inicio_historico
    return max(inicio_historico, date.fromisoformat(marca) - JANELA_REVISAO[frequencia])


def _slug(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return "_".join(sem_acento.lower().split())


def _carimbo(momento: datetime) -> str:
    return momento.strftime("%Y%m%dT%H%M%SZ")


def ingerir_sgs(lake: Lake, settings: Settings, estado: dict, agora: datetime) -> dict[str, int]:
    sessao = criar_sessao()
    resumo: dict[str, int] = {}
    hoje = agora.date()
    for serie in series_da_fonte(carregar_catalogo(), "bcb_sgs"):
        chave = f"bcb_sgs:{serie.serie_id}"
        inicio = inicio_da_busca(estado.get(chave), serie.frequencia, settings.inicio_historico)
        registros = bcb_sgs.buscar(sessao, serie.codigo_origem, inicio, hoje)
        tabela = bcb_sgs.para_tabela(registros, serie.serie_id, serie.codigo_origem, agora)
        resumo[serie.serie_id] = tabela.num_rows
        if tabela.num_rows == 0:
            log.warning("%s: nenhum dado entre %s e %s", serie.serie_id, inicio, hoje)
            continue
        lake.gravar_parquet(
            tabela, f"landing/bcb_sgs/{serie.serie_id}__{_carimbo(agora)}.parquet"
        )
        estado[chave] = max(tabela.column("data_referencia").to_pylist()).isoformat()
        log.info("%s: %d linhas desde %s", serie.serie_id, tabela.num_rows, inicio)
    return resumo


def ingerir_focus(lake: Lake, settings: Settings, estado: dict, agora: datetime) -> dict[str, int]:
    sessao = criar_sessao()
    resumo: dict[str, int] = {}
    series_focus = series_da_fonte(carregar_catalogo(), "bcb_focus")
    indicadores = sorted({serie.codigo_origem for serie in series_focus})
    inicio_padrao = max(INICIO_FOCUS, settings.inicio_historico)
    for indicador in indicadores:
        chave = f"bcb_focus:{indicador}"
        desde = inicio_da_busca(estado.get(chave), "S", inicio_padrao)
        tabela = bcb_focus.para_tabela(bcb_focus.buscar(sessao, indicador, desde), agora)
        resumo[f"focus:{indicador}"] = tabela.num_rows
        if tabela.num_rows == 0:
            log.warning("Focus %s: nenhum dado desde %s", indicador, desde)
            continue
        lake.gravar_parquet(
            tabela, f"landing/bcb_focus/{_slug(indicador)}__{_carimbo(agora)}.parquet"
        )
        estado[chave] = max(tabela.column("data_coleta").to_pylist()).isoformat()
        log.info("Focus %s: %d linhas desde %s", indicador, tabela.num_rows, desde)
    return resumo


def ingerir_sidra(lake: Lake, settings: Settings, estado: dict, agora: datetime) -> dict[str, int]:
    # Sem marca d'água: as séries são pequenas e o IBGE revisa períodos antigos (o ajuste
    # sazonal muda a série toda), então buscar tudo é o jeito simples de não perder revisões.
    series = [
        (serie.codigo_origem, serie.frequencia)
        for serie in series_da_fonte(carregar_catalogo(), "ibge_sidra")
    ]
    consultas = [ibge_sidra.consulta_pib(categorias_pib()), *ibge_sidra.consultas_de_series(series)]

    sessao = criar_sessao()
    resumo: dict[str, int] = {}
    for consulta in consultas:
        tabela = ibge_sidra.para_tabela(ibge_sidra.buscar(sessao, consulta), consulta, agora)
        chave = f"ibge_sidra:{consulta.nome_arquivo}"
        resumo[chave] = tabela.num_rows
        if tabela.num_rows == 0:
            log.warning("SIDRA %s: resposta vazia", consulta.nome_arquivo)
            continue
        lake.gravar_parquet(
            tabela, f"landing/ibge_sidra/{consulta.nome_arquivo}__{_carimbo(agora)}.parquet"
        )
        ultimo = max(tabela.column("periodo").to_pylist())
        estado[chave] = ultimo.isoformat()  # só informativo
        log.info("SIDRA %s: %d valores até %s", consulta.nome_arquivo, tabela.num_rows, ultimo)
    return resumo


INGESTORES = {
    "bcb_sgs": ingerir_sgs,
    "bcb_focus": ingerir_focus,
    "ibge_sidra": ingerir_sidra,
}


def executar(fontes: list[str] | None = None) -> dict[str, int]:
    settings = carregar_settings()
    lake = Lake(settings.lake_uri)
    estado = lake.ler_json(ARQUIVO_ESTADO, {})
    agora = datetime.now(UTC)

    escolhidas = fontes or sorted(FONTES_SUPORTADAS)
    desconhecidas = set(escolhidas) - FONTES_SUPORTADAS
    if desconhecidas:
        raise ValueError(f"Fontes desconhecidas: {sorted(desconhecidas)}")

    resumo: dict[str, int] = {}
    for fonte in escolhidas:
        resumo.update(INGESTORES[fonte](lake, settings, estado, agora))
        # Grava o estado após cada fonte: se a próxima falhar, o progresso não se perde.
        lake.gravar_json(ARQUIVO_ESTADO, estado)
    return resumo
