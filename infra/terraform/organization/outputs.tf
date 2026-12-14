output "organizacao_id" {
  value = aws_organizations_organization.this.id
}

output "contas" {
  description = "ID de cada conta-membro. Use em envs/<ambiente>/terraform.tfvars."
  value       = { for amb, conta in aws_organizations_account.ambiente : amb => conta.id }
}

output "roles_terraform_github" {
  description = "Cadastre cada ARN como variável AWS_TF_ROLE_ARN no GitHub Environment correspondente."
  value       = { for amb, role in aws_iam_role.terraform_ambiente : amb => role.arn }
}
