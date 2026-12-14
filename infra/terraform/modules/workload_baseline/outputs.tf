output "lake_bucket" {
  value = aws_s3_bucket.lake.bucket
}

output "athena_workgroup" {
  value = aws_athena_workgroup.this.name
}

output "variaveis_pipeline" {
  description = "Variáveis de ambiente para rodar `pulso executar` contra este ambiente."
  value = {
    DBT_TARGET           = var.ambiente
    PULSO_ENV            = var.ambiente
    PULSO_LAKE_URI       = "s3://${aws_s3_bucket.lake.bucket}"
    PULSO_WAREHOUSE_URI  = "s3://${aws_s3_bucket.lake.bucket}/warehouse/"
    PULSO_ATHENA_RESULTS = "s3://${aws_s3_bucket.lake.bucket}/athena-results/"
  }
}

output "role_deploy_arn" {
  description = "Cadastre como AWS_DEPLOY_ROLE_ARN no GitHub Environment do ambiente."
  value       = aws_iam_role.deploy.arn
}
