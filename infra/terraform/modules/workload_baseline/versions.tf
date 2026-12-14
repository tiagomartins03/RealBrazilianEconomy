terraform {
  required_version = ">= 1.10"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

data "aws_caller_identity" "atual" {}
data "aws_region" "atual" {}

locals {
  prefixo  = "pulso-${var.ambiente}"
  conta_id = data.aws_caller_identity.atual.account_id
  regiao   = data.aws_region.atual.region
}
