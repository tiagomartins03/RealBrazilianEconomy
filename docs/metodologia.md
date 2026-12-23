# Metodologia: como o risco de recessão é calculado

Este documento explica, passo a passo, como os dados públicos viram os dois índices do painel
(**difusão** e **intensidade**) e como eles são testados contra as recessões oficiais.
Todos os números dos exemplos são reais, da execução de 11/12/2026.

O cálculo inteiro é SQL no dbt e roda igual no DuckDB (local) e no Athena (AWS).
Nada usa IA nem modelo treinado: são médias, desvios padrão e contagens.

```
séries brutas ──▶ grade mensal ──▶ tendência por série ──▶ índices do mês ──▶ média 3 meses ──▶ validação ──▶ faixas
(SGS, Focus,      (int_obs_         (mart_tendencias)       (mart_indice_      (mart_risco_       (mart_validacao_ (mart_roc,
 SIDRA)            periodo)                                  difusao)           recessao)          sinal)          mart_faixas_risco)
```

---

## 1. Os dados de entrada

O catálogo fica em [`dbt/seeds/dim_serie.csv`](../dbt/seeds/dim_serie.csv). Cada série tem dois
atributos que definem como ela entra no cálculo:

- **`tipo_indicador`**: *antecedente* (costuma mudar antes da economia), *coincidente* (muda
  junto) ou *defasado* (confirma depois). **Só os antecedentes entram nos índices de risco.**
  As outras séries aparecem no painel, mas não no índice.
- **`polaridade`**: `+1` quando subir é bom para a economia e `−1` quando subir é ruim.

| Série | Fonte | Freq. | Tipo | Polaridade | Por quê |
|---|---|---|---|---|---|
| Meta da Selic | BCB SGS 432 | diária | antecedente | −1 | juro alto esfria crédito e investimento |
| Dólar (venda) | BCB SGS 1 | diária | antecedente | −1 | real fraco sinaliza estresse e pressiona inflação |
| Concessões de crédito | BCB SGS 20631 | mensal | antecedente | +1 | crédito novo financia consumo e investimento |
| Focus: PIB do ano | BCB Focus | semanal | antecedente | +1 | expectativa de crescimento do mercado |
| Focus: IPCA do ano | BCB Focus | semanal | antecedente | −1 | expectativa de inflação |
| Focus: Selic no fim do ano | BCB Focus | semanal | antecedente | −1 | expectativa de aperto monetário |
| Focus: câmbio no fim do ano | BCB Focus | semanal | antecedente | −1 | expectativa de real fraco |
| Produção de bens de capital | IBGE PIM-PF 8887 | mensal | antecedente | +1 | máquinas hoje = produção amanhã |
| Produção de bens duráveis | IBGE PIM-PF 8887 | mensal | antecedente | +1 | o consumo mais sensível a crédito e confiança |
| IBC-Br e setores, IPCA, PIM, PMC, PMS, Novo CAGED | BCB / IBGE / Ipeadata | mensal | coincidente | ±1 | |
| PIB trimestral, desemprego, inadimplência, endividamento | BCB | mens./trim. | defasado | ±1 | |

A lista completa, com o código de cada série, está em [Fontes e séries](fontes-e-series.md).

---

## 2. Grade mensal

**Modelo:** [`int_obs_periodo`](../dbt/models/intermediate/int_obs_periodo.sql)

As séries têm frequências diferentes, então todas são levadas a **um valor por mês**:

- **Diárias e semanais** (Selic, dólar, Focus) viram a **média do mês**.
- **Mensais e trimestrais** ficam como estão.
- Para cada observação, vale o **valor vigente**, ou seja, a última versão publicada.
  O histórico de revisões é guardado à parte, em `int_obs_versoes`.
- **Focus:** usa-se a **mediana** das projeções para o **ano corrente** em cada coleta
  ([`int_focus_series`](../dbt/models/intermediate/int_focus_series.sql)).

> Exemplo: o dólar de dez/2026 é a média das cotações de 1 a 11/12, igual a 5,6737.
> O mês ainda está em andamento, então esse valor muda até o fim de dezembro.

---

## 3. Tendência de cada série

**Modelo:** [`mart_tendencias`](../dbt/models/marts/mart_tendencias.sql) · parâmetros em
[`dbt_project.yml`](../dbt/dbt_project.yml)

