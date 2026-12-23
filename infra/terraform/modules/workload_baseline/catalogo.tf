# Catálogo Glue: um database por camada. O Terraform cria só o que é "infraestrutura"
# (databases e as tabelas do landing, cujo schema é definido pelo código Python).
# As tabelas bronze/silver/gold são do dbt: o Terraform não toca nelas.

locals {
  camadas = ["landing", "bronze", "silver", "gold"]

  # Mesmo schema de src/pulso/fontes/*.py. Se mudar lá, mude aqui.
  tabelas_landing = {
    bcb_sgs = [
      { nome = "serie_id", tipo = "string" },
      { nome = "codigo_origem", tipo = "string" },
      { nome = "data_referencia", tipo = "date" },
      { nome = "valor", tipo = "double" },
      { nome = "ingerido_em", tipo = "timestamp" },
    ]
    bcb_focus = [
      { nome = "indicador", tipo = "string" },
      { nome = "data_coleta", tipo = "date" },
      { nome = "ano_referencia", tipo = "int" },
      { nome = "media", tipo = "double" },
      { nome = "mediana", tipo = "double" },
      { nome = "desvio_padrao", tipo = "double" },
      { nome = "minimo", tipo = "double" },
      { nome = "maximo", tipo = "double" },
      { nome = "respondentes", tipo = "int" },
      { nome = "ingerido_em", tipo = "timestamp" },
    ]
    ibge_ipca = [
      { nome = "indice", tipo = "string" },
      { nome = "categoria", tipo = "string" },
      { nome = "codigo", tipo = "string" },
      { nome = "nome", tipo = "string" },
      { nome = "nivel", tipo = "int" },
      { nome = "periodo", tipo = "date" },
      { nome = "variavel", tipo = "string" },
      { nome = "valor", tipo = "double" },
      { nome = "ingerido_em", tipo = "timestamp" },
    ]
    ipeadata = [
      { nome = "serie_id", tipo = "string" },
      { nome = "codigo_origem", tipo = "string" },
      { nome = "data_referencia", tipo = "date" },
      { nome = "valor", tipo = "double" },
      { nome = "ingerido_em", tipo = "timestamp" },
    ]
    ibge_sidra = [
      { nome = "tabela", tipo = "string" },
      { nome = "variavel", tipo = "string" },
      { nome = "categoria", tipo = "string" },
      { nome = "periodo", tipo = "date" },
      { nome = "valor", tipo = "double" },
      { nome = "ingerido_em", tipo = "timestamp" },
    ]
  }
}

resource "aws_glue_catalog_database" "camada" {
  for_each = toset(local.camadas)

  name        = "pulso_${var.ambiente}_${each.key}"
  description = "Camada ${each.key} do Pulso Econômico (${var.ambiente})"
}

resource "aws_glue_catalog_table" "landing" {
  for_each = local.tabelas_landing

  name          = each.key
  database_name = aws_glue_catalog_database.camada["landing"].name
  table_type    = "EXTERNAL_TABLE"

  parameters = {
    classification = "parquet"
    EXTERNAL       = "TRUE"
  }

  storage_descriptor {
    location      = "s3://${aws_s3_bucket.lake.bucket}/landing/${each.key}/"
    input_format  = "org.apache.hadoop.hive.ql.io.parquet.MapredParquetInputFormat"
    output_format = "org.apache.hadoop.hive.ql.io.parquet.MapredParquetOutputFormat"

    ser_de_info {
      serialization_library = "org.apache.hadoop.hive.ql.io.parquet.serde.ParquetHiveSerDe"
    }

    dynamic "columns" {
      for_each = each.value
      content {
        name = columns.value.nome
        type = columns.value.tipo
      }
    }
  }
}

resource "aws_athena_workgroup" "this" {
  name          = local.prefixo
  force_destroy = var.ambiente != "prod"

  configuration {
    enforce_workgroup_configuration    = true
    publish_cloudwatch_metrics_enabled = false
    bytes_scanned_cutoff_per_query     = var.limite_bytes_por_consulta

    engine_version {
      selected_engine_version = "Athena engine version 3"
    }

    result_configuration {
      output_location = "s3://${aws_s3_bucket.lake.bucket}/athena-results/"
      encryption_configuration {
        encryption_option = "SSE_S3"
      }
    }
  }
}
