import json
import re
from datetime import date

from pulso.painel import MARCADOR, TEMPLATE, _valor_json, renderizar


def test_template_tem_marcador():
    assert MARCADOR in TEMPLATE.read_text(encoding="utf-8")


def test_valor_json_converte_datas_e_arredonda():
    assert _valor_json(date(2026, 1, 1)) == "2026-01-01"
    assert _valor_json(1.234567) == 1.2346
    assert _valor_json("x") == "x"


def test_renderizar_embute_dados_sem_quebrar_script():
    dados = {"nota": "</script><b>injeção</b>", "risco": []}
    html = renderizar(dados)

    assert MARCADOR not in html
    # Só as tags <script> do próprio template podem existir no HTML.
    assert html.count("</script>") == 2
    carga = re.search(r"const D = (\{.*?\});\n", html, re.S).group(1)
    assert json.loads(carga.replace("<\\/", "</")) == dados


def test_coletar_dados_com_o_arquivo_ja_aberto_pelo_dbt_no_mesmo_processo(tmp_path, monkeypatch):
    """`pulso atualizar` roda o dbt e o painel no mesmo processo (ver painel.coletar_dados)."""
    import duckdb

    from pulso import painel

    banco = tmp_path / "pulso.duckdb"
    aberta_pelo_dbt = duckdb.connect(str(banco))
    aberta_pelo_dbt.execute("create table t as select 42 as x")
    monkeypatch.setattr(painel, "CONSULTAS", {"t": "select x from t"})
    try:
        assert painel.coletar_dados(banco)["t"] == [{"x": 42}]
    finally:
        aberta_pelo_dbt.close()


def test_compactar_itens_inflacao_agrupa_por_indice_e_mes():
    from pulso.painel import compactar_itens_inflacao

    base = {"nivel": 4, "codigo": "1103028", "grupo": "Alimentação e bebidas"}
    linhas = [
        {
            **base,
            "indice": "ipca15",
            "periodo": "2026-11-01",
            "categoria": "7323",
            "nome": "Tomate (antigo)",
            "variacao_mensal": 1.234,
            "variacao_12m": None,
            "peso": 0.43312,
            "impacto_pp": 0.005345,
            "impacto_12m_pp": None,
        },
        {
            **base,
            "indice": "ipca15",
            "periodo": "2026-12-01",
            "categoria": "7323",
            "nome": "Tomate",
            "variacao_mensal": 16.52,
            "variacao_12m": 161.3,
            "peso": 0.433,
            "impacto_pp": 0.0716,
            "impacto_12m_pp": 0.32,
        },
    ]

    c = compactar_itens_inflacao(linhas)

    assert c["categorias"] == {"7323": ["1103028", "Tomate", 4, "Alimentação e bebidas"]}
    assert c["valores"]["ipca15"]["2026-11-01"] == [["7323", 1.23, None, 0.433, 0.005, None]]
    assert c["valores"]["ipca15"]["2026-12-01"] == [["7323", 16.52, 161.3, 0.433, 0.072, 0.32]]


def test_semanal_usa_a_ultima_cotacao_de_segunda_a_domingo():
    import duckdb

    from pulso.painel import CONSULTAS

    con = duckdb.connect()
    con.execute("create schema gold")
    con.execute("""
        create table gold.fct_observacao as
        select * from (values
            ('dolar_venda', date '2026-10-22', 5.00),
            ('dolar_venda', date '2026-10-23', 5.04),  -- sexta antes do segundo turno (25/10)
            ('dolar_venda', date '2026-10-26', 5.30),
            ('dolar_venda', date '2026-10-30', 5.42),
            ('selic_meta', date '2026-10-31', 13.75),
            ('juros_12m_ltn', date '2014-10-26', 11.95),  -- data trocada na origem: descartada
            ('juros_12m_swap', date '2014-10-24', 11.82),
            ('juros_12m_ltn', date '2026-10-30', 14.32)
        ) as t (serie_id, data_referencia, valor)
    """)
    linhas = con.execute(CONSULTAS["semanal"]).fetchall()
    assert [(i, s, d, float(v)) for i, s, d, v in linhas] == [
        ("dolar_venda", date(2026, 10, 19), date(2026, 10, 23), 5.04),
        ("dolar_venda", date(2026, 10, 26), date(2026, 10, 30), 5.42),
        ("juros_12m", date(2014, 10, 20), date(2014, 10, 24), 11.82),
        ("juros_12m", date(2026, 10, 26), date(2026, 10, 30), 14.32),
    ]
