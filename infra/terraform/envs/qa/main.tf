# Ambiente qa: roda com as credenciais da conta management (role github-terraform-qa)
# e entra na conta pulso-qa assumindo a OrganizationAccountAccessRole.
terraform {
  required_version = ">= 1.10"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
  backend "s3" {}
}

provider "aws" {
  region = var.regiao

  assume_role {
    role_arn     = "arn:aws:iam::${var.conta_id}:role/OrganizationAccountAccessRole"
    session_name = "terraform-qa"
  }

  default_tags {
    tags = {
      projeto        = "pulso-economico"
      ambiente       = "qa"
      gerenciado_por = "terraform"
    }
  }
}

module "baseline" {
  source = "../../modules/workload_baseline"

  ambiente             = "qa"
  github_repositorio   = var.github_repositorio
  email_alertas        = var.email_alertas
  orcamento_mensal_usd = 3
}
