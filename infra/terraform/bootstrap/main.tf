# Bootstrap: cria o bucket que guarda o state de todos os outros módulos.
# Roda UMA vez, na conta management, com state local (o problema do ovo e da galinha).
terraform {
  required_version = ">= 1.10"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

provider "aws" {
  region = var.regiao
  default_tags {
    tags = {
      projeto        = "pulso-economico"
      gerenciado_por = "terraform"
      modulo         = "bootstrap"
    }
  }
}

data "aws_caller_identity" "atual" {}

resource "aws_s3_bucket" "tfstate" {
  bucket = "pulso-tfstate-${data.aws_caller_identity.atual.account_id}"

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_versioning" "tfstate" {
  bucket = aws_s3_bucket.tfstate.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "tfstate" {
  bucket = aws_s3_bucket.tfstate.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256" # sem chave KMS própria: evita US$ 1/mês por chave
    }
  }
}

resource "aws_s3_bucket_public_access_block" "tfstate" {
  bucket                  = aws_s3_bucket.tfstate.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_lifecycle_configuration" "tfstate" {
  bucket = aws_s3_bucket.tfstate.id
  rule {
    id     = "expirar-versoes-antigas"
    status = "Enabled"
    filter {}
    noncurrent_version_expiration {
      noncurrent_days = 90
    }
  }
}

variable "regiao" {
  type    = string
  default = "us-east-1"
}

output "tfstate_bucket" {
  description = "Use este nome no backend.hcl dos outros módulos."
  value       = aws_s3_bucket.tfstate.bucket
}
