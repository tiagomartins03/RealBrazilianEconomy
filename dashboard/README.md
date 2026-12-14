# Painel

O painel é gerado por `uv run pulso painel` em `dashboard/build/index.html`, que é ignorado pelo git.

- Template: [`src/pulso/painel.html`](../src/pulso/painel.html), com HTML, CSS e ECharts.
- Dados: consultas aos marts gold em [`src/pulso/painel.py`](../src/pulso/painel.py), embutidas
  no HTML como JSON.

Por que não Evidence ou Streamlit: o HTML estático não tem servidor nem custo fixo e não depende
de conta em serviço de terceiros. Ele vai para um bucket S3 atrás do CloudFront do jeito que é gerado.
