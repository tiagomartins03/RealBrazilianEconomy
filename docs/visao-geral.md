# Guia do painel

O painel é um único arquivo HTML (`dashboard/build/index.html`) gerado a cada atualização. Abre
em qualquer navegador, funciona sem servidor e pode ser enviado por e-mail. Ele só precisa de
internet para carregar a biblioteca de gráficos (ECharts, via CDN). Respeita o tema claro ou
escuro do sistema, e todos os números, datas e eixos estão em português.

O painel tem três abas: **Indicadores** (seções 1 a 11), **Desempenho** e **Estatais**.

Este guia percorre o painel de cima para baixo e explica, para cada seção, **o que ela mostra**,
**como ler** e **de onde vêm os dados**.

---

## 1. Abertura

A manchete é escrita a partir dos dados: o PIB do último trimestre e a faixa do risco de recessão. Se
o índice está a menos de 2 pontos da faixa seguinte, ela avisa ("no limite da atenção"). A mancha
abaixo mostra a parte dos sinais antecedentes que está piorando (média de 3 meses), com as
recessões oficiais marcadas. Na sequência vêm quatro números:

| Número | O que é | Fonte |
|---|---|---|
| PIB do último trimestre | crescimento contra o trimestre anterior e contra o mesmo trimestre do ano anterior | IBGE |
| PIB esperado para o ano | mediana das projeções do mercado | Boletim Focus |
| IPCA esperado para o ano | idem | Boletim Focus |
| Selic esperada no fim do ano | idem | Boletim Focus |

O título de cada seção também muda com os dados, e o menu fixo da aba Indicadores leva direto a cada uma.

## 2. Risco de recessão

![Termômetro de risco de recessão](img/painel-risco.png)

Um **termômetro** que acompanha 9 indicadores antecedentes: Selic, dólar, concessões de
crédito, as quatro expectativas do Focus (PIB, IPCA, Selic e câmbio) e a produção de bens de
capital e de bens duráveis. Para cada um, o projeto decide todo mês se ele está melhorando,
estável ou piorando, comparando a média móvel com a variação típica da própria série.

- **Seletor de índice:**
  - *Quantos sinais estão piorando (%)*: o índice de difusão.
  - *Quão forte é a piora*: o índice de intensidade, medido em desvios padrão.
- **Faixas cinzas:** as recessões oficiais do CODACE/FGV (2008–09, 2014–16, 2020).
- **Linhas tracejadas:** os cortes de *atenção* (amarela) e *alto* (vermelha), tirados do
  histórico.
- **Leitura de hoje:** uma frase com o valor atual, a faixa e quais sinais pioraram no último mês,
  pelo nome.

Abaixo do gráfico ficam duas tabelas, que abrem com um clique:

- **Quando acender o alerta?** Mostra cada corte com a taxa de acertos (meses de recessão em que
  o alerta acendeu) e de alarmes falsos (meses normais em que acendeu).
- **O termômetro funciona?** É o teste contra as recessões de verdade: uma nota (AUC) para quatro
  perguntas, de "está em recessão agora?" a "começa em até 12 meses?". O resumo é honesto: o
  termômetro **confirma bem** uma recessão em curso (nota 0,81), mas **antecipa pouco**
  (0,67 com 3 meses e cerca de 0,5, ou seja, sorte, com 12 meses).

O cálculo completo, com exemplos de meses reais, está na [metodologia](metodologia.md).

## 3. PIB trimestral (IBGE)

- **Cartões:** as quatro taxas oficiais do último trimestre (contra o trimestre anterior, contra
  o mesmo trimestre do ano anterior, acumulado no ano e em 4 trimestres).
- **Gráfico de componentes:** variação por setor (agropecuária, indústria, serviços) e por
  componente da demanda (consumo das famílias, governo, investimento, exportações,
  importações), com um seletor de taxa.
- **Histórico desde 1996**, com as recessões do CODACE ao fundo.

