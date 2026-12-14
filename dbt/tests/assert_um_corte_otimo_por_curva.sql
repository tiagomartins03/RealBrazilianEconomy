-- Cada curva ROC (índice × horizonte) precisa ter exatamente um ponto de corte ótimo.
select indice, horizonte_meses, sum(case when corte_otimo then 1 else 0 end) as otimos
from {{ ref('mart_roc') }}
group by indice, horizonte_meses
having sum(case when corte_otimo then 1 else 0 end) <> 1