Para cada série *s* e mês *t*, com janela `N = 3` (`janela_media`):

```
1. média móvel         MM(t)       = média de valor(t), valor(t−1), valor(t−2)
2. variação            Δ(t)        = MM(t) − MM(t−3)
                                     (últimos 3 meses contra os 3 anteriores, sem sobreposição)
3. desvio histórico    σ(t)        = desvio padrão amostral de Δ(início … t)
                                     (janela expansiva: só usa o passado)
4. variação padronizada z(t)        = Δ(t) / σ(t)     se houver ≥ 24 variações observadas
                                     (senão, nulo)
5. direção             subindo   se z >  0,25
                       caindo    se z < −0,25          (limiar_tendencia)
                       estável   caso contrário
6. avaliação           melhorando se z × polaridade >  0,25
                       piorando   se z × polaridade < −0,25
                       estável    caso contrário
```

Por que cada escolha:

- **A média móvel** tira o ruído de um mês isolado.
- **Padronizar pelo desvio da própria série** torna as séries comparáveis entre si.
  Uma alta de R$ 0,35 no dólar e uma alta de 1 ponto na Selic viram "quantos desvios
  isso representa *para aquela série*".
- **A janela expansiva** garante que o z-score de 2015 não use a volatilidade de 2020.
  Nenhum cálculo olha para o futuro.
- **O aquecimento de 24 variações** existe porque um desvio padrão calculado com 3 ou 4 pontos
  é instável e produzia sinais falsos no começo de cada série.
- **A polaridade** traduz direção em avaliação. Dólar *subindo* é *piorando*. Produção *subindo*
  é *melhorando*.

### Exemplo: dólar em dez/2026

| Mês | Valor (média do mês) | MM 3 meses | Δ (contra MM de 3 meses antes) | z | Avaliação |
|---|---|---|---|---|---|
| set/2026 | 5,1447 | 5,1373 | +0,0892 | +0,40 | piorando |
| out/2026 | 5,1294 | 5,1424 | +0,0674 | +0,30 | piorando |
| nov/2026 | 5,6645 | 5,3129 | +0,1813 | +0,82 | piorando |
| dez/2026 | 5,6737 | **5,4892** | **+0,3519** | **+1,58** | **piorando** |

- MM(dez) = (5,1294 + 5,6645 + 5,6737) / 3 = **5,4892**
- Δ(dez) = MM(dez) − MM(set) = 5,4892 − 5,1373 = **+0,3519**
- z(dez) = 0,3519 / σ = **+1,58**, com σ ≈ 0,22, o desvio das variações desde 2000
- z × polaridade = 1,58 × (−1) = −1,58, que é menor que −0,25 → **piorando**

---

## 4. Índice de difusão

**Modelo:** [`mart_indice_difusao`](../dbt/models/marts/mart_indice_difusao.sql)

```
difusão(t) = 100 × (antecedentes "piorando" em t) / (antecedentes avaliados em t)
```

O mês só entra se tiver **pelo menos 3 antecedentes avaliados**. É a medida mais fácil de
explicar: "quantos sinais de alerta estão acesos".

### Exemplo: out/2026

| Antecedente | z | Polaridade | z × pol. | Avaliação |
|---|---|---|---|---|
| Dólar | +0,30 | −1 | −0,30 | **piorando** |
| Bens de capital | −0,26 | +1 | −0,26 | **piorando** |
| Bens duráveis | −0,09 | +1 | −0,09 | estável |
| Concessões de crédito | −0,07 | +1 | −0,07 | estável |
| Focus PIB | −0,03 | +1 | −0,03 | estável |
| Focus Selic | −0,05 | −1 | +0,05 | estável |
| Focus câmbio | −0,07 | −1 | +0,07 | estável |
| Focus IPCA | −0,10 | −1 | +0,10 | estável |
| Meta Selic | −0,39 | −1 | +0,39 | melhorando |

Difusão = 100 × 2 / 9 = **22,2%**

---

## 5. Índice de intensidade

**Mesmo modelo.** A difusão trata uma piora marginal (z = −0,26) igual a um colapso (z = −3).
A intensidade mede *quanto* os antecedentes pioraram:

```
piora(s, t)       = −1 × limite(z × polaridade, −3, +3)
intensidade(t)    = média de piora(s, t) entre os antecedentes avaliados
```