Os números são os divulgados no dia do PIB, já com as revisões que o IBGE faz nos trimestres
anteriores. O projeto guarda todas as versões (veja [Arquitetura](arquitetura.md#histórico-de-revisões)).

## 4. Indicadores de atividade econômica

![Tabela de atividade](img/painel-atividade.png)

Tabela de conjuntura no formato usado por bancos e consultorias. Cada linha é um índice com
ajuste sazonal, e as colunas mostram a variação:

- **colunas de mês:** contra o mês anterior;
- **colunas de trimestre:** média dos três meses contra a média do trimestre anterior.

As linhas são o IBC-Br (e seus setores agropecuária, indústria e serviços), a PIM (geral e
transformação), a PMC (restrita e ampliada) e a PMS (total e serviços às famílias). As variações
negativas aparecem em vermelho, e "—" indica dado ainda não divulgado.

**Tooltip:** ao passar o mouse sobre uma linha, aparece uma explicação em linguagem simples do
indicador, o último valor e a fonte.

## 5. Inflação: IPCA e IPCA-15

![Seção de inflação](img/painel-inflacao.png)

A seção mais interativa do painel.

- **Gráfico principal:**
  - barras com a variação de cada mês, com o valor escrito sobre a barra;
  - linha com o acumulado no ano;
  - linhas da **meta** do Banco Central e do **teto** da tolerância.
- **Frase de destaque:** variação no mês, no ano e em 12 meses, e se o índice está acima do
  teto. A meta oficial é medida em 12 meses.
- **O que pesou no bolso:** o **impacto** de cada grupo e item em pontos percentuais
  (variação × peso). Um item caro que subiu pouco, como energia elétrica, pode pesar mais que um
  item barato que subiu muito, como o tomate.
- **Itens que mais pesaram e que mais aliviaram:** podem ser vistos no mês ou em 12 meses.

**Filtros e interação cruzada:**

| Ação | Efeito |
|---|---|
| Trocar índice (IPCA / IPCA-15), ano ou mês | atualiza tudo: frase, cartões, grupos e tabelas |
| Clicar num mês do gráfico principal (a coluna inteira é clicável) | seleciona aquele mês |
| Clicar num grupo (ex.: Transportes) | filtra as tabelas para os itens do grupo e desenha, no gráfico principal, a variação mensal do grupo |
| Clicar de novo no grupo, ou em "limpar" | remove o filtro |

O histórico por item começa em 2020.

## 6. Mercado de trabalho formal (Novo CAGED)

![Seção do CAGED](img/painel-caged.png)

Empregos com carteira assinada, segundo o Ministério do Trabalho.

- **Cartões:** saldo do mês, admissões, desligamentos, saldo em 12 meses e estoque de empregos.
- **Gráficos:** admissões e desligamentos mês a mês, e o saldo, em vermelho quando negativo.

Os números **não têm ajuste sazonal**: dezembro, por exemplo, é sempre negativo. Por isso as
comparações são com o mesmo mês do ano anterior e com o acumulado em 12 meses.

## 7. Endividamento das famílias

Dívidas das famílias com bancos e financeiras, em relação à renda.

- **Endividamento:** saldo das dívidas sobre a renda dos últimos 12 meses, com e sem o
  financiamento imobiliário.
- **Comprometimento de renda:** quanto da renda do mês vai para as parcelas, dividido entre juros
  e amortização.

O Banco Central divulga esses dados com cerca de dois meses de atraso.

## 8. Situação atual de cada indicador

Uma tabela com todas as séries que entram na análise de tendência, agrupadas por tipo
(antecedente, coincidente, defasado). As colunas são:

- o último valor;
- um minigráfico dos últimos 24 períodos (não aparece no celular);
- a **direção** (subindo, caindo, estável) da média móvel de 3 períodos;
- a **avaliação** (melhorando, piorando, estável), que considera se subir é bom ou ruim. Por
  exemplo, desemprego subindo é "piorando".

**Tooltip:** explica o indicador para leigos e mostra a média móvel, a variação e a fonte.

## 9. Série histórica

Escolha qualquer indicador do catálogo para ver a série inteira, com o valor de cada período e a
média móvel de 3 períodos. Para dar zoom, use a roda do mouse sobre o gráfico; para andar no
tempo, arraste.

## 10. Expectativas do mercado (Boletim Focus)

Evolução semanal da mediana das projeções de cerca de 100 instituições para PIB, IPCA, Selic e
câmbio, no ano corrente e no seguinte. Ajuda a ver se o mercado está revisando para cima ou para
baixo.

## 11. Frequência de atualização das fontes

Uma linha por indicador, da próxima divulgação mais perto para a mais distante:

- **Dado mais recente no painel:** o período do último número disponível. "Há dado mais novo na
  fonte" avisa que o IBGE já divulgou um período que o painel ainda não tem.
- **Última atualização:** o dia da última divulgação antes de o painel ser gerado.
- **Próxima atualização:** a data da próxima divulgação. As datas são das agendas oficiais do IBGE
  e do Banco Central. Dólar, Ibovespa, juros futuros e Novo CAGED não têm agenda para consultar e
  aparecem como estimativa, assim como as divulgações que o órgão ainda não agendou.

Se você abrir um painel antigo, as datas que já passaram aparecem com o aviso para atualizá-lo.

## Aba Desempenho

![Aba Desempenho](img/painel-desempenho.png)

Mostra quanto o **dólar**, a **bolsa** (Ibovespa) e os **juros futuros** variaram, semana a semana, depois do
segundo turno, e compara o PIB, a atividade e o emprego de hoje com os de governos que enfrentaram recessão.
Abre direto em `index.html#desempenho`.

### Dólar, bolsa e juros futuros

- **Base:** a última cotação antes da votação, que é sempre num domingo (em geral, a de sexta-feira).
- **Cada semana:** a última cotação de segunda a domingo. A semana atual usa a mais recente já divulgada.
- **Percentual, não reais:** o dólar custava R$ 2,48 em 2014 e R$ 5,04 em 2026, e a mesma alta em reais
  significaria coisas diferentes. O Ibovespa passou de 10 mil pontos em 2002 para mais de 200 mil em 2026. O
  tooltip mostra a cotação (ou os pontos) no começo e na semana escolhida.
- **Juros em pontos percentuais:** a taxa já é um percentual. Ir de 12% para 13% aparece como +1 p.p.
- **Comparação:** 2026 contra uma eleição por vez ou contra todas, até a semana atual, em 6 meses ou em 1 ano.

O dólar é o PTAX de venda do Banco Central; o Ibovespa é o fechamento da B3, via Ipeadata, sem descontar a
inflação.

Os juros futuros são a taxa prefixada de **12 meses**: quanto o mercado cobra hoje para emprestar por um ano. Ela
indica o que se espera para a Selic, mas inclui um prêmio pelo risco e por isso não é uma previsão exata. Acima do
gráfico, o painel compara essa taxa com a Selic atual e com a previsão do Focus.

Os três também reagem a fatores de fora da eleição, como os juros nos Estados Unidos: a comparação mostra o que
aconteceu, não a causa. Os vencedores e as datas estão em `ELEICOES`, no `painel.html`.

### PIB e atividade: comparação com governos que enfrentaram recessão

Um gráfico só, com dois seletores: o indicador (PIB ou um dos 10 índices) e o governo comparado com o
atual. Cada linha mostra quanto o indicador estava acima ou abaixo do nível do segundo turno da eleição.
No PIB, a base é o 3º trimestre do ano da eleição, o último antes do segundo turno.

A tabela resume os 11 indicadores em todos os governos: o crescimento em um ano até o mesmo momento, ou
nos 12 meses seguintes. Usa a média de três meses contra a de um ano antes; no PIB, a taxa do IBGE.
Governos anteriores ao começo da série aparecem com "–".

### Emprego: comparação com governos que enfrentaram recessão

O gráfico mostra a variação mensal do emprego formal com ajuste sazonal (estoque de um mês menos o do
mês anterior), contada em meses desde o segundo turno da eleição. A linha de 2026 é comparada com a de
um governo por vez: Dilma (2014), Lula 1 (2002), Lula 2 (2006) ou Bolsonaro (2018). A área cinza é a
recessão daquele governo, segundo o CODACE. Dá para ver em vagas ou em % do total de empregos.

A tabela abaixo traz outros indicadores no mesmo ponto de cada governo, e a última linha diz o que
aconteceu com o emprego nos 12 meses seguintes.

O governo FHC fica de fora: foi eleito em 1998 no primeiro turno e a série começa em 2000. O CAGED
mudou de método em 2020, então a comparação com os governos anteriores é aproximada.

## Aba Estatais

![Aba das estatais](img/painel-estatais.png)

Fica separada dos indicadores: o botão está no topo da página, e o endereço `index.html#estatais` abre
direto nela. Mostra o **resultado primário** das empresas estatais: receita menos despesa, sem contar juros.

- **Por ano:** barras das estatais federais, estaduais e municipais, com o total em um ponto. Todos os anos
  somam os mesmos meses (de janeiro ao último mês divulgado), para a comparação ser justa.
- **Entre governos:** resultado acumulado desde a posse, o governo atual contra um anterior. A tabela traz a
  média por ano de cada governo, porque eles têm durações diferentes.

Os valores são corrigidos pelo IPCA até o último mês divulgado. O Banco Central publica a necessidade de
financiamento, em que déficit é positivo; o painel inverte o sinal. Petrobras, Eletrobras e estatais
financeiras ficam de fora. As estaduais e municipais respondem a governadores e prefeitos, por isso a
comparação entre presidentes começa pelas federais.

Em dezembro de 2019, o Tesouro repassou cerca de R$ 9,6 bilhões a estatais (R$ 7,6 bilhões à Emgepron). O
resultado das federais naquele mês teve o mesmo tamanho, e por isso o painel mostra também a soma sem ele.

## Rodapé

Mostra a data e a hora em que o painel foi gerado e os links de todas as fontes. O painel é
descritivo: **não é previsão nem recomendação**.
