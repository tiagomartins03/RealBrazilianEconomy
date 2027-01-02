# Documentação do Pulso Econômico

O Pulso Econômico reúne dados públicos do Banco Central, do IBGE e do Ministério do Trabalho
num painel que responde a três perguntas: **como está a economia brasileira agora**, **para onde
ela aponta** e **quanto confiar nesse sinal**. Tudo roda numa máquina comum, com um comando, sem
conta na nuvem.

![Topo do painel: indicadores-resumo e o termômetro de risco de recessão](img/painel-risco.png)

## Por onde começar

| Se você quer… | Leia |
|---|---|
| Entender o que o painel mostra e como ler cada gráfico | [Guia do painel](visao-geral.md) |
| Saber como os dados viajam da API até o gráfico | [Arquitetura](arquitetura.md) |
| Ver de onde vem cada número e como incluir uma série nova | [Fontes e séries](fontes-e-series.md) |
| Instalar, rodar, agendar no Airflow ou resolver um problema | [Operação](operacao.md) |
| Entender o cálculo do risco de recessão, com exemplos reais | [Metodologia](metodologia.md) |
| Saber por que cada decisão técnica foi tomada | [ADRs](adr/) |
| Ver o que vem pela frente | [Roadmap](roadmap.md) |

## O projeto em números

| | |
|---|---|
| Fontes de dados | 5 APIs públicas: BCB SGS, BCB Focus, IBGE SIDRA, IBGE IPCA (SIDRA 7060/7062) e Ipeadata, mais o FTP do MTE para o CAGED |
| Séries no catálogo | 42, mais o PIB por setor e componente e ~450 categorias do IPCA e do IPCA-15 (9 grupos, 19 subgrupos, 51 itens, 377 subitens) |
| Histórico | desde 2000 (Focus desde 2010, PIB desde 1996, IPCA por item desde 2020) |
| Modelos dbt | 23 modelos em 3 camadas, 5 seeds, 80 testes de qualidade |
| Testes Python | 70 testes (pytest), mais a validação da DAG no CI |
| Painel | um único arquivo HTML (~5 MB) com três abas (Indicadores, Desempenho e Estatais), sem servidor |
| Formas de rodar | `pulso atualizar` local, Docker, ou Airflow 3 no Docker com agenda semanal e checagem diária do CAGED |

## Glossário rápido

| Termo | Significado |
|---|---|
| **Antecedente** | Indicador que costuma virar antes da economia (juros, câmbio, crédito, Focus, produção de bens de capital e duráveis) |
| **Coincidente** | Indicador que se move junto com a economia (IBC-Br, produção industrial, varejo, serviços, inflação, CAGED) |
| **Defasado** | Indicador que reage depois (desemprego, inadimplência, endividamento, PIB trimestral) |
| **Polaridade** | +1 se subir é bom para a economia (PIB), −1 se subir é ruim (desemprego) |
| **Difusão** | % dos indicadores antecedentes que estão piorando |
| **Intensidade** | Quanto, em média, os antecedentes pioram, medido em desvios padrão |
| **Resultado primário** | Receita menos despesa, sem contar juros. Positivo é superávit; negativo, déficit |
| **CODACE** | Comitê da FGV que data oficialmente as recessões brasileiras |
| **AUC** | Nota de 0,5 (sorte) a 1 (perfeito) para a capacidade de um sinal separar dois grupos |
| **Impacto (p.p.)** | Variação do preço × peso do item: quantos pontos do IPCA vieram daquele item |
| **Landing** | Primeira parada dos dados no lake: Parquet bruto, nunca sobrescrito |
| **Marca d'água** | Última data recebida de cada série; a próxima execução continua dali |
| **Bronze / silver / gold** | Camadas do dbt: dados limpos → dados organizados → tabelas prontas para o painel |