- **Sinal trocado:** maior valor significa pior, como na difusão.
- **Limite de ±3 desvios** (`limite_intensidade`): um choque isolado, como o de 2020, não
  domina o índice.
- **Unidade:** desvios padrão. Zero é neutro.

### Exemplo: out/2026

Soma de z × pol. da tabela acima: −0,30 − 0,26 − 0,09 − 0,07 − 0,03 + 0,05 + 0,07 + 0,10 + 0,39 = −0,14

Intensidade = −1 × (−0,14 / 9) = **+0,016**, levemente pior que o neutro

---

## 6. O número do painel: média de 3 meses

**Modelo:** [`mart_risco_recessao`](../dbt/models/marts/mart_risco_recessao.sql)

Os dois índices são suavizados mais uma vez, com a média dos últimos 3 meses:

> Difusão de out/2026 = média de ago (22,2), set (22,2) e out (22,2) = **22,2%**
> Intensidade de out/2026 = média de −0,006, −0,044 e +0,016 = **−0,011**

Cada mês também é marcado como `em_recessao` se cair dentro de uma recessão da cronologia
oficial do CODACE ([`codace_recessoes`](../dbt/seeds/codace_recessoes.csv)). Esses meses viram
as faixas cinzas do gráfico.

---

## 7. Validação: o sinal antecipa recessões?

**Modelo:** [`mart_validacao_sinal`](../dbt/models/marts/mart_validacao_sinal.sql) ·
decisão em [ADR 0006](adr/0006-validacao-do-sinal.md)

Para cada índice e cada horizonte *h* (`horizontes_validacao: [0, 3, 6, 12]`), cada mês recebe
um rótulo:

| h | Mês "positivo" | Meses incluídos |
|---|---|---|
| 0 | está dentro de uma recessão | todos |
| 3, 6, 12 | uma recessão **começa** nos próximos *h* meses | só meses **fora** de recessão |

Só entram meses cujo horizonte inteiro o CODACE já datou (até `codace_datado_ate` = set/2023).
Depois disso, "sem recessão" ainda não é um gabarito confiável.

A métrica é a **AUC**: a probabilidade de um mês positivo, sorteado ao acaso, ter índice maior
que um mês negativo também sorteado. Ela é calculada no SQL pela estatística de Mann-Whitney:

```
ordenar todos os meses pelo índice e dar postos 1, 2, 3, …  (empates recebem o posto médio)
AUC = (soma dos postos dos positivos − P × (P + 1) / 2) / (P × N)
      P = meses positivos, N = meses negativos
```

0,5 equivale a jogar uma moeda, e 1 é separação perfeita.

### Resultado (mar/2004 a set/2023; recessões de 2008–09, 2014–16 e 2020)

| Pergunta | Meses positivos | AUC difusão | AUC intensidade |
|---|---|---|---|
| Está em recessão agora? | 45 | **0,81** | 0,79 |
| Começa em até 3 meses? | 9 | 0,67 | 0,55 |
| Começa em até 6 meses? | 18 | 0,60 | 0,56 |
| Começa em até 12 meses? | 36 | 0,49 | 0,50 |

**Leitura:** o índice funciona como *termômetro*, porque identifica a recessão em curso. Como
*antecedente*, ainda é fraco: o sinal de 3 meses é moderado e vem de só 3 episódios.

### Faixas de risco: o corte ótimo (índice de Youden)

**Modelos:** [`mart_roc`](../dbt/models/marts/mart_roc.sql) →
[`mart_faixas_risco`](../dbt/models/marts/mart_faixas_risco.sql)

Para transformar o índice em faixas (baixo, atenção, alto) sem escolher números a olho,
a curva ROC é calculada no SQL. Cada valor observado do índice é testado como corte *c* na
regra "alerta se índice ≥ *c*":

```
sensibilidade(c)  = meses de recessão com índice ≥ c / meses de recessão
falso alarme(c)   = meses normais    com índice ≥ c / meses normais
especificidade(c) = 1 − falso alarme(c)
Youden J(c)       = sensibilidade + especificidade − 1
```

