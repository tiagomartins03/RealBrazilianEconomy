from datetime import UTC, date, datetime

import pyarrow as pa
import requests

from pulso import ingestao
from pulso.catalogo import FONTES_SUPORTADAS, carregar_catalogo
from pulso.ingestao import ARQUIVO_ESTADO_LEGADO, arquivo_estado, inicio_da_busca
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


def test_estado_por_fonte_migra_o_legado_e_nao_mistura_fontes(tmp_path, monkeypatch):
    monkeypatch.setenv("PULSO_LAKE_URI", tmp_path.as_posix())
    lake = Lake(tmp_path.as_posix())
    lake.gravar_json(
        ARQUIVO_ESTADO_LEGADO, {"bcb_sgs:selic": "2026-01-01", "ipeadata:x": "2026-02-01"}
    )
    vistos = {}
    monkeypatch.setattr(ingestao.calendario, "atualizar", lambda *a: None)  # sem rede

    def ingestor(fonte, nova):
        def rodar(lake, settings, estado, agora):
            vistos[fonte] = dict(estado)
            estado[f"{fonte}:{nova}"] = "2026-12-01"
            return {}

        return rodar

    monkeypatch.setitem(ingestao.INGESTORES, "bcb_sgs", ingestor("bcb_sgs", "dolar"))
    monkeypatch.setitem(ingestao.INGESTORES, "ipeadata", ingestor("ipeadata", "y"))

    # Como duas tarefas paralelas do Airflow: cada uma só grava o arquivo da sua fonte.
    ingestao.executar(["bcb_sgs"])
    ingestao.executar(["ipeadata"])

    assert vistos == {
        "bcb_sgs": {"bcb_sgs:selic": "2026-01-01"},
        "ipeadata": {"ipeadata:x": "2026-02-01"},
    }
    assert lake.ler_json(arquivo_estado("bcb_sgs"), None) == {
        "bcb_sgs:selic": "2026-01-01",
        "bcb_sgs:dolar": "2026-12-01",
    }
    assert lake.ler_json(arquivo_estado("ipeadata"), None) == {
        "ipeadata:x": "2026-02-01",
        "ipeadata:y": "2026-12-01",
    }


def test_sgs_de_noite_nao_pede_o_dia_seguinte(tmp_path, monkeypatch):
    fins = set()

    def buscar(sessao, codigo, inicio, fim):
        fins.add(fim)
        return []

    monkeypatch.setattr(ingestao.bcb_sgs, "buscar", buscar)
    # 21h33 de 30/12 em Brasília já é 31/12 em UTC.
    agora = datetime(2026, 12, 31, 0, 33, tzinfo=UTC)
    ingestao.ingerir_sgs(Lake(str(tmp_path)), ingestao.carregar_settings(), {}, agora)
    assert fins == {date(2026, 12, 30)}


def test_dag_ingere_todas_as_fontes():
    import ast
    from pathlib import Path

    arvore = ast.parse(Path("airflow/dags/pulso_semanal.py").read_text(encoding="utf-8"))
    fontes = next(
        ast.literal_eval(no.value)
        for no in arvore.body
        if isinstance(no, ast.Assign) and getattr(no.targets[0], "id", None) == "FONTES"
    )
    assert set(fontes) == FONTES_SUPORTADAS


def test_serie_com_ajuste_sazonal_reestimado_e_buscada_inteira(tmp_path, monkeypatch):
    inicios = {}

    def buscar(sessao, codigo, inicio, fim):
        inicios[codigo] = inicio
        return []

    monkeypatch.setattr(ingestao.bcb_sgs, "buscar", buscar)
    marcas = {"bcb_sgs:caged_estoque_dessaz": "2026-11-01", "bcb_sgs:caged_estoque": "2026-11-01"}
    marcas["bcb_sgs:pib_trimestral"] = "2026-07-01"
    agora = datetime(2026, 12, 30, 15, tzinfo=UTC)
    settings = ingestao.carregar_settings()
    ingestao.ingerir_sgs(Lake(str(tmp_path)), settings, marcas, agora)
    assert inicios["28784"] == settings.inicio_historico
    assert inicios["22109"] == settings.inicio_historico  # PIB com ajuste (o 22099 é sem)
    assert inicios["28763"] > date(2025, 1, 1)


def test_ipeadata_descarta_o_que_vem_antes_do_inicio_do_historico(tmp_path, monkeypatch):
    import pyarrow.parquet as pq

    pontos = [("1993-04-27", 24.5), ("2026-12-30", 168104.0)]
    registros = [{"VALDATA": f"{d}T00:00:00-03:00", "VALVALOR": v} for d, v in pontos]
    monkeypatch.setattr(ingestao.ipeadata, "buscar", lambda sessao, codigo: registros)
    monkeypatch.setattr(ingestao.caged, "ingerir", lambda *a: {})
    agora = datetime(2027, 1, 1, 15, tzinfo=UTC)
    ingestao.ingerir_ipeadata(Lake(str(tmp_path)), ingestao.carregar_settings(), {}, agora)
    arquivo = next((tmp_path / "landing" / "ipeadata").glob("ibovespa__*.parquet"))
    assert pq.read_table(arquivo).column("data_referencia").to_pylist() == [date(2026, 12, 30)]


def _ipeadata_falso(monkeypatch, buscar):
    monkeypatch.setattr(ingestao.ipeadata, "buscar", buscar)
    monkeypatch.setattr(ingestao.caged, "ingerir", lambda *a: {"caged_saldo": 3})


def test_ipeadata_so_grava_series_de_mercado_com_cotacao_nova(tmp_path, monkeypatch):
    dias = ["2026-10-01", "2026-12-29", "2026-12-30"]
    _ipeadata_falso(
        monkeypatch,
        lambda *a: [{"VALDATA": f"{d}T00:00:00-03:00", "VALVALOR": 1.0} for d in dias],
    )
    lake, settings, estado = Lake(str(tmp_path)), ingestao.carregar_settings(), {}
    agora = datetime(2027, 1, 1, 15, tzinfo=UTC)
    assert ingestao.ingerir_ipeadata(lake, settings, estado, agora)["ibovespa"] == 3
    # Sem cotação nova, a DAG caged_diario precisa ver zero para parar na comparação.
    assert ingestao.ingerir_ipeadata(lake, settings, estado, agora)["ibovespa"] == 0
    dias.append("2027-01-04")
    assert ingestao.ingerir_ipeadata(lake, settings, estado, agora)["ibovespa"] == 3  # janela
    assert estado["ipeadata:ibovespa"] == "2027-01-04"


def test_ipeadata_fora_do_ar_nao_perde_o_caged_do_mte(tmp_path, monkeypatch):
    def fora_do_ar(*a):
        raise requests.ConnectTimeout("fora do ar")

    _ipeadata_falso(monkeypatch, fora_do_ar)
    agora = datetime(2027, 1, 1, 15, tzinfo=UTC)
    resumo = ingestao.ingerir_ipeadata(Lake(str(tmp_path)), ingestao.carregar_settings(), {}, agora)
    assert resumo == {"caged_saldo": 3}
