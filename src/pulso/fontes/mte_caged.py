"""Microdados do Novo CAGED no FTP do Ministério do Trabalho (MTE).

O MTE publica cada mês numa pasta, no dia da divulgação, dias antes de o Ipeadata atualizar as
séries. Cada pasta traz três arquivos com uma linha por movimentação:

- ``CAGEDMOV``: movimentações do mês, declaradas no prazo;
- ``CAGEDFOR``: movimentações de meses anteriores, declaradas fora do prazo;
- ``CAGEDEXC``: movimentações de meses anteriores que foram excluídas.

A série "com ajuste" do Ipeadata é a soma disso: MOV + FOR − EXC, pelo mês da movimentação. Por
isso cada pasta vira um conjunto de *ajustes* a somar à série que já se tem até o mês anterior.
"""

from __future__ import annotations

import re
import tempfile
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from ftplib import FTP, error_perm
from pathlib import Path

import duckdb
import py7zr

SERVIDOR = "ftp.mtps.gov.br"
RAIZ = "/pdet/microdados/NOVO CAGED"
TIMEOUT_SEGUNDOS = 60
BRASILIA = timezone(timedelta(hours=-3))

# Sinal com que cada arquivo entra na conta.
ARQUIVOS = {"MOV": 1, "FOR": 1, "EXC": -1}

# {mês: (admissões, desligamentos)}
Ajustes = dict[date, tuple[int, int]]


def _conectar() -> FTP:
    ftp = FTP(SERVIDOR, timeout=TIMEOUT_SEGUNDOS, encoding="latin-1")
    ftp.login()
    return ftp


def ler_listagem(linhas: list[str]) -> dict[date, datetime]:
    """Pastas de mês e quando foram publicadas: ``12-30-26  10:42AM  <DIR>  202611``."""
    pastas = {}
    for linha in linhas:
        m = re.match(r"(\d\d-\d\d-\d\d\s+\d\d:\d\d[AP]M)\s+<DIR>\s+(\d{4})(\d\d)\s*$", linha)
        if m:
            quando = datetime.strptime(" ".join(m[1].split()), "%m-%d-%y %I:%M%p")
            pastas[date(int(m[2]), int(m[3]), 1)] = quando.replace(tzinfo=BRASILIA)
    return pastas


def meses_publicados(hoje: date) -> dict[date, datetime]:
    pastas: dict[date, datetime] = {}
    with _conectar() as ftp:
        for ano in (hoje.year - 1, hoje.year):
            linhas: list[str] = []
            try:
                ftp.dir(f"{RAIZ}/{ano}", linhas.append)
            except error_perm:  # a pasta do ano só nasce com a divulgação de janeiro
                continue
            pastas.update(ler_listagem(linhas))
    return pastas


def contar(txt: Path, sinal: int) -> Counter:
    """Soma as movimentações de um arquivo por (mês, admissão ou desligamento)."""
    with duckdb.connect() as con:
        linhas = con.execute(
            """
            select "competênciamov", cast("saldomovimentação" as integer), count(*)
            from read_csv(?, delim = ';', header = true, all_varchar = true)
            group by all
            """,
            [str(txt)],
        ).fetchall()
    total: Counter = Counter()
    for competencia, saldo, n in linhas:
        if saldo not in (1, -1):
            raise ValueError(f"{txt.name}: saldo de movimentação inesperado ({saldo})")
        total[date(int(competencia[:4]), int(competencia[4:]), 1), saldo] += sinal * n
    return total


def baixar_ajustes(mes: date) -> Ajustes:
    """Baixa os três arquivos do mês (~45 MB; ~400 MB abertos) e devolve só os totais."""
    total: Counter = Counter()
    aaaamm = f"{mes:%Y%m}"
    with tempfile.TemporaryDirectory(prefix="caged_") as pasta, _conectar() as ftp:
        locais = {}
        for tipo in ARQUIVOS:
            nome = f"CAGED{tipo}{aaaamm}"
            locais[tipo] = Path(pasta) / f"{nome}.7z"
            with locais[tipo].open("wb") as destino:
                ftp.retrbinary(f"RETR {RAIZ}/{mes.year}/{aaaamm}/{nome}.7z", destino.write)
        for tipo, sinal in ARQUIVOS.items():
            with py7zr.SevenZipFile(locais[tipo]) as compactado:
                compactado.extractall(pasta)
            txt = locais[tipo].with_suffix(".txt")
            for chave, n in contar(txt, sinal).items():
                total[chave] += n
            txt.unlink()  # libera o disco antes do próximo
    if not total[mes, 1] or not total[mes, -1]:
        raise ValueError(f"Microdados de {aaaamm} sem movimentações do próprio mês")
    return {m: (total[m, 1], total[m, -1]) for m in {m for m, _ in total}}
