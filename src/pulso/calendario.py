"""Agenda de divulgação das fontes: quando cada indicador saiu e quando sai de novo.

Usa as agendas oficiais do IBGE (API de calendário) e do Banco Central (arquivos .ics). Algumas
divulgações não têm agenda que dê para consultar e ficam marcadas como estimativa: dólar, Ibovespa
e juros futuros (todo dia útil) e o Novo CAGED (o FTP do MTE só mostra o que já foi publicado).

A agenda é buscada junto com a ingestão de cada fonte e guardada em
``_estado/calendario/<fonte>.json``. Ela é um complemento: se a consulta falhar, a ingestão segue
e vale a última agenda salva.
"""

from __future__ import annotations

import ftplib
import logging
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, timezone
from urllib.parse import quote

import requests

from pulso.fontes import mte_caged
from pulso.http import TIMEOUT_SEGUNDOS
from pulso.lake import Lake

log = logging.getLogger(__name__)

# Brasília, sem horário de verão desde 2019. Fixo porque o Windows não traz a base de fusos.
BRASILIA = timezone(timedelta(hours=-3))

URL_IBGE = "https://servicodados.ibge.gov.br/api/v3/calendario/{codigo}"
URL_BCB = "https://www.bcb.gov.br/api/exportarics/sitebcb/agendaics?lista={codigo}"

# O Copom decide no segundo dia da reunião, no começo da noite. A agenda só traz os dias.
HORA_COPOM = time(18, 30)


@dataclass(frozen=True)
class Divulgacao:
    id: str
    nome: str
    orgao: str
    frequencia: str
    fonte: str
    """Fonte da ingestão que traz o dado (e que busca a agenda)."""
    agenda: str | None
    """ibge, bcb, copom, mte ou None (dias úteis)."""
    codigo: str
    """Produto do IBGE ou nome da agenda do BCB."""
    serie: str
    """Chave do último dado disponível (ver ``ultimos_dados`` em painel.py)."""
    periodo: str = "M"
    """Como mostrar o último dado: D (dia), M (mês) ou T (trimestre)."""


_CREDITO = "Estatísticas monetárias e de crédito"

DIVULGACOES = [
    Divulgacao("dolar", "Dólar (PTAX)", "Banco Central", "Diária, em dias úteis",
               "bcb_sgs", None, "", "dolar_venda", "D"),
    Divulgacao("ibovespa", "Ibovespa", "B3, via Ipeadata", "Diária, em dias úteis",
               "ipeadata", None, "", "ibovespa", "D"),
    Divulgacao("juros_12m", "Juros futuros de 12 meses", "Anbima, via Ipeadata",
               "Diária, em dias úteis", "ipeadata", None, "", "juros_12m_ltn", "D"),
    Divulgacao("focus", "Boletim Focus", "Banco Central", "Semanal",
               "bcb_focus", "bcb", "Focus", "focus", "D"),
    Divulgacao("selic", "Meta da Selic (Copom)", "Banco Central", "8 reuniões por ano",
               "bcb_sgs", "copom", "Reuniões do Copom", "selic_meta", "D"),
    Divulgacao("ipca", "IPCA", "IBGE", "Mensal", "ibge_ipca", "ibge", "9256", "ipca"),
    Divulgacao("ipca15", "IPCA-15", "IBGE", "Mensal", "ibge_ipca", "ibge", "9260", "ipca15"),
    Divulgacao("pim", "Produção industrial (PIM)", "IBGE", "Mensal",
               "ibge_sidra", "ibge", "9294", "prod_industria_geral"),
    Divulgacao("pmc", "Vendas no varejo (PMC)", "IBGE", "Mensal",
               "ibge_sidra", "ibge", "9227", "pmc_restrita"),
    Divulgacao("pms", "Volume de serviços (PMS)", "IBGE", "Mensal",
               "ibge_sidra", "ibge", "9229", "pms_total"),
    Divulgacao("ibc_br", "IBC-Br", "Banco Central", "Mensal", "bcb_sgs", "bcb",
               "Índice de atividade econômica (IBC-Br)", "ibc_br"),
    Divulgacao("desocupacao", "Desemprego (PNAD Contínua)", "IBGE", "Mensal",
               "bcb_sgs", "ibge", "9171", "desocupacao"),
    Divulgacao("caged", "Novo CAGED", "Ministério do Trabalho", "Mensal",
               "ipeadata", "mte", "", "caged_saldo"),
    Divulgacao("credito", "Crédito e inadimplência", "Banco Central", "Mensal",
               "bcb_sgs", "bcb", _CREDITO, "concessoes_credito"),
    Divulgacao("endividamento", "Endividamento das famílias", "Banco Central", "Mensal",
               "bcb_sgs", "bcb", _CREDITO, "endividamento_familias"),
    Divulgacao("estatais", "Resultado das estatais", "Banco Central", "Mensal",
               "bcb_sgs", "bcb", "Estatísticas fiscais", "estatais_nfsp_total"),
    Divulgacao("pib", "PIB trimestral", "IBGE", "Trimestral",
               "ibge_sidra", "ibge", "9300", "pib", "T"),
]  # fmt: skip


