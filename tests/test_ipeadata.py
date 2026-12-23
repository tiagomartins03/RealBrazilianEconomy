from datetime import date, datetime

from pulso.fontes import ipeadata


def test_para_tabela_usa_so_a_data_e_ignora_nulos():
    registros = [
        {"VALDATA": "2026-10-01T00:00:00-03:00", "VALVALOR": 3271.0},
        {"VALDATA": "2026-09-01T00:00:00-03:00", "VALVALOR": 123802.0},
        {"VALDATA": "2026-08-01T00:00:00-03:00", "VALVALOR": None},
    ]

    tabela = ipeadata.para_tabela(
        registros, "caged_saldo", "CAGED12_SALDONAJU12", datetime(2026, 12, 22, 12, 0)
    )

    assert tabela.schema == ipeadata.SCHEMA
    assert tabela.column("data_referencia").to_pylist() == [date(2026, 9, 1), date(2026, 10, 1)]
    assert tabela.column("valor").to_pylist() == [123802.0, 3271.0]
    assert set(tabela.column("serie_id").to_pylist()) == {"caged_saldo"}


def test_para_tabela_vazia_mantem_o_schema():
    tabela = ipeadata.para_tabela([], "x", "Y", datetime(2026, 1, 1))
    assert tabela.num_rows == 0
    assert tabela.schema == ipeadata.SCHEMA
