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

import pyarrow as pa
import requests

from pulso import caged, calendario
from pulso.catalogo import FONTES_SUPORTADAS, carregar_catalogo, categorias_pib, series_da_fonte
from pulso.config import Settings, carregar_settings
from pulso.fontes import bcb_focus, bcb_sgs, ibge_ipca, ibge_sidra, ipeadata
from pulso.http import criar_sessao
from pulso.lake import Lake

log = logging.getLogger(__name__)

# Até dez/2026 todas as marcas d'água ficavam num arquivo só. Ele ainda é lido uma vez por fonte,
# para migrar, mas não é mais gravado.
ARQUIVO_ESTADO_LEGADO = "_estado/marcas_dagua.json"


def arquivo_estado(fonte: str) -> str:
    """Um arquivo de marcas d'água por fonte.

    No Airflow cada fonte é uma tarefa paralela: com um arquivo único, duas tarefas leriam o
    mesmo conteúdo e a última a gravar apagaria as marcas da outra.
    """
    return f"_estado/marcas_dagua/{fonte}.json"


def ler_estado(lake: Lake, fonte: str) -> dict[str, str]:
    estado = lake.ler_json(arquivo_estado(fonte), None)
    if estado is None:
        legado = lake.ler_json(ARQUIVO_ESTADO_LEGADO, {})
        estado = {chave: valor for chave, valor in legado.items() if chave.startswith(f"{fonte}:")}
    return estado


# Quanto voltar a partir da última data recebida, para capturar revisões.
JANELA_REVISAO = {
    "D": timedelta(days=15),
    "S": timedelta(days=21),
    "M": timedelta(days=400),  # CAGED/IBC-Br revisam meses anteriores
    "T": timedelta(days=3 * 365),  # o IBGE revisa vários trimestres do PIB
}

# O ajuste sazonal é reestimado para a série inteira a cada mês. Com a janela de revisão, a série
# ficaria com um pedaço de cada estimativa e um salto falso na emenda: busca-se tudo sempre.
SERIES_INTEIRAS = {"caged_estoque_dessaz", "pib_trimestral"}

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
    # Data de Brasília: depois das 21h, em UTC já é amanhã, e o SGS devolveria a Selic de amanhã.
    hoje = agora.astimezone(calendario.BRASILIA).date()
    for serie in series_da_fonte(carregar_catalogo(), "bcb_sgs"):
        chave = f"bcb_sgs:{serie.serie_id}"
        marca = None if serie.serie_id in SERIES_INTEIRAS else estado.get(chave)
        inicio = inicio_da_busca(marca, serie.frequencia, settings.inicio_historico)
        registros = bcb_sgs.buscar(sessao, serie.codigo_origem, inicio, hoje)
        tabela = bcb_sgs.para_tabela(registros, serie.serie_id, serie.codigo_origem, agora)
        resumo[serie.serie_id] = tabela.num_rows
        if tabela.num_rows == 0:
            log.warning("%s: nenhum dado entre %s e %s", serie.serie_id, inicio, hoje)
            continue
        lake.gravar_parquet(tabela, f"landing/bcb_sgs/{serie.serie_id}__{_carimbo(agora)}.parquet")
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


def ingerir_ipca(lake: Lake, settings: Settings, estado: dict, agora: datetime) -> dict[str, int]:
    # O IBGE não revisa o IPCA: basta rebuscar o ano da última divulgação vista em diante
    # (o ano todo, por simplicidade: são ~21 mil valores numa chamada).
    sessao = criar_sessao()
    resumo: dict[str, int] = {}
    for indice in ibge_ipca.INDICES.values():
        chave = f"ibge_ipca:{indice.nome}"
        marca = estado.get(chave)
        primeiro = max(indice.primeiro_ano, settings.inicio_historico.year)
        inicio = date.fromisoformat(marca).year if marca else primeiro
        tabelas = [
            ibge_ipca.para_tabela(ibge_ipca.buscar_ano(sessao, indice, ano), indice, agora)
            for ano in range(inicio, agora.year + 1)
        ]
        tabela = pa.concat_tables(tabelas)
        resumo[chave] = tabela.num_rows
        if tabela.num_rows == 0:
            log.warning("IPCA %s: nenhum dado desde %s", indice.nome, inicio)
            continue
        lake.gravar_parquet(tabela, f"landing/ibge_ipca/{indice.nome}__{_carimbo(agora)}.parquet")
        ultimo = max(tabela.column("periodo").to_pylist())
        estado[chave] = ultimo.isoformat()
        log.info("IPCA %s: %d valores de %s até %s", indice.nome, tabela.num_rows, inicio, ultimo)
    return resumo


