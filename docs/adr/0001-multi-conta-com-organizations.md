# ADR 0001 — Um ambiente por conta AWS, com AWS Organizations

**Status:** aceito · **Data:** 2026-12

## Contexto

O projeto tem três ambientes (dev, qa, prod). Há duas formas comuns de separá-los na AWS:

1. **Uma conta só**, separando por prefixo de nome, tags e políticas IAM.
2. **Uma conta por ambiente**, agrupadas numa AWS Organization.

## Decisão

Uma conta por ambiente, sob uma Organization com esta estrutura:

```
Root
├── management   billing, Organizations, Identity Center, state do Terraform. Sem workload.
└── OU Workloads              SCP: região única, sem root, sem sair da org, sem desligar CloudTrail
    ├── OU NonProd            SCP: sem NAT Gateway e sem Elastic IP
    │   ├── pulso-dev
    │   └── pulso-qa
    └── OU Prod
        └── pulso-prod
```

## Por quê

- **Raio de impacto.** A conta é a única fronteira de isolamento que a AWS garante por padrão.
  Um erro de IAM em dev não alcança prod, porque são contas diferentes.
- **Guardrails que ninguém burla.** As SCPs valem até para o administrador da conta-membro.
  "Não criar NAT Gateway em dev" passa a ser uma regra da plataforma, e não depende de alguém lembrar dela.
- **Custo por ambiente sem esforço.** A fatura consolidada já separa por conta, então não é preciso
  manter uma estratégia de tags para isso.
- **É como empresas fazem.** É o padrão do AWS Well-Architected e da AWS Security Reference
  Architecture, o que torna o projeto relevante como portfólio.

## Custos e riscos aceitos

- **Créditos do Free Tier.** Criar uma Organization a partir de uma conta no plano gratuito converte
  a conta para o plano pago. Pela documentação da AWS, os créditos promocionais do plano gratuito
  podem deixar de valer. **Confira em Billing → Credits antes do primeiro `apply` no módulo
  `organization`.** A alternativa segura é rodar tudo numa conta só até os créditos expirarem e
  migrar depois. O módulo `workload_baseline` funciona igual nos dois cenários.
- **Contas fechadas não somem na hora.** Uma conta-membro fechada fica 90 dias em suspensão.
  Por isso as contas têm `prevent_destroy` e `close_on_deletion = false`.
- **Um e-mail por conta.** Com Gmail, o sufixo resolve: `seuemail+pulso-dev@gmail.com`.
- **Sem Control Tower.** Ele liga o AWS Config e outros serviços pagos em todas as contas, o que
  custaria mais do que o próprio projeto. As SCPs e os orçamentos são escritos à mão no Terraform.

## Acesso

- **Pessoas** entram pelo IAM Identity Center, ativado manualmente no console: o Terraform
  não consegue criar a instância. Não existem usuários IAM.
- **Pipelines** usam OIDC do GitHub. Cada GitHub Environment (`dev`, `qa`, `prod`) só consegue
  assumir a role do próprio ambiente, e nenhuma chave de acesso fica guardada no GitHub.
