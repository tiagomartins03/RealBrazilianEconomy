"""O comando ``atualizar`` encadeia ingestão, dbt e painel, e para se o dbt falhar."""

from __future__ import annotations

from pathlib import Path

import pytest

from pulso import cli


@pytest.fixture
def passos(monkeypatch, tmp_path):
    chamados: list[str] = []
    resultado_dbt = {"ok": True}

    def ingerir(fontes):
        chamados.append("ingerir")
        return {"serie": 1}

    def dbt(*args):
        chamados.append("dbt")
        return resultado_dbt["ok"]

    def gerar(saida: Path) -> Path:
        chamados.append("painel")
        return saida

    monkeypatch.setattr("pulso.ingestao.executar", ingerir)
    monkeypatch.setattr("pulso.transformacao.dbt", dbt)
    monkeypatch.setattr("pulso.painel.gerar", gerar)
    return chamados, resultado_dbt, tmp_path / "index.html"


def test_atualizar_roda_as_tres_etapas_em_ordem(passos):
    chamados, _, saida = passos
    assert cli.main(["atualizar", "--saida", str(saida)]) == 0
    assert chamados == ["ingerir", "dbt", "painel"]


def test_atualizar_nao_gera_painel_se_o_dbt_falhar(passos):
    chamados, resultado_dbt, saida = passos
    resultado_dbt["ok"] = False
    assert cli.main(["atualizar", "--saida", str(saida)]) == 1
    assert chamados == ["ingerir", "dbt"]
