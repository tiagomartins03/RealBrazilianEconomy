"""Acesso ao data lake, igual para disco local e S3 (via pyarrow.fs)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
from pyarrow import fs


class Lake:
    """Grava e lê arquivos relativos à raiz do lake.

    Aceita um caminho local (``C:/.../data/lake``) ou uma URI (``s3://bucket/prefixo``).
    """

    def __init__(self, uri: str) -> None:
        if "://" in uri:
            self.fs, base = fs.FileSystem.from_uri(uri)
        else:
            self.fs = fs.LocalFileSystem()
            base = Path(uri).resolve().as_posix()
        self.base = base.rstrip("/")
        self.uri = uri

    def caminho(self, relativo: str) -> str:
        return f"{self.base}/{relativo.lstrip('/')}"

    def _garantir_pasta(self, caminho: str) -> None:
        pasta = caminho.rsplit("/", 1)[0]
        self.fs.create_dir(pasta, recursive=True)

    def gravar_parquet(self, tabela: pa.Table, relativo: str) -> str:
        caminho = self.caminho(relativo)
        self._garantir_pasta(caminho)
        pq.write_table(tabela, caminho, filesystem=self.fs, compression="zstd")
        return caminho

    def ler_json(self, relativo: str, padrao: Any) -> Any:
        caminho = self.caminho(relativo)
        info = self.fs.get_file_info(caminho)
        if info.type == fs.FileType.NotFound:
            return padrao
        with self.fs.open_input_stream(caminho) as arquivo:
            return json.loads(arquivo.read().decode("utf-8"))

    def gravar_json(self, relativo: str, conteudo: Any) -> None:
        caminho = self.caminho(relativo)
        self._garantir_pasta(caminho)
        dados = json.dumps(conteudo, ensure_ascii=False, indent=2, sort_keys=True)
        with self.fs.open_output_stream(caminho) as arquivo:
            arquivo.write(dados.encode("utf-8"))
