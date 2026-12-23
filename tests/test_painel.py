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
