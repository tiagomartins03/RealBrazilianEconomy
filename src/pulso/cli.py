"""Linha de comando: ``pulso atualizar``, ``ingerir``, ``transformar``, ``executar``, ``painel``."""

from __future__ import annotations

import argparse
import logging
import os
import sys

from pulso.catalogo import FONTES_SUPORTADAS


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pulso", description="Pipeline do Pulso Econômico")
    sub = parser.add_subparsers(dest="comando", required=True)

    def opcoes_ingestao(p: argparse.ArgumentParser) -> None:
        p.add_argument(
            "--fonte",
            action="append",
            choices=sorted(FONTES_SUPORTADAS),
            help="Fonte a ingerir (pode repetir). Padrão: todas.",
        )
        p.add_argument(
            "--inicio",
            help="Data mais antiga da primeira carga (AAAA-MM-DD). Padrão: 2000-01-01.",
        )

    def opcoes_painel(p: argparse.ArgumentParser) -> None:
        p.add_argument("--saida", help="Arquivo de saída. Padrão: dashboard/build/index.html")
        p.add_argument("--abrir", action="store_true", help="Abre o painel no navegador")

    atualizar = sub.add_parser(
        "atualizar", help="Tudo de uma vez: ingere, roda o dbt build e gera o painel"
    )
    opcoes_ingestao(atualizar)
    opcoes_painel(atualizar)

    opcoes_ingestao(sub.add_parser("ingerir", help="Busca os dados novos e grava na landing"))

    transformar = sub.add_parser("transformar", help="Roda dbt build (seeds, modelos e testes)")
    transformar.add_argument("--select", help="Seleção de modelos do dbt")
    transformar.add_argument(
        "--full-refresh",
        action="store_true",
        help="Recria as tabelas do zero (necessário depois de mudar as colunas de um seed)",
    )

    executar = sub.add_parser("executar", help="Ingere e depois transforma (sem o painel)")
    opcoes_ingestao(executar)

    opcoes_painel(sub.add_parser("painel", help="Gera o painel HTML a partir dos marts gold"))
    return parser


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = _parser().parse_args(argv)

    if getattr(args, "inicio", None):
        os.environ["PULSO_INICIO_HISTORICO"] = args.inicio

    if args.comando in ("atualizar", "ingerir", "executar"):
        from pulso.ingestao import executar as ingerir

        resumo = ingerir(args.fonte)
        total = sum(resumo.values())
        logging.info("Ingestão concluída: %d linhas em %d séries", total, len(resumo))

    if args.comando in ("atualizar", "transformar", "executar"):
        from pulso.transformacao import dbt

        comando = ["build"]
        if getattr(args, "select", None):
            comando += ["--select", args.select]
        if getattr(args, "full_refresh", False):
            comando.append("--full-refresh")
        if not dbt(*comando):
            logging.error("dbt build falhou: o painel não foi atualizado")
            return 1

    if args.comando in ("atualizar", "painel"):
        import webbrowser
        from pathlib import Path

        from pulso.painel import SAIDA_PADRAO, gerar

        saida = gerar(Path(args.saida) if args.saida else SAIDA_PADRAO)
        logging.info("Painel gerado em %s", saida)
        if args.abrir:
            webbrowser.open(saida.resolve().as_uri())
    return 0


if __name__ == "__main__":
    sys.exit(main())