def ingerir_ipeadata(
    lake: Lake, settings: Settings, estado: dict, agora: datetime
) -> dict[str, int]:
    sessao = criar_sessao()
    resumo: dict[str, int] = {}
    series = series_da_fonte(carregar_catalogo(), "ipeadata")
    # O CAGED tem duas fontes, Ipeadata e MTE: entra a que estiver mais nova.
    do_caged = [s for s in series if s.serie_id in caged.SERIES]
    resumo.update(caged.ingerir(lake, sessao, do_caged, estado, agora))
    for serie in (s for s in series if s.serie_id not in caged.SERIES):
        chave = f"ipeadata:{serie.serie_id}"
        try:
            registros = ipeadata.buscar(sessao, serie.codigo_origem)
        except requests.RequestException as erro:
            # O CAGED pode ter vindo do MTE: as séries de mercado ficam para a próxima execução.
            log.warning("Ipeadata indisponível, séries de mercado não atualizadas: %s", erro)
            break
        # A API manda a série inteira (o Ibovespa, desde 1993): fica só a janela de revisão.
        marca = estado.get(chave)
        inicio = inicio_da_busca(marca, serie.frequencia, settings.inicio_historico).isoformat()
        registros = [r for r in registros if r["VALDATA"][:10] >= inicio]
        if marca and registros and max(r["VALDATA"][:10] for r in registros) <= marca:
            log.info("%s: nada novo, segue em %s", serie.serie_id, marca)
            resumo[serie.serie_id] = 0
            continue
        tabela = ipeadata.para_tabela(registros, serie.serie_id, serie.codigo_origem, agora)
        resumo[serie.serie_id] = tabela.num_rows
        if tabela.num_rows == 0:
            log.warning("Ipeadata %s: resposta vazia", serie.codigo_origem)
            continue
        lake.gravar_parquet(tabela, f"landing/ipeadata/{serie.serie_id}__{_carimbo(agora)}.parquet")
        ultimo = max(tabela.column("data_referencia").to_pylist())
        estado[chave] = ultimo.isoformat()
        log.info("%s: %d linhas até %s", serie.serie_id, tabela.num_rows, ultimo)
    return resumo


INGESTORES = {
    "bcb_sgs": ingerir_sgs,
    "bcb_focus": ingerir_focus,
    "ibge_sidra": ingerir_sidra,
    "ibge_ipca": ingerir_ipca,
    "ipeadata": ingerir_ipeadata,
}


def executar(fontes: list[str] | None = None) -> dict[str, int]:
    settings = carregar_settings()
    lake = Lake(settings.lake_uri)
    agora = datetime.now(UTC)

    escolhidas = fontes or sorted(FONTES_SUPORTADAS)
    desconhecidas = set(escolhidas) - FONTES_SUPORTADAS
    if desconhecidas:
        raise ValueError(f"Fontes desconhecidas: {sorted(desconhecidas)}")

    resumo: dict[str, int] = {}
    for fonte in escolhidas:
        estado = ler_estado(lake, fonte)
        resumo.update(INGESTORES[fonte](lake, settings, estado, agora))
        # Grava o estado após cada fonte: se a próxima falhar, o progresso não se perde.
        lake.gravar_json(arquivo_estado(fonte), estado)
        calendario.atualizar(lake, criar_sessao(), fonte, agora.date())
    return resumo
