terraform {
  required_version = ">= 1.10"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }

  # Configuração parcial: os valores vêm de backend.hcl (veja backend.hcl.example).
  backend "s3" {}
}

provider "aws" {
  region = var.regiao
  default_tags {
    tags = {
      projeto        = "pulso-economico"
      gerenciado_por = "terraform"
      modulo         = "organization"
    }
  }
}
