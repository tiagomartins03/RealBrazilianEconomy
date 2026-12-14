# Um bucket por ambiente (cada ambiente já está numa conta separada).
#
#   s3://pulso-<amb>-lake-<conta>/
#   ├── landing/        Parquet append-only escrito pela ingestão. É o histórico
#   │                   bitemporal do projeto: NUNCA expira.
#   ├── warehouse/      Tabelas Iceberg criadas pelo dbt-athena (silver/gold).
#   ├── athena-results/ Resultado das consultas: expira em 7 dias.
#   └── tmp/            Arquivos temporários do dbt: expira em 7 dias.

resource "aws_s3_bucket" "lake" {
  bucket = "${local.prefixo}-lake-${local.conta_id}"
}

resource "aws_s3_bucket_versioning" "lake" {
  bucket = aws_s3_bucket.lake.id
  versioning_configuration {
    # O landing já é imutável e o Iceberg tem snapshots próprios; versionar o bucket
    # só duplicaria arquivos. Em prod vale a proteção extra contra exclusão acidental.
    status = var.ambiente == "prod" ? "Enabled" : "Suspended"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "lake" {
  bucket = aws_s3_bucket.lake.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "lake" {
  bucket                  = aws_s3_bucket.lake.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "lake" {
  bucket = aws_s3_bucket.lake.id
  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "lake" {
  bucket = aws_s3_bucket.lake.id

  dynamic "rule" {
    for_each = ["athena-results/", "tmp/"]
    content {
      id     = "expirar-${trimsuffix(rule.value, "/")}"
      status = "Enabled"
      filter {
        prefix = rule.value
      }
      expiration {
        days = 7
      }
    }
  }

  rule {
    id     = "limpar-versoes-antigas"
    status = "Enabled"
    filter {}
    noncurrent_version_expiration {
      noncurrent_days = 30
    }
    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}
