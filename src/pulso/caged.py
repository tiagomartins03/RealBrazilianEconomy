"""Novo CAGED: compara o Ipeadata com o MTE e fica com o dado mais novo.

- O **Ipeadata** traz a série pronta desde 2020, mas atualiza alguns dias depois.
- O **MTE** publica os microdados no dia da divulgação (ver ``fontes/mte_caged.py``).

A série mais nova vence. No empate vale o Ipeadata, que traz a série inteira já revisada. Quando
o MTE está na frente, os meses que faltam são somados à série que já se tem. O resultado fica em
``_estado/caged.json``: assim os microdados são baixados uma vez só, e um Ipeadata ainda atrasado
não desfaz as revisões que vieram do MTE.
"""

from __future__ import annotations

import logging
from datetime import date, datetime

import requests

from pulso.catalogo import Serie
from pulso.fontes import ipeadata, mte_caged
from pulso.lake import Lake

log = logging.getLogger(__name__)

ARQUIVO = "_estado/caged.json"
SERIES = ("caged_admissoes", "caged_desligamentos", "caged_saldo")

# {"mes": último mês, "fonte": "ipeadata" ou "mte", "valores": {serie_id: {mês: valor}}}
Retrato = dict


def ler_ipeadata(sessao: requests.Session, codigos: dict[str, str]) -> Retrato:
    valores = {}
    for serie_id in SERIES:
        registros = ipeadata.buscar(sessao, codigos[serie_id])
        valores[serie_id] = {
            r["VALDATA"][:10]: float(r["VALVALOR"]) for r in registros if r["VALVALOR"] is not None
        }
    # Se só parte das séries já virou o mês, vale o último mês que as três têm.
    mes = min(max(v) for v in valores.values())
    return {
        "mes": mes,
        "fonte": "ipeadata",
        "valores": {s: {m: x for m, x in v.items() if m <= mes} for s, v in valores.items()},
    }


def somar(base: Retrato, mes: date, ajustes: mte_caged.Ajustes) -> Retrato:
    """Avança a série um mês com os microdados, revisando também os meses anteriores."""
    valores = {s: dict(v) for s, v in base["valores"].items()}
    primeiro = min(valores["caged_saldo"])
    for m, (admissoes, desligamentos) in ajustes.items():
        iso = m.isoformat()
        if not primeiro <= iso <= mes.isoformat():
            continue
        for serie_id, n in zip(
            SERIES, (admissoes, desligamentos, admissoes - desligamentos), strict=True
        ):
            valores[serie_id][iso] = valores[serie_id].get(iso, 0.0) + n
    return {"mes": mes.isoformat(), "fonte": "mte", "valores": valores}


def _tentar(nome: str, funcao, *args):
    """Uma fonte fora do ar (ou com formato novo) não impede o uso da outra."""
    try:
        return funcao(*args)
    except Exception as erro:
        log.warning("CAGED: %s indisponível: %s: %s", nome, type(erro).__name__, erro)
        return None


def mais_novo(salvo: Retrato | None, sessao, codigos: dict[str, str], hoje: date) -> Retrato:
    do_ipeadata = _tentar("Ipeadata", ler_ipeadata, sessao, codigos)
    publicados = _tentar("MTE", mte_caged.meses_publicados, hoje)
    if do_ipeadata is None and publicados is None:
        raise RuntimeError("CAGED: Ipeadata e MTE indisponíveis")
    log.info(
        "CAGED, último mês: Ipeadata %s, MTE %s, projeto %s",
        do_ipeadata["mes"][:7] if do_ipeadata else "?",
        f"{max(publicados):%Y-%m}" if publicados else "?",
        salvo["mes"][:7] if salvo else "nenhum",
    )

    atual = salvo
    if do_ipeadata and (salvo is None or do_ipeadata["mes"] >= salvo["mes"]):
        atual = do_ipeadata
    if atual is None:
        raise RuntimeError("CAGED: a primeira carga precisa do Ipeadata, que tem o histórico")

    for mes in sorted(m for m in publicados or {} if m.isoformat() > atual["mes"]):
        ultimo = date.fromisoformat(atual["mes"])
        if (mes.year * 12 + mes.month) - (ultimo.year * 12 + ultimo.month) != 1:
            log.warning("CAGED: falta a pasta de um mês antes de %s no MTE", f"{mes:%Y-%m}")
            break
        ajustes = _tentar(f"MTE {mes:%Y-%m}", mte_caged.baixar_ajustes, mes)
        if ajustes is None:
            break
        atual = somar(atual, mes, ajustes)
    return atual


def ingerir(
    lake: Lake, sessao: requests.Session, series: list[Serie], estado: dict, agora: datetime
) -> dict[str, int]:
    """Grava na landing só quando há mês novo ou revisão. Sem novidade, devolve zeros."""
    codigos = {s.serie_id: s.codigo_origem for s in series}
    salvo = lake.ler_json(ARQUIVO, None)
    atual = mais_novo(salvo, sessao, codigos, agora.date())
    if salvo and atual["valores"] == salvo["valores"]:
        log.info("CAGED: nada novo, segue em %s", salvo["mes"][:7])
        return dict.fromkeys(SERIES, 0)

    resumo = {}
    for serie_id in SERIES:
        registros = [{"VALDATA": m, "VALVALOR": v} for m, v in atual["valores"][serie_id].items()]
        origem = codigos[serie_id] if atual["fonte"] == "ipeadata" else f"MTE/{atual['mes'][:7]}"
        tabela = ipeadata.para_tabela(registros, serie_id, origem, agora)
        lake.gravar_parquet(tabela, f"landing/ipeadata/{serie_id}__{agora:%Y%m%dT%H%M%SZ}.parquet")
        estado[f"ipeadata:{serie_id}"] = atual["mes"]  # só informativo
        resumo[serie_id] = tabela.num_rows
    lake.gravar_json(ARQUIVO, atual)
    log.info("CAGED: gravado até %s, vindo de %s", atual["mes"][:7], atual["fonte"])
    return resumo
