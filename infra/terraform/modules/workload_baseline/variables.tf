variable "ambiente" {
  description = "dev, qa ou prod."
  type        = string
  validation {
    condition     = contains(["dev", "qa", "prod"], var.ambiente)
    error_message = "Ambiente deve ser dev, qa ou prod."
  }
}

variable "github_repositorio" {
  description = "Repositório no formato dono/nome."
  type        = string
}

variable "email_alertas" {
  type = string
}

variable "orcamento_mensal_usd" {
  type    = number
  default = 3
}

variable "limite_bytes_por_consulta" {
  description = "O Athena cancela consultas que passem disso (cobra US$ 5 por TB lido)."
  type        = number
  default     = 1073741824 # 1 GB
}
