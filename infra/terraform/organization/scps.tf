# Service Control Policies: guardrails que nem um administrador da conta-membro consegue
# burlar. Não se aplicam à conta management.

# 1. Só uma região (os serviços globais ficam de fora da regra).
data "aws_iam_policy_document" "regiao_unica" {
  statement {
    sid    = "NegarForaDaRegiaoPermitida"
    effect = "Deny"
    not_actions = [
      "account:*",
      "acm:*",
      "budgets:*",
      "ce:*",
      "cloudfront:*",
      "cur:*",
      "health:*",
      "iam:*",
      "kms:*",
      "organizations:*",
      "pricing:*",
      "route53:*",
      "route53domains:*",
      "s3:GetAccountPublic*",
      "s3:ListAllMyBuckets",
      "s3:PutAccountPublic*",
      "sso:*",
      "sts:*",
      "support:*",
      "trustedadvisor:*",
      "waf:*",
      "wafv2:*",
    ]
    resources = ["*"]
    condition {
      test     = "StringNotEquals"
      variable = "aws:RequestedRegion"
      values   = [var.regiao]
    }
  }
}

# 2. Proteções básicas de qualquer conta de workload.
data "aws_iam_policy_document" "guardrails_base" {
  statement {
    sid       = "NegarSairDaOrganizacao"
    effect    = "Deny"
    actions   = ["organizations:LeaveOrganization"]
    resources = ["*"]
  }

  statement {
    sid       = "NegarUsuarioRoot"
    effect    = "Deny"
    actions   = ["*"]
    resources = ["*"]
    condition {
      test     = "StringLike"
      variable = "aws:PrincipalArn"
      values   = ["arn:aws:iam::*:root"]
    }
  }

  statement {
    sid       = "NegarDesligarCloudTrail"
    effect    = "Deny"
    actions   = ["cloudtrail:StopLogging", "cloudtrail:DeleteTrail"]
    resources = ["*"]
  }
}

# 3. Proteção de custo nas contas NonProd: nada de NAT Gateway (~US$ 32/mês) nem Elastic IP.
data "aws_iam_policy_document" "custo_nonprod" {
  statement {
    sid       = "NegarRecursosCarosOuEsquecidos"
    effect    = "Deny"
    actions   = ["ec2:CreateNatGateway", "ec2:AllocateAddress"]
    resources = ["*"]
  }
}

locals {
  scps = {
    regiao_unica = {
      descricao = "Bloqueia qualquer região além de ${var.regiao}"
      documento = data.aws_iam_policy_document.regiao_unica.json
      alvo      = aws_organizations_organizational_unit.workloads.id
    }
    guardrails_base = {
      descricao = "Impede sair da organização, usar o root e desligar o CloudTrail"
      documento = data.aws_iam_policy_document.guardrails_base.json
      alvo      = aws_organizations_organizational_unit.workloads.id
    }
    custo_nonprod = {
      descricao = "Bloqueia NAT Gateway e Elastic IP em dev e qa"
      documento = data.aws_iam_policy_document.custo_nonprod.json
      alvo      = aws_organizations_organizational_unit.nonprod.id
    }
  }
}

resource "aws_organizations_policy" "scp" {
  for_each = local.scps

  name        = "pulso-${replace(each.key, "_", "-")}"
  description = each.value.descricao
  type        = "SERVICE_CONTROL_POLICY"
  content     = each.value.documento

  depends_on = [aws_organizations_organization.this]
}

resource "aws_organizations_policy_attachment" "scp" {
  for_each = local.scps

  policy_id = aws_organizations_policy.scp[each.key].id
  target_id = each.value.alvo
}
