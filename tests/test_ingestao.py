from datetime import date

import pyarrow as pa

from pulso.catalogo import FONTES_SUPORTADAS, carregar_catalogo
from pulso.ingestao import inicio_da_busca
from pulso.lake import Lake


def test_primeira_carga_comeca_no_historico():
    assert inicio_da_busca(None, "M", date(2000, 1, 1)) == date(2000, 1, 1)


def test_cargas_seguintes_voltam_a_janela_de_revisao():
    assert inicio_da_busca("2026-10-01", "D", date(2000, 1, 1)) == date(2026, 9, 16)
    assert inicio_da_busca("2026-07-01", "T", date(2000, 1, 1)) < date(2024, 1, 1)


def test_janela_de_revisao_nao_passa_do_inicio_do_historico():
    assert inicio_da_busca("2020-02-01", "T", date(2019, 1, 1)) == date(2019, 1, 1)


def test_catalogo_e_consistente():
    catalogo = carregar_catalogo()
    ids = [serie.serie_id for serie in catalogo]

    assert len(ids) == len(set(ids)), "serie_id duplicado no dim_serie.csv"
    assert {serie.fonte for serie in catalogo} <= FONTES_SUPORTADAS
    assert {serie.polaridade for serie in catalogo} <= {1, -1}
    assert {serie.frequencia for serie in catalogo} <= {"D", "S", "M", "T"}


def test_lake_grava_parquet_e_estado(tmp_path):
    lake = Lake(str(tmp_path))
    tabela = pa.table({"a": [1, 2]})

    caminho = lake.gravar_parquet(tabela, "landing/teste/arquivo.parquet")
    lake.gravar_json("_estado/marcas.json", {"serie": "2026-12-01", "acento": "Câmbio"})

    assert caminho.endswith("landing/teste/arquivo.parquet")
    assert lake.ler_json("_estado/marcas.json", {}) == {
        "serie": "2026-12-01",
        "acento": "Câmbio",
    }
    assert lake.ler_json("_estado/inexistente.json", {"padrao": True}) == {"padrao": True}
