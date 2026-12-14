# Role de deploy usada pelo pipeline de dados (ingestão + dbt) no GitHub Actions.
# Diferente da role de Terraform: esta não cria infraestrutura, só lê e grava dados.

resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

data "aws_iam_policy_document" "confianca_deploy" {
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
      values   = ["repo:${var.github_repositorio}:environment:${var.ambiente}"]
    }
  }
}

data "aws_iam_policy_document" "deploy" {
  statement {
    sid = "Athena"
    actions = [
      "athena:StartQueryExecution",
      "athena:StopQueryExecution",
      "athena:GetQueryExecution",
      "athena:GetQueryResults",
      "athena:GetWorkGroup",
      "athena:ListQueryExecutions",
    ]
    resources = [aws_athena_workgroup.this.arn]
  }

  statement {
    sid = "CatalogoGlue"
    actions = [
      "glue:GetDatabase",
      "glue:GetDatabases",
      "glue:GetTable",
      "glue:GetTables",
      "glue:GetPartition",
      "glue:GetPartitions",
      "glue:BatchGetPartition",
      "glue:CreateTable",
      "glue:UpdateTable",
      "glue:DeleteTable",
      "glue:BatchCreatePartition",
      "glue:BatchDeletePartition",
    ]
    resources = concat(
      ["arn:aws:glue:${local.regiao}:${local.conta_id}:catalog"],
      [for db in aws_glue_catalog_database.camada : db.arn],
      [for db in aws_glue_catalog_database.camada :
      "arn:aws:glue:${local.regiao}:${local.conta_id}:table/${db.name}/*"],
    )
  }

  statement {
    sid       = "ListarLake"
    actions   = ["s3:ListBucket", "s3:GetBucketLocation"]
    resources = [aws_s3_bucket.lake.arn]
  }

  statement {
    sid       = "LerEscreverLake"
    actions   = ["s3:GetObject", "s3:PutObject", "s3:AbortMultipartUpload"]
    resources = ["${aws_s3_bucket.lake.arn}/*"]
  }

  statement {
    # Apagar só onde faz sentido: tabelas Iceberg (VACUUM) e temporários.
    # O landing é append-only: nem o pipeline consegue apagar o histórico.
    sid     = "ApagarForaDoLanding"
    actions = ["s3:DeleteObject"]
    resources = [
      "${aws_s3_bucket.lake.arn}/warehouse/*",
      "${aws_s3_bucket.lake.arn}/athena-results/*",
      "${aws_s3_bucket.lake.arn}/tmp/*",
    ]
  }
}

resource "aws_iam_role" "deploy" {
  name                 = "github-deploy-${var.ambiente}"
  assume_role_policy   = data.aws_iam_policy_document.confianca_deploy.json
  max_session_duration = 3600
}

resource "aws_iam_role_policy" "deploy" {
  name   = "pipeline-dados"
  role   = aws_iam_role.deploy.id
  policy = data.aws_iam_policy_document.deploy.json
}

resource "aws_budgets_budget" "conta" {
  name         = "${local.prefixo}-mensal"
  budget_type  = "COST"
  limit_amount = tostring(var.orcamento_mensal_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  cost_types {
    include_credit = false
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 80
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.email_alertas]
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "FORECASTED"
    subscriber_email_addresses = [var.email_alertas]
  }
}
