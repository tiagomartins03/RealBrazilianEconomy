# Roadmap

Estado em janeiro de 2027. As fases estão na ordem em que fazem sentido. Cada uma pode virar um PR
com um resultado visível.

## Fase 0: fundação local ✅

- [x] Ingestão BCB SGS e Focus, incremental, com janela de revisão
- [x] PIB trimestral do IBGE (SIDRA 5932): 4 taxas × PIB, setores e demanda, com histórico de revisões
- [x] Landing append-only com `ingerido_em` e versões reconstruídas no dbt ([ADR 0004](adr/0004-landing-append-only-bitemporal.md))
- [x] dbt: staging → intermediate → marts, com testes de qualidade
- [x] Índice de difusão + recessões CODACE como referência
- [x] DAG Airflow (TaskFlow, compatível com Airflow 2 e 3)
- [x] Painel HTML estático gerado a partir dos marts gold (`pulso painel`)
- [x] CI: lint, testes, pipeline de ponta a ponta
- [x] `pulso atualizar`: ingestão + dbt + painel num comando; local como modo oficial ([ADR 0007](adr/0007-execucao-local-como-padrao.md))
- [x] Docker: imagem do pipeline e Airflow 3 local com a DAG semanal ([ADR 0008](adr/0008-docker-e-airflow-local.md))
- [x] Agenda oficial de divulgação de cada fonte ([fontes e séries](fontes-e-series.md))
- [x] Novo CAGED por duas fontes (Ipeadata e FTP do MTE), usando a mais nova, com checagem diária
- [x] Comparação do momento atual com governos que enfrentaram recessão (PIB, atividade e emprego)
- [x] Aba Desempenho: dólar, bolsa e juros futuros por semana depois do segundo turno, desde 2002
- [x] Aba das estatais: resultado primário desde 2002
- [ ] Executar a DAG `caged_diario` no Airflow (hoje só o carregamento é testado, no CI)

## Fase 1: mais sinais

| Fonte | O que entra | Por que é difícil |
|---|---|---|
| IBGE | Versões antigas do PIB, como foram publicadas | A API só traz os valores já revisados |
| Receita Federal (CNPJ) | Abertura e fechamento de empresas por mês | ~5 GB zipados; exige particionamento |
| ONS | Carga de energia (proxy de atividade em tempo quase real) | Série diária, boa para nowcasting |
| Tesouro Nacional | Curva de juros (inclinação 10a–1a: inversão antecede recessões) | Montar a curva a partir dos títulos |
| ABECIP / FipeZap | Financiamento imobiliário e preço de imóveis | Planilhas sem API |

- [ ] Deflacionar as concessões de crédito pelo IPCA (hoje estão em R$ correntes)
- [x] Cronologia oficial do CODACE de 1995 em diante no seed `codace_recessoes`
- [x] Varejo (PMC) e serviços (PMS) na tabela de atividade
- [x] Produção industrial (PIM-PF): bens de capital e duráveis como antecedentes de atividade real
- [ ] Confiança da indústria e do consumidor (FGV): sem API aberta; avaliar acesso ao FGV Dados
- [ ] Expedição de papelão ondulado (Empapel) e horas trabalhadas (CNI): só planilhas/PDF
- [ ] Inclinação da curva de juros (DI longo − DI curto): o antecedente mais citado na literatura

## Fase 2: horizonte de recessão

- [x] Teste de antecedência por horizonte (0/3/6/12 meses) com AUC: `mart_validacao_sinal`
- [x] Índice de intensidade (z-score ajustado pela polaridade) comparado à difusão
- [ ] Backtest **point-in-time** usando `fct_observacao_historico`: o índice de cada mês
      calculado só com o que se sabia naquele mês (hoje usa os valores já revisados)
- [ ] Modelo logístico/probit, só depois de haver antecedentes que de fato antecipem
      (ver [ADR 0006](adr/0006-validacao-do-sinal.md)); validação deixando uma recessão de fora por vez
- [ ] Página no painel com a probabilidade e o desempenho histórico