def arquivo_calendario(fonte: str) -> str:
    return f"_estado/calendario/{fonte}.json"


# ---------- leitura das agendas: listas de {"em": instante ISO, "ref": período ou None} ----------


def ler_ibge(resposta: dict) -> list[dict]:
    """O IBGE publica o horário em UTC (12:00 = 9h de Brasília)."""
    datas = []
    for item in resposta["items"]:
        em = datetime.strptime(item["data_divulgacao"], "%d/%m/%Y %H:%M:%S").replace(tzinfo=UTC)
        ano, mes = item["ano_referencia_inicio"], item["mes_referencia_inicio"]
        datas.append({"em": em.isoformat(), "ref": date(ano, mes, 1).isoformat() if mes else None})
    return sorted(datas, key=lambda d: d["em"])


def ler_ics(texto: str) -> list[dict]:
    instantes = {
        datetime.strptime(m, "%Y%m%dT%H%M%S").replace(tzinfo=BRASILIA)
        for m in re.findall(r"^DTSTART[^:\r\n]*America/Sao_Paulo:(\d{8}T\d{6})", texto, re.M)
    }
    return [{"em": em.isoformat(), "ref": None} for em in sorted(instantes)]


def decisoes_copom(reunioes: list[dict]) -> list[dict]:
    """Fica só com o último dia de cada reunião, o da decisão."""
    dias = {datetime.fromisoformat(r["em"]).date() for r in reunioes}
    return [
        {"em": datetime.combine(d, HORA_COPOM, BRASILIA).isoformat(), "ref": None}
        for d in sorted(dias)
        if d + timedelta(days=1) not in dias
    ]


def buscar(sessao: requests.Session, agenda: str, codigo: str, hoje: date) -> list[dict]:
    if agenda == "ibge":
        janela = timedelta(days=200)  # cobre a divulgação anterior e a próxima do PIB
        params = {
            "qtd": 100,
            "de": (hoje - janela).strftime("%m-%d-%Y"),
            "ate": (hoje + janela).strftime("%m-%d-%Y"),
        }
        r = sessao.get(URL_IBGE.format(codigo=codigo), params=params, timeout=TIMEOUT_SEGUNDOS)
        r.raise_for_status()
        return ler_ibge(r.json())
    if agenda == "mte":
        # Só o mês mais novo: o MTE às vezes regrava pastas antigas, com data nova.
        mes, quando = max(mte_caged.meses_publicados(hoje).items())
        return [{"em": quando.isoformat(), "ref": mes.isoformat()}]
    r = sessao.get(URL_BCB.format(codigo=quote(codigo)), timeout=TIMEOUT_SEGUNDOS)
    r.raise_for_status()
    datas = ler_ics(r.content.decode("utf-8"))
    return decisoes_copom(datas) if agenda == "copom" else datas


