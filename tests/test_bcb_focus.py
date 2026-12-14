from datetime import date, datetime
from urllib.parse import unquote

from pulso.fontes import bcb_focus


def test_url_codifica_filtro_sem_sinal_de_mais():
    url = bcb_focus.montar_url("PIB Total", date(2026, 1, 1), pular=1000)

    assert "+" not in url
    decodificada = unquote(url)
    assert "Indicador eq 'PIB Total'" in decodificada
    assert "Data ge '2026-01-01'" in decodificada
    assert "$skip=1000" in decodificada


def test_para_tabela_descarta_referencias_nao_anuais():
    registros = [
        {
            "Indicador": "IPCA",
            "Data": "2026-12-04",
            "DataReferencia": "2026",
            "Media": 5.1,
            "Mediana": 5.17,
            "DesvioPadrao": 0.1,
            "Minimo": 4.9,
            "Maximo": 5.4,
            "numeroRespondentes": 110,
        },
        {"Indicador": "IPCA", "Data": "2026-12-04", "DataReferencia": "invalido"},
    ]

    tabela = bcb_focus.para_tabela(registros, datetime(2026, 12, 11))

    assert tabela.num_rows == 1
    assert tabela.column("ano_referencia").to_pylist() == [2026]
    assert tabela.column("data_coleta").to_pylist() == [date(2026, 12, 4)]
    assert tabela.column("mediana").to_pylist() == [5.17]
