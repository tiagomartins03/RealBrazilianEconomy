variable "regiao" {
  type    = string
  default = "us-east-1"
}

variable "conta_id" {
  description = "ID da conta deste ambiente (output `contas` do módulo organization)."
  type        = string
}

variable "github_repositorio" {
  type = string
}

variable "email_alertas" {
  type = string
}