def atualizar(lake: Lake, sessao: requests.Session, fonte: str, hoje: date) -> None:
    """Busca as agendas de uma fonte. Nunca derruba a ingestão: o que falhar fica como estava."""
    salvo = lake.ler_json(arquivo_calendario(fonte), {})
    vistas: dict[tuple[str, str], list[dict]] = {}
    for d in DIVULGACOES:
        if d.fonte != fonte or d.agenda is None:
            continue
        chave = (d.agenda, d.codigo)
        if chave not in vistas:
            try:
                vistas[chave] = buscar(sessao, d.agenda, d.codigo, hoje)
            except (OSError, EOFError, ftplib.Error, ValueError, KeyError, TypeError) as erro:
                log.warning("Agenda de %s indisponível, mantendo a anterior: %s", d.nome, erro)
                vistas[chave] = []
        if vistas[chave]:
            salvo[d.id] = vistas[chave]
    if salvo:
        lake.gravar_json(arquivo_calendario(fonte), salvo)


# ---------- linhas do painel ----------


# Feriados nacionais de data fixa (mês, dia). Os móveis não entram: a data é só uma estimativa.
FERIADOS = {(1, 1), (4, 21), (5, 1), (9, 7), (10, 12), (11, 2), (11, 15), (11, 20), (12, 25)}

INTERVALO_ESTIMADO = {"Semanal": 7, "Mensal": 30, "Trimestral": 91}


def _dia_util(dia: date) -> date:
    """O próprio dia ou o primeiro dia útil seguinte."""
    while dia.weekday() >= 5 or (dia.month, dia.day) in FERIADOS:
        dia += timedelta(days=1)
    return dia


def _estimar_proxima(d: Divulgacao, ultima: date, hoje: date) -> date | None:
    """Última divulgação mais o intervalo típico; se já passou, o próximo dia útil."""
    dias = 1 if d.agenda is None else INTERVALO_ESTIMADO.get(d.frequencia)
    if dias is None:
        return None
    return _dia_util(max(ultima + timedelta(days=dias), hoje + timedelta(days=1)))


def montar(lake: Lake, ultimos: dict[str, str], agora: datetime) -> list[dict]:
    """Uma linha por divulgação, com a última e a próxima datas em relação a ``agora``.

    ``ultimos`` traz o período mais recente que o painel tem de cada série. Quando a agenda diz
    que já saiu um período mais novo que esse, a linha vem com ``pendente``.
    """
    linhas = []
    for d in DIVULGACOES:
        datas = lake.ler_json(arquivo_calendario(d.fonte), {}).get(d.id, [])
        dado = ultimos.get(d.serie)
        passadas = [x for x in datas if datetime.fromisoformat(x["em"]) <= agora]
        futuras = [x for x in datas if datetime.fromisoformat(x["em"]) > agora]
        ultima = max(passadas, key=lambda x: datetime.fromisoformat(x["em"]), default=None)
        proxima = min(futuras, key=lambda x: datetime.fromisoformat(x["em"]), default=None)

        dia_ultima = None
        if ultima:
            dia_ultima = datetime.fromisoformat(ultima["em"]).astimezone(BRASILIA).date()
        elif d.agenda is None and dado:
            dia_ultima = date.fromisoformat(dado)

        # Sem data futura na agenda (dólar, CAGED ou calendário do ano seguinte ainda incompleto).
        estimada = proxima is None
        if proxima:
            dia_proxima = datetime.fromisoformat(proxima["em"]).astimezone(BRASILIA).date()
        else:
            dia_proxima = None
            if dia_ultima:
                dia_proxima = _estimar_proxima(d, dia_ultima, agora.astimezone(BRASILIA).date())

        linhas.append(
            {
                "nome": d.nome,
                "orgao": d.orgao,
                "frequencia": d.frequencia,
                "periodo": d.periodo,
                "dado": dado,
                "ultima": dia_ultima and dia_ultima.isoformat(),
                "proxima": dia_proxima and dia_proxima.isoformat(),
                "proxima_ref": proxima["ref"] if proxima else None,
                "estimada": estimada,
                "pendente": bool(ultima and ultima["ref"] and dado and ultima["ref"] > dado),
            }
        )
    return linhas
