from datetime import date, datetime, timedelta

from pulso.fontes import bcb_sgs


def test_janelas_respeitam_limite_de_10_anos_e_sao_contiguas():
    janelas = list(bcb_sgs.janelas(date(2000, 1, 1), date(2026, 12, 11)))

    assert janelas[0][0] == date(2000, 1, 1)
    assert janelas[-1][1] == date(2026, 12, 11)
    for inicio, fim in janelas:
        assert fim < date(inicio.year + 10, inicio.month, inicio.day)
    for (_, fim_anterior), (inicio_seguinte, _) in zip(janelas, janelas[1:], strict=False):
        assert inicio_seguinte == fim_anterior + timedelta(days=1)


def test_janela_unica_quando_periodo_curto():
    assert list(bcb_sgs.janelas(date(2026, 1, 1), date(2026, 3, 1))) == [
        (date(2026, 1, 1), date(2026, 3, 1))
    ]


def test_janela_comecando_em_29_de_fevereiro():
    janelas = list(bcb_sgs.janelas(date(2016, 2, 29), date(2030, 1, 1)))
    assert janelas[0] == (date(2016, 2, 29), date(2026, 2, 27))


def test_para_tabela_converte_tipos_ignora_vazios_e_ordena():
    registros = [
        {"data": "01/11/2026", "valor": "0.36"},
        {"data": "01/09/2026", "valor": "0.82"},
        {"data": "01/10/2026", "valor": ""},
    ]
    agora = datetime(2026, 12, 11, 12, 0)

    tabela = bcb_sgs.para_tabela(registros, "ipca_mensal", "433", agora)

    assert tabela.schema == bcb_sgs.SCHEMA
    assert tabela.column("data_referencia").to_pylist() == [date(2026, 9, 1), date(2026, 11, 1)]
    assert tabela.column("valor").to_pylist() == [0.82, 0.36]
    assert set(tabela.column("serie_id").to_pylist()) == {"ipca_mensal"}


def test_para_tabela_vazia():
    tabela = bcb_sgs.para_tabela([], "x", "1", datetime(2026, 1, 1))
    assert tabela.num_rows == 0
    assert tabela.schema == bcb_sgs.SCHEMA


class _Resposta:
    def __init__(self, status: int, corpo: list | None = None):
        self.status_code = status
        self._corpo = corpo or []

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)

    def json(self) -> list:
        return self._corpo


class _Sessao:
    """Responde em sequência e guarda a dataInicial de cada consulta."""

    def __init__(self, *respostas: _Resposta):
        self.respostas = list(respostas)
        self.inicios: list[str] = []

    def get(self, url, params, timeout):
        self.inicios.append(params["dataInicial"])
        return self.respostas.pop(0)


def test_buscar_contorna_304_recuando_o_inicio():
    dados = [{"data": "13/12/2026", "valor": "13.75"}, {"data": "14/12/2026", "valor": "13.75"}]
    sessao = _Sessao(_Resposta(304), _Resposta(200, dados))
    registros = bcb_sgs.buscar(sessao, "432", date(2026, 12, 14), date(2026, 12, 14))
    assert registros == dados
    assert sessao.inicios == ["14/12/2026", "13/12/2026"]


def test_buscar_pula_a_janela_se_o_304_persistir():
    sessao = _Sessao(*[_Resposta(304)] * (bcb_sgs.TENTATIVAS_304 + 1))
    assert bcb_sgs.buscar(sessao, "432", date(2026, 12, 14), date(2026, 12, 14)) == []
    assert len(sessao.inicios) == bcb_sgs.TENTATIVAS_304 + 1


def test_buscar_nao_recua_alem_do_limite_de_10_anos():
    inicio = date(2010, 1, 1)
    fim = date(2019, 12, 31)  # janela cheia: recuar um dia passaria de 10 anos
    sessao = _Sessao(_Resposta(304))
    assert bcb_sgs.buscar(sessao, "432", inicio, fim) == []
    assert sessao.inicios == ["01/01/2010"]
