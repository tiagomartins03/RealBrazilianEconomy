from datetime import date, datetime

import pytest

from pulso.fontes import ibge_ipca


@pytest.mark.parametrize(
    ("rotulo", "esperado"),
    [
        ("Índice geral", ("", "Índice geral", 0)),
        ("1.Alimentação e bebidas", ("1", "Alimentação e bebidas", 1)),
        ("11.Alimentação no domicílio", ("11", "Alimentação no domicílio", 2)),
        ("1101.Cereais e leguminosas", ("1101", "Cereais e leguminosas", 3)),
        ("1103028.Tomate", ("1103028", "Tomate", 4)),
        ("2202003.Energia elétrica residencial", ("2202003", "Energia elétrica residencial", 4)),
    ],
)
def test_separar_nome(rotulo, esperado):
    assert ibge_ipca.separar_nome(rotulo) == esperado


def test_separar_nome_rejeita_codigo_de_tamanho_desconhecido():
    with pytest.raises(ValueError):
        ibge_ipca.separar_nome("123.Algo")


def _registro(variavel, categoria, nome, periodo, valor):
    return {"D2C": variavel, "D3C": periodo, "D4C": categoria, "D4N": nome, "V": valor}


def test_para_tabela_traduz_variaveis_e_ignora_indisponiveis():
    indice = ibge_ipca.INDICES["ipca15"]
    registros = [
        _registro("355", "7169", "Índice geral", "202612", "0.67"),
        _registro("357", "7169", "Índice geral", "202612", "100.0000"),
        _registro("355", "7323", "1103028.Tomate", "202612", "16.52"),
        _registro("357", "7323", "1103028.Tomate", "202612", "0.4330"),
        _registro("1120", "7323", "1103028.Tomate", "202612", "..."),  # indisponível
        _registro("999", "7323", "1103028.Tomate", "202612", "1.0"),  # variável não pedida
    ]

    tabela = ibge_ipca.para_tabela(registros, indice, datetime(2026, 12, 23, 12, 0))

    assert tabela.schema == ibge_ipca.SCHEMA
    linhas = tabela.to_pylist()
    assert len(linhas) == 4
    tomate = {x["variavel"]: x["valor"] for x in linhas if x["categoria"] == "7323"}
    assert tomate == {"variacao_mensal": 16.52, "peso": 0.433}
    assert {x["nivel"] for x in linhas if x["categoria"] == "7323"} == {4}
    assert {x["periodo"] for x in linhas} == {date(2026, 12, 1)}
    assert {x["indice"] for x in linhas} == {"ipca15"}


def test_buscar_ano_monta_a_url_e_tira_o_cabecalho():
    class Sessao:
        def get(self, url, timeout):
            self.url = url

            class Resposta:
                def raise_for_status(self):
                    pass

                def json(self):
                    return [{"cabecalho": True}]

            return Resposta()

    sessao = Sessao()
    assert ibge_ipca.buscar_ano(sessao, ibge_ipca.INDICES["ipca"], 2026) == []
    assert "/t/7060/" in sessao.url
    assert "/v/63,69,2265,66/" in sessao.url
    assert sessao.url.endswith("/p/202601-202612/c315/all")
