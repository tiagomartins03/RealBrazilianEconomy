# Orçamentos consolidados (a conta management enxerga o gasto de toda a organização).
# include_credit = false: mostra o consumo real mesmo enquanto créditos pagam a fatura,
# para você saber quanto o projeto custaria sem eles.

resource "aws_budgets_budget" "gasto_zero" {
  name         = "pulso-gasto-zero"
  budget_type  = "COST"
  limit_amount = "1.0"
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  cost_types {
    include_credit = false
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 1 # 1% de US$ 1 = qualquer gasto acima de US$ 0,01
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.email_alertas]
  }
}

resource "aws_budgets_budget" "mensal" {
  name         = "pulso-mensal"
  budget_type  = "COST"
  limit_amount = tostring(var.orcamento_mensal_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  cost_types {
    include_credit = false
  }

  dynamic "notification" {
    for_each = [50, 80]
    content {
      comparison_operator        = "GREATER_THAN"
      threshold                  = notification.value
      threshold_type             = "PERCENTAGE"
      notification_type          = "ACTUAL"
      subscriber_email_addresses = [var.email_alertas]
    }
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "FORECASTED" # avisa antes de estourar
    subscriber_email_addresses = [var.email_alertas]
  }
}
