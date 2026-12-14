# Roles que o GitHub Actions assume (via OIDC, sem chaves de acesso) para rodar o
# Terraform de cada ambiente. Cada role:
#   - só pode ser assumida pelo GitHub Environment de mesmo nome (dev, qa, prod);
#   - só lê/grava o state do próprio ambiente;
#   - só consegue entrar na conta do próprio ambiente.
# Assim, um job de dev não tem como alterar prod, mesmo com um bug no workflow.

resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

data "aws_iam_policy_document" "confianca_terraform" {
  for_each = local.contas

  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["repo:${var.github_repositorio}:environment:${each.key}"]
    }
  }
}

data "aws_iam_policy_document" "terraform_ambiente" {
  for_each = local.contas

  statement {
    sid       = "StateDoProprioAmbiente"
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = ["arn:aws:s3:::${var.tfstate_bucket}/envs/${each.key}/*"]
  }

  statement {
    sid       = "ListarStateDoProprioAmbiente"
    actions   = ["s3:ListBucket"]
    resources = ["arn:aws:s3:::${var.tfstate_bucket}"]
    condition {
      test     = "StringLike"
      variable = "s3:prefix"
      values   = ["envs/${each.key}/*"]
    }
  }

  statement {
    sid       = "EntrarSoNaContaDoAmbiente"
    actions   = ["sts:AssumeRole"]
    resources = ["arn:aws:iam::${aws_organizations_account.ambiente[each.key].id}:role/OrganizationAccountAccessRole"]
  }
}

resource "aws_iam_role" "terraform_ambiente" {
  for_each = local.contas

  name                 = "github-terraform-${each.key}"
  assume_role_policy   = data.aws_iam_policy_document.confianca_terraform[each.key].json
  max_session_duration = 3600
}

resource "aws_iam_role_policy" "terraform_ambiente" {
  for_each = local.contas

  name   = "terraform-${each.key}"
  role   = aws_iam_role.terraform_ambiente[each.key].id
  policy = data.aws_iam_policy_document.terraform_ambiente[each.key].json
}
