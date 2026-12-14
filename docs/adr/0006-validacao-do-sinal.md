# ADR 0006 — Como validar o sinal de recessão, e por que ainda não há modelo logístico

**Status:** aceito · **Data:** 2026-12

## Contexto

A primeira versão do índice de difusão foi "validada" comparando a média dentro e fora das
recessões: 53% contra 37%. Essa comparação tinha quatro problemas:

1. **Só media coincidência.** Um índice que sobe *durante* a recessão não serve para prevê-la.
2. **Pouca história.** O índice começava em 2010 e via só 2 recessões (2014–16 e 2020).
3. **Só sinais financeiros.** Juros, câmbio, crédito e expectativas. Nenhuma medida de produção.
4. **Contagem sem intensidade.** Uma piora marginal pesava o mesmo que um colapso.

## Decisão

1. **Antecedentes de atividade real:** produção industrial de bens de capital e de bens de
   consumo duráveis (IBGE, PIM-PF, tabela 8887, com ajuste sazonal, desde 2002). Elas
   estendem o índice até 2004.
   Confiança (FGV), papelão ondulado (Empapel) e horas trabalhadas (CNI) ficaram de fora
   porque não têm API aberta (ver roadmap).
2. **Cronologia oficial completa do CODACE** de 1995 em diante, no seed `codace_recessoes`.
3. **Teste por horizonte** em `mart_validacao_sinal`. Para h = 0, 3, 6 e 12 meses, a pergunta é:
   "uma recessão começa nos próximos h meses?". Meses já em recessão ficam de fora. A métrica
   principal é a **AUC**, calculada no próprio SQL pela estatística de Mann-Whitney.
   Só entram meses cujo horizonte o CODACE já datou (até o 3º tri/2023, var `codace_datado_ate`).
4. **Índice de intensidade:** média da variação padronizada ajustada pela polaridade,
   limitada a ±3 desvios. Ele fica ao lado da difusão.
5. **Aquecimento da padronização:** o z-score só vale depois de 24 variações observadas.
   O desvio padrão calculado com 3 ou 4 pontos produzia sinais espúrios no começo das séries.

## Resultado (dezembro de 2026)

| Pergunta | Meses positivos | AUC difusão | AUC intensidade |
|---|---|---|---|
| Está em recessão agora? | 45 (3 recessões) | 0,81 | 0,79 |
| Começa em até 3 meses? | 9 | 0,67 | 0,55 |
| Começa em até 6 meses? | 18 | 0,60 | 0,56 |
| Começa em até 12 meses? | 36 | 0,49 | 0,50 |

O teste vai de mar/2004 a set/2023 e cobre as recessões de 2008–09, 2014–16 e 2020.

Leitura honesta:

- **Como termômetro, o índice funciona.** Ele separa bem os meses de recessão dos demais.
- **Como antecedente, ainda não.** O sinal de 3 meses é moderado e se apoia em 9 meses
  positivos, vindos de só 3 episódios. Com 12 meses de antecedência, o resultado é igual a jogar uma moeda.
- **A intensidade não superou a contagem simples.** A explicação provável é que o limite de
  ±3 desvios e a média entre séries muito diferentes diluem o sinal. A contagem é mais robusta
  a outliers.

## Por que não um modelo logístico ou probit agora

- **Poucos eventos.** No período com dados há 3 recessões. Um modelo com 9 variáveis e
  3 episódios positivos se ajusta ao ruído, e qualquer AUC dentro da amostra seria enganosa.
- **Os insumos não antecipam.** A tabela acima mostra pouca informação a 6 e 12 meses.
  Um modelo não cria antecedência que as variáveis não têm. Ele só a pondera.
- **Faltaria honestidade temporal.** Os índices usam valores já revisados. Um modelo sério
  precisa do backtest point-in-time (`fct_observacao_historico`) e de validação deixando uma
  recessão de fora por vez.

Ordem recomendada: (1) antecedentes que de fato antecipem, começando pela inclinação da
curva de juros; (2) backtest point-in-time; (3) só então o modelo, avaliado por esta mesma
tabela.