| Faixa | Critério | Difusão | Recessões pegas | Meses normais com alerta |
|---|---|---|---|---|
| **Alto** | corte de maior J (Youden) | ≥ **55,6%** | 60% dos meses | 8% |
| **Atenção** | maior corte que ainda pega 80% dos meses de recessão (`sensibilidade_faixa_atencao`) | ≥ **33,3%** | 80% dos meses | 42% |
| **Baixo** | abaixo da atenção | < 33,3% | | |

Como ler:

- **O corte exato importa pouco.** O J é quase plano: qualquer corte entre **51,9% e 58,3%**
  fica a até 0,02 do máximo (`tolerancia_youden`). O mart informa essa faixa, e o painel a mostra.
- **"Alto" confirma, não antecipa.** Os cortes saem da pergunta "está em recessão agora?"
  (h = 0). Nos horizontes de 3, 6 e 12 meses, o Youden escolhe cortes sem utilidade.
  Com 3 meses de antecedência, por exemplo, sai 16,7%, que dispararia em 66% dos meses normais.
- **"Atenção" é frequente.** Em 42% dos meses normais o índice está nessa faixa ou acima.
  Ela quer dizer "vale acompanhar", não "recessão provável".
- **Os cortes são escolhidos dentro da amostra** (3 recessões). Eles descrevem o histórico e
  vão se mover quando o CODACE datar períodos novos. Um corte validado fora da amostra depende do
  backtest point-in-time (ver roadmap).

---

## 8. PIB do IBGE (seção à parte)

**Modelo:** [`mart_pib`](../dbt/models/marts/mart_pib.sql)

O PIB trimestral **não entra nos índices de risco**. Ele é publicado cerca de 60 dias depois do
fim do trimestre, então chega tarde demais para antecipar. Ele aparece como contexto, com as
taxas exatamente como o IBGE divulga (SIDRA 5932), sem nenhum recálculo:

- contra o trimestre anterior, com ajuste sazonal;
- contra o mesmo trimestre do ano anterior;
- acumulado no ano;
- acumulado em 4 trimestres.

---

## 9. Parâmetros

Todos ficam em `vars` no [`dbt_project.yml`](../dbt/dbt_project.yml). Ao mudar um deles, o
`dbt build` recalcula todo o histórico, e a tabela de validação mostra o efeito.

| Parâmetro | Valor | Efeito |
|---|---|---|
| `janela_media` | 3 | meses da média móvel e da comparação |
| `limiar_tendencia` | 0,25 | desvios necessários para contar como subida ou queda |
| `min_observacoes_padronizacao` | 24 | variações mínimas antes de calcular o z-score |
| `limite_intensidade` | 3 | teto, em desvios, de cada série na intensidade |
| `codace_datado_ate` | 2023-09-30 | último mês com gabarito confiável |
| `horizontes_validacao` | [0, 3, 6, 12] | horizontes testados |
| `sensibilidade_faixa_atencao` | 0,8 | fração dos meses de recessão que a faixa "atenção" precisa pegar |
| `tolerancia_youden` | 0,02 | distância do J máximo para um corte contar como equivalente |

---

## 10. Limitações conhecidas

1. **Valores revisados, não point-in-time.** O índice de 2015 é recalculado com os dados como
   estão *hoje*, já revisados. Quem olhava em 2015 via outros números. O histórico de versões
   existe (`fct_observacao_historico`), mas o backtest point-in-time ainda está no roadmap.
2. **Borda irregular.** As séries saem em datas diferentes. Em out/2026 havia 9 antecedentes
   avaliados. Em nov e dez, só 6, porque crédito e produção industrial ainda não tinham sido
   divulgados. A composição do índice muda nos meses mais recentes, e o painel mostra quantos
   foram avaliados.
3. **Mês corrente parcial.** As séries diárias entram com a média do mês até o dia da execução.
4. **Virada de ano no Focus.** Em janeiro, "ano corrente" passa a ser outro ano, e a série pode
   dar um salto que não é mudança de expectativa.
5. **Pesos iguais e polaridade fixa.** Cada antecedente vale o mesmo, e a polaridade não muda
   com o contexto. Juros em queda, por exemplo, contam sempre como "melhorando", mesmo quando
   caem porque a economia já está fraca.
6. **Poucas recessões.** São só 3 episódios no período testado. A AUC é um diagnóstico, não uma
   prova estatística. É por isso que ainda não há modelo logístico (ver [ADR 0006](adr/0006-validacao-do-sinal.md)).
