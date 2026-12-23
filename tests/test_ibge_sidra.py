from datetime import date, datetime

import pytest

from pulso.catalogo import carregar_catalogo, categorias_pib, series_da_fonte
from pulso.fontes import ibge_sidra


@pytest.mark.parametrize(
    ("codigo", "frequencia", "esperado"),
    [
        ("199601", "T", date(1996, 1, 1)),
        ("202603", "T", date(2026, 7, 1)),
        ("202603", "M", date(2026, 3, 1)),  # mesmo código, outro significado
        ("202612", "M", date(2026, 12, 1)),
    ],
)
def test_periodo_sidra_depende_da_frequencia(codigo, frequencia, esperado):
    assert ibge_sidra.periodo_sidra(codigo, frequencia) == esperado


@pytest.mark.parametrize(
    ("codigo", "frequencia"), [("202605", "T"), ("202613", "M"), ("202601", "D")]
)
def test_periodo_sidra_rejeita_codigo_invalido(codigo, frequencia):
    with pytest.raises(ValueError):
        ibge_sidra.periodo_sidra(codigo, frequencia)


def _registro(variavel, categoria, periodo, valor):
    return {"D2C": variavel, "D3C": periodo, "D4C": categoria, "V": valor}


def test_para_tabela_ignora_valores_indisponiveis_e_ordena():
    consulta = ibge_sidra.consulta_pib(["90707", "93406"])
    registros = [
        _registro("6564", "90707", "202603", "-0.4"),
        _registro("6564", "90707", "202602", "0.9"),
        _registro("6561", "90707", "202603", "1.1"),
        _registro("6564", "93406", "199601", "..."),  # indisponível no SIDRA
        _registro("6564", "93406", "199602", "-"),
    ]

    tabela = ibge_sidra.para_tabela(registros, consulta, datetime(2026, 12, 11, 12, 0))

    assert tabela.schema == ibge_sidra.SCHEMA
    assert tabela.column("tabela").to_pylist() == ["5932"] * 3
    assert tabela.column("variavel").to_pylist() == ["6561", "6564", "6564"]
    assert tabela.column("periodo").to_pylist() == [
        date(2026, 7, 1),
        date(2026, 4, 1),
        date(2026, 7, 1),
    ]
    assert tabela.column("valor").to_pylist() == [1.1, 0.9, -0.4]


def test_consultas_de_series_agrupa_categorias_da_mesma_tabela():
    consultas = ibge_sidra.consultas_de_series(
        [
            ("8887/12607/543/129301", "M"),
            ("8887/12607/543/129278", "M"),
            ("8888/12607/544/129314", "M"),
        ]
    )

    assert [(c.tabela, c.categorias) for c in consultas] == [
        ("8887", ("129278", "129301")),
        ("8888", ("129314",)),
    ]
    assert consultas[0].nome_arquivo == "t8887_c543_v12607"


def test_consultas_de_series_rejeita_codigo_mal_formado():
    with pytest.raises(ValueError):
        ibge_sidra.consultas_de_series([("8887/12607/129278", "M")])


def test_catalogos_do_ibge_sao_validos():
    categorias = categorias_pib()
    assert "90707" in categorias  # PIB a preços de mercado
    assert len(categorias) == len(set(categorias))

    series = series_da_fonte(carregar_catalogo(), "ibge_sidra")
    assert series, "dim_serie deveria ter séries do SIDRA"
    # Todas precisam virar consultas válidas (formato tabela/variavel/classificacao/categoria).
    ibge_sidra.consultas_de_series([(s.codigo_origem, s.frequencia) for s in series])


def test_consultas_de_series_aceita_segunda_classificacao_fixa():
    consultas = ibge_sidra.consultas_de_series(
        [
            ("8688/7168/12355/106869/11046/56726", "M"),
            ("5906/7168/11046/56726", "M"),
        ]
    )

    assert [(c.tabela, c.categorias, c.filtro) for c in consultas] == [
        ("5906", ("56726",), None),
        ("8688", ("106869",), ("11046", "56726")),
    ]
    assert consultas[1].nome_arquivo == "t8688_c12355_v7168_c11046-56726"


def test_buscar_inclui_o_filtro_na_url():
    consulta = ibge_sidra.consultas_de_series([("8688/7168/12355/106869/11046/56726", "M")])[0]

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
    assert ibge_sidra.buscar(sessao, consulta) == []
    assert sessao.url.endswith("/c12355/106869/c11046/56726")


def test_consultas_de_series_rejeita_mesma_categoria_com_filtros_diferentes():
    with pytest.raises(ValueError):
        ibge_sidra.consultas_de_series(
            [
                ("8688/7168/12355/106869/11046/56726", "M"),
                ("8688/7168/12355/106869/11046/56725", "M"),
            ]
        )
