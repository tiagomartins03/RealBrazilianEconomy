output "lake_bucket" {
  value = module.baseline.lake_bucket
}

output "athena_workgroup" {
  value = module.baseline.athena_workgroup
}

output "variaveis_pipeline" {
  value = module.baseline.variaveis_pipeline
}

output "role_deploy_arn" {
  value = module.baseline.role_deploy_arn
}
