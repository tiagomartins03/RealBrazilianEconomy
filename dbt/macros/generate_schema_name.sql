{#
  No Athena, cada camada vira um database do Glue por ambiente: pulso_dev_bronze,
  pulso_prod_gold etc. (criados pelo Terraform). No DuckDB local, fica só bronze/silver/gold.
#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- set camada = custom_schema_name or 'gold' -%}
    {%- if target.type == 'athena' -%}
        pulso_{{ target.name }}_{{ camada }}
    {%- else -%}
        {{ camada }}
    {%- endif -%}
{%- endmacro %}
