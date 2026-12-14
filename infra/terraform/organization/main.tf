# Estrutura da organização:
#
#   Root
#   ├── conta management (esta conta: só billing, Organizations, Identity Center, state)
#   └── OU Workloads
#       ├── OU NonProd → pulso-dev, pulso-qa
#       └── OU Prod    → pulso-prod
#
# ATENÇÃO: criar a organização numa conta do plano gratuito converte a conta para o
# plano pago de forma irreversível, e os créditos do Free Tier podem deixar de valer.
# Leia docs/adr/0001-multi-conta-com-organizations.md antes do primeiro apply.

resource "aws_organizations_organization" "this" {
  feature_set = "ALL"
  aws_service_access_principals = [
    "account.amazonaws.com",
    "sso.amazonaws.com",
  ]
  enabled_policy_types = ["SERVICE_CONTROL_POLICY"]
}

locals {
  raiz_id = aws_organizations_organization.this.roots[0].id

  contas = {
    dev  = { ou = aws_organizations_organizational_unit.nonprod.id }
    qa   = { ou = aws_organizations_organizational_unit.nonprod.id }
    prod = { ou = aws_organizations_organizational_unit.prod.id }
  }
}

resource "aws_organizations_organizational_unit" "workloads" {
  name      = "Workloads"
  parent_id = local.raiz_id
}

resource "aws_organizations_organizational_unit" "nonprod" {
  name      = "NonProd"
  parent_id = aws_organizations_organizational_unit.workloads.id
}

resource "aws_organizations_organizational_unit" "prod" {
  name      = "Prod"
  parent_id = aws_organizations_organizational_unit.workloads.id
}

resource "aws_organizations_account" "ambiente" {
  for_each = local.contas

  name                       = "pulso-${each.key}"
  email                      = var.emails_contas[each.key]
  parent_id                  = each.value.ou
  role_name                  = "OrganizationAccountAccessRole"
  iam_user_access_to_billing = "DENY"
  close_on_deletion          = false

  lifecycle {
    prevent_destroy = true
    ignore_changes  = [role_name, iam_user_access_to_billing]
  }
}
