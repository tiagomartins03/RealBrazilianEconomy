from datetime import UTC, date, datetime

import py7zr
import pyarrow.parquet as pq
import pytest

from pulso import caged
from pulso.catalogo import carregar_catalogo
from pulso.fontes import mte_caged
from pulso.lake import Lake

OUT, NOV, DEZ = date(2026, 10, 1), date(2026, 11, 1), date(2026, 12, 1)
AGORA = datetime(2026, 12, 30, 20, tzinfo=UTC)
# Valores reais de outubro no Ipeadata e dos microdados de novembro.
OUTUBRO = (2107702.0, 2104431.0)
AJUSTES_NOV = {NOV: (1909758, 1922509), OUT: (22149 - 900, 23809)}


def retrato(meses: dict[date, tuple[float, float]], fonte="ipeadata"):
    colunas = [(a, d, a - d) for a, d in meses.values()]
    return {
        "mes": max(meses).isoformat(),
        "fonte": fonte,
        "valores": {
            s: {m.isoformat(): float(c[i]) for m, c in zip(meses, colunas, strict=True)}
            for i, s in enumerate(caged.SERIES)
        },
    }


@pytest.fixture
def fontes(monkeypatch):
    """Ipeadata e MTE de mentira; devolve os dois para cada teste ajustar."""
    f = {"ipeadata": retrato({OUT: OUTUBRO}), "mte": {}, "ajustes": {}, "baixados": []}

    def ler(chave):
        if isinstance(f[chave], Exception):
            raise f[chave]
        return f[chave]

    def baixar(mes):
        f["baixados"].append(mes)
        if isinstance(f["ajustes"][mes], Exception):
            raise f["ajustes"][mes]
        return f["ajustes"][mes]

    monkeypatch.setattr(caged, "ler_ipeadata", lambda *a: ler("ipeadata"))
    monkeypatch.setattr(mte_caged, "meses_publicados", lambda hoje: ler("mte"))
    monkeypatch.setattr(mte_caged, "baixar_ajustes", baixar)
    return f


def rodar(lake, agora=AGORA):
    series = [s for s in carregar_catalogo() if s.serie_id in caged.SERIES]
    return caged.ingerir(lake, None, series, {}, agora)


def saldo(lake):
    return lake.ler_json(caged.ARQUIVO, None)["valores"]["caged_saldo"]


def com_novembro_no_mte(f):
    f["mte"] = {OUT: AGORA, NOV: AGORA}
    f["ajustes"] = {NOV: AJUSTES_NOV}


def test_mte_na_frente_entra_com_o_mes_novo_e_a_revisao(tmp_path, fontes):
    com_novembro_no_mte(fontes)
    lake = Lake(str(tmp_path))

    assert rodar(lake) == dict.fromkeys(caged.SERIES, 2)

    # Os números divulgados pelo MTE em 30/12/2026.
    assert saldo(lake) == {"2026-10-01": 711.0, "2026-11-01": -12751.0}
    arquivo = next((tmp_path / "landing" / "ipeadata").glob("caged_saldo__*.parquet"))
    assert pq.read_table(arquivo).column("valor").to_pylist() == [711.0, -12751.0]


def test_ipeadata_atrasado_nao_desfaz_o_mte_nem_baixa_de_novo(tmp_path, fontes):
    com_novembro_no_mte(fontes)
    lake = Lake(str(tmp_path))
    rodar(lake)

    assert sum(rodar(lake).values()) == 0
    assert fontes["baixados"] == [NOV]
    assert saldo(lake)["2026-10-01"] == 711.0
    assert len(list((tmp_path / "landing" / "ipeadata").iterdir())) == 3


def test_ipeadata_na_frente_dispensa_o_mte(tmp_path, fontes):
    com_novembro_no_mte(fontes)
    fontes["ipeadata"] = retrato({OUT: (10, 4), NOV: (5, 7)})
    lake = Lake(str(tmp_path))
    rodar(lake)

    assert fontes["baixados"] == []
    assert saldo(lake) == {"2026-10-01": 6.0, "2026-11-01": -2.0}


def test_uma_fonte_fora_do_ar_nao_impede_a_outra(tmp_path, fontes):
    lake = Lake(str(tmp_path))
    fontes["mte"] = OSError("ftp fora do ar")
    rodar(lake)
    assert max(saldo(lake)) == "2026-10-01"

    com_novembro_no_mte(fontes)
    fontes["ipeadata"] = OSError("api fora do ar")
    rodar(lake)
    assert max(saldo(lake)) == "2026-11-01"

    fontes["mte"] = OSError("ftp fora do ar")
    with pytest.raises(RuntimeError, match="indisponíveis"):
        rodar(lake)


def test_microdado_com_problema_mantem_o_que_ja_tinha(tmp_path, fontes):
    com_novembro_no_mte(fontes)
    fontes["ajustes"] = {NOV: ValueError("formato novo")}
    lake = Lake(str(tmp_path))
    rodar(lake)
    assert max(saldo(lake)) == "2026-10-01"


def test_dois_meses_atrasados_entram_em_ordem(tmp_path, fontes):
    fontes["mte"] = {OUT: AGORA, DEZ: AGORA, NOV: AGORA}
    fontes["ajustes"] = {NOV: AJUSTES_NOV, DEZ: {DEZ: (1, 3), NOV: (10, 0)}}
    lake = Lake(str(tmp_path))
    rodar(lake)
    assert fontes["baixados"] == [NOV, DEZ]
    assert saldo(lake) == {"2026-10-01": 711.0, "2026-11-01": -12741.0, "2026-12-01": -2.0}


def test_listagem_do_ftp():
    pastas = mte_caged.ler_listagem(
        ["12-30-26  10:42AM       <DIR>          202611", "12-30-26  10:42AM   60923 x.7z"]
    )
    assert list(pastas) == [NOV]
    assert pastas[NOV].isoformat() == "2026-12-30T10:42:00-03:00"


def test_baixar_ajustes_soma_mov_e_for_e_tira_exc(monkeypatch, tmp_path):
    linhas = {
        "MOV": ["202611;1", "202611;1", "202611;-1"],
        "FOR": ["202610;1", "202610;-1", "202609;1"],
        "EXC": ["202610;1"],
    }

    class FTPFalso:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def retrbinary(self, comando, gravar):
            nome = comando.rsplit("/", 1)[1].removesuffix(".7z")
            texto = "\n".join(["competênciamov;saldomovimentação", *linhas[nome[5:8]]])
            pacote = tmp_path / f"{nome}.7z"
            with py7zr.SevenZipFile(pacote, "w") as z:
                z.writestr(texto, f"{nome}.txt")
            gravar(pacote.read_bytes())

    monkeypatch.setattr(mte_caged, "_conectar", FTPFalso)
    assert mte_caged.baixar_ajustes(NOV) == {
        NOV: (2, 1),
        OUT: (0, 1),
        date(2026, 9, 1): (1, 0),
    }
