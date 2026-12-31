from datetime import UTC, date, datetime

import pytest
import requests

from pulso import calendario
from pulso.catalogo import FONTES_SUPORTADAS
from pulso.lake import Lake

ICS = (
    "BEGIN:VTIMEZONE\r\nTZID:America/Sao_Paulo\r\nEND:VTIMEZONE\r\n"
    "DTSTART;TZID=America/Sao_Paulo:20270127T000000\r\n"
    "DTSTART;TZID=America/Sao_Paulo:20270126T000000\r\n"
    "DTSTART;TZID=America/Sao_Paulo:20261209T000000\r\n"
)
AGORA = datetime(2026, 12, 30, 17, tzinfo=UTC)


def _linha(lake, id_, ultimos, agora=AGORA):
    nome = next(d.nome for d in calendario.DIVULGACOES if d.id == id_)
    return next(x for x in calendario.montar(lake, ultimos, agora) if x["nome"] == nome)


def test_divulgacoes_consistentes():
    ids = [d.id for d in calendario.DIVULGACOES]
    assert len(ids) == len(set(ids))
    assert {d.fonte for d in calendario.DIVULGACOES} == FONTES_SUPORTADAS


def test_copom_fica_so_com_o_dia_da_decisao():
    decisoes = calendario.decisoes_copom(calendario.ler_ics(ICS))
    assert [d["em"][:10] for d in decisoes] == ["2026-12-09", "2027-01-27"]


def test_ibge_ultima_proxima_e_dado_pendente(tmp_path):
    def item(data, ano, mes):
        return {
            "data_divulgacao": data,
            "ano_referencia_inicio": ano,
            "mes_referencia_inicio": mes,
        }

    datas = calendario.ler_ibge(
        {
            "items": [
                item("12/01/2027 12:00:00", 2026, 12),
                item("11/12/2026 12:00:00", 2026, 11),
            ]
        }
    )
    lake = Lake(str(tmp_path))
    lake.gravar_json(calendario.arquivo_calendario("ibge_ipca"), {"ipca": datas})

    linha = _linha(lake, "ipca", {"ipca": "2026-11-01"})
    assert (linha["ultima"], linha["proxima"]) == ("2026-12-11", "2027-01-12")
    assert linha["proxima_ref"] == "2026-12-01"
    assert not linha["pendente"] and not linha["estimada"]
    assert _linha(lake, "ipca", {"ipca": "2026-10-01"})["pendente"]

    # No dia da divulgação, o horário (9h de Brasília) decide se ela já saiu.
    antes = _linha(lake, "ipca", {}, datetime(2027, 1, 12, 11, 59, tzinfo=UTC))
    assert (antes["ultima"], antes["proxima"]) == ("2026-12-11", "2027-01-12")
    depois = _linha(lake, "ipca", {}, datetime(2027, 1, 12, 12, 1, tzinfo=UTC))
    assert (depois["ultima"], depois["proxima"]) == ("2027-01-12", "2027-02-11")
    assert depois["estimada"]  # acabou a agenda: estima pelo intervalo típico


def test_estimativas_caem_em_dia_util(tmp_path):
    lake = Lake(str(tmp_path))
    lake.gravar_json(
        calendario.arquivo_calendario("ipeadata"),
        {"caged": [{"em": "2026-12-02T17:06:06.657-03:00", "ref": None}]},
    )
    caged = _linha(lake, "caged", {})
    assert caged["estimada"]
    assert caged["proxima"] == "2027-01-04"  # 1º/jan é feriado, seguido do fim de semana
    sexta = _linha(
        lake, "dolar", {"dolar_venda": "2026-12-18"}, datetime(2026, 12, 18, 22, tzinfo=UTC)
    )
    assert (sexta["ultima"], sexta["proxima"]) == ("2026-12-18", "2026-12-21")


def test_sem_agenda_nao_inventa_data(tmp_path):
    linha = _linha(Lake(str(tmp_path)), "pib", {"pib": "2026-07-01"})
    assert linha["ultima"] is None and linha["proxima"] is None


@pytest.mark.parametrize("resultado", [requests.ConnectionError("fora do ar"), []])
def test_falha_na_agenda_mantem_a_anterior(tmp_path, monkeypatch, resultado):
    def buscar(*args):
        if isinstance(resultado, Exception):
            raise resultado
        return resultado

    monkeypatch.setattr(calendario, "buscar", buscar)
    lake = Lake(str(tmp_path))
    salvo = {"focus": [{"em": "2027-01-04T08:30:00-03:00", "ref": None}]}
    lake.gravar_json(calendario.arquivo_calendario("bcb_focus"), salvo)

    calendario.atualizar(lake, None, "bcb_focus", date(2026, 12, 30))

    assert lake.ler_json(calendario.arquivo_calendario("bcb_focus"), None) == salvo


def test_series_das_estatais_ficam_fora_da_analise_de_tendencia():
    """A aba das estatais lê o fato direto; déficit positivo não pode entrar no índice de risco."""
    import csv
    from pathlib import Path

    seed = Path(__file__).parents[1] / "dbt" / "seeds" / "dim_serie.csv"
    with seed.open(encoding="utf-8", newline="") as f:
        estatais = {s["codigo_origem"]: s for s in csv.DictReader(f) if "estatais" in s["serie_id"]}
    assert set(estatais) == {"4645", "4646", "4647", "4648"}
    assert {s["nas_tendencias"] for s in estatais.values()} == {"false"}
