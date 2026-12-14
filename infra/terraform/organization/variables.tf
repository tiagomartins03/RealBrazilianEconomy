variable "regiao" {
  description = "Única região permitida nas contas de workload."
  type        = string
  default     = "us-east-1"
}

variable "emails_contas" {
  description = <<-EOT
    E-mail único de cada conta-membro. Com Gmail dá para usar o mesmo endereço com sufixo:
    seuemail+pulso-dev@gmail.com, seuemail+pulso-qa@gmail.com, seuemail+pulso-prod@gmail.com.
  EOT
  type        = map(string)

  validation {
    condition     = alltrue([for amb in ["dev", "qa", "prod"] : contains(keys(var.emails_contas), amb)])
    error_message = "Informe os e-mails de dev, qa e prod."
  }
}

variable "email_alertas" {
  description = "Para onde vão os alertas de orçamento."
  type        = string
}

variable "orcamento_mensal_usd" {
  description = "Orçamento mensal consolidado da organização, em dólares."
  type        = number
  default     = 10
}

variable "github_repositorio" {
  description = "Repositório no formato dono/nome, autorizado a assumir as roles via OIDC."
  type        = string
}

variable "tfstate_bucket" {
  description = "Bucket criado pelo bootstrap."
  type        = string
}
