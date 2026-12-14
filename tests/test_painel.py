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
