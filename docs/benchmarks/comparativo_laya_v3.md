# Comparativo de churn para o dashboard do Grupo Interjato

**Decisão para o dashboard do Grupo Interjato: reprovar o V3 como origem dos alertas de retenção.** Os 134 clientes receberam baixo nas duas dimensões, inclusive os 34 que cancelaram. As seis regras solicitadas produziram filas vazias. Mesmo baixando o corte para 5,67, o V3 encontrou 15 cancelamentos em 60 alertas. Com orçamento semelhante, a regressão logística encontrou 20 em 61 e identificou R$ 36.774,43 a mais de impacto mensal. Ela é a referência mais forte desta amostra para validar em um novo corte temporal.

Corte de 02/03/2026 às 12h (Fortaleza). Os mesmos 134 clientes incluem 34 com desativação total ou parcial posterior ao corte e 100 controles. As três avaliações usam esse desfecho comum. O recall de Early mede quantos desses 34 receberam alerta nessa dimensão. A validade da regra dos 90 dias é avaliada à parte. O impacto soma a perda mensal observada dos verdadeiros positivos, de R$ 203.458,54 disponíveis. Esse valor mede exposição identificada, sem estimar receita recuperada.

Base e V2 usam churn-v1. O V3 usa churn-v2 e quatro indicadores adicionais. O comparativo mede o efeito conjunto de contrato, atributos e modelo. A regressão logística produz uma probabilidade binária de desativação. Usa 20 atributos, pesos balanceados, imputação e padronização ajustadas em 1.531 exemplos históricos de 811 clientes, com os 134 IDs de teste excluídos. O alerta tabular usa probabilidade ≥ 0,50. Seus totais e AUCs reproduziram o diagnóstico original.

## Alertas oficiais por dimensão

Para os três modelos Laya, alto dispara o alerta por dimensão e basta um alto no combinado. A regressão logística só tem resultado combinado. Um traço indica uma saída inaplicável ou precisão indefinida quando nenhum alerta foi emitido.

| Dimensão | Indicador | laya:latest | laya-interjato-v2 | laya-interjato-v3 | Regressão logística |
| --- | ---: | ---: | ---: | ---: | ---: |
| Early Churn | VP | 9 | 1 | 0 | — |
| Early Churn | FP | 27 | 0 | 0 | — |
| Early Churn | FN | 25 | 33 | 34 | — |
| Early Churn | VN | 73 | 100 | 100 | — |
| Early Churn | Recall | 26,47% | 2,94% | 0,00% | — |
| Early Churn | Precisão | 25,00% | 100,00% | — | — |
| Early Churn | F1 | 25,71% | 5,71% | 0,00% | — |
| Early Churn | Taxa de FP | 27,00% | 0,00% | 0,00% | — |
| Early Churn | Impacto mensal (R$) | 70.055,46 | 8.102,15 | 0,00 | — |
| Revenue Churn | VP | 14 | 0 | 0 | — |
| Revenue Churn | FP | 53 | 0 | 0 | — |
| Revenue Churn | FN | 20 | 34 | 34 | — |
| Revenue Churn | VN | 47 | 100 | 100 | — |
| Revenue Churn | Recall | 41,18% | 0,00% | 0,00% | — |
| Revenue Churn | Precisão | 20,90% | — | — | — |
| Revenue Churn | F1 | 27,72% | 0,00% | 0,00% | — |
| Revenue Churn | Taxa de FP | 53,00% | 0,00% | 0,00% | — |
| Revenue Churn | Impacto mensal (R$) | 99.988,01 | 0,00 | 0,00 | — |
| Combinado | VP | 19 | 1 | 0 | 20 |
| Combinado | FP | 62 | 0 | 0 | 41 |
| Combinado | FN | 15 | 33 | 34 | 14 |
| Combinado | VN | 38 | 100 | 100 | 59 |
| Combinado | Recall | 55,88% | 2,94% | 0,00% | 58,82% |
| Combinado | Precisão | 23,46% | 100,00% | — | 32,79% |
| Combinado | F1 | 33,04% | 5,71% | 0,00% | 42,11% |
| Combinado | Taxa de FP | 62,00% | 0,00% | 0,00% | 41,00% |
| Combinado | Impacto mensal (R$) | 133.632,46 | 8.102,15 | 0,00 | 156.750,14 |

## Poder de ranqueamento

ROC-AUC mede a ordenação entre positivos e controles. PR-AUC usa integração trapezoidal da curva precisão–recall. A prevalência na amostra é 25,37%. O indicador combinado de probabilidades usa o máximo das duas somas por cliente.

| Indicador (ROC-AUC / PR-AUC) | laya:latest | laya-interjato-v2 | laya-interjato-v3 | Regressão logística |
| --- | ---: | ---: | ---: | ---: |
| Score combinado¹ | 0,5226 / 0,2657 | 0,5021 / 0,3020 | 0,4718 / 0,2448 | 0,5944 / 0,4250 |
| P(alto) + P(medio) · Early | 0,5918 / 0,2857 | 0,5691 / 0,2812 | 0,5482 / 0,2638 | — |
| P(alto) + P(medio) · Revenue | 0,5032 / 0,2804 | 0,5671 / 0,3363 | 0,4726 / 0,2419 | — |
| Maior soma entre dimensões | 0,5656 / 0,2832 | 0,5738 / 0,3053 | 0,4726 / 0,2419 | — |

¹ Score de risco salvo nos modelos Laya e probabilidade de desativação na regressão logística.

O score V3 tem 114 valores distintos. Receberam zero 0 dos 134 clientes, incluindo 0 dos 34 cancelamentos. No V2, esses totais eram 97 e 25. A ROC-AUC do score passou de 0,5021 para 0,4718.

## Regras e distribuição das quatro classes

| Indicador | laya:latest | laya-interjato-v2 | laya-interjato-v3 | Regressão logística |
| --- | ---: | ---: | ---: | ---: |
| Early alto acima de 90 dias (de 128) | 34 | 0 | 0 | — |
| Dados insuficientes · Early | 98 | 1 | 0 | — |
| Dados insuficientes · Revenue | 22 | 2 | 0 | — |
| Dados insuficientes · ao menos uma | 101 | 2 | 0 | — |
| Dados insuficientes · ambas | 19 | 1 | 0 | — |

| Dimensão | Grupo · baixo / medio / alto / dados_insuficientes | laya:latest | laya-interjato-v2 | laya-interjato-v3 | Regressão logística |
| --- | ---: | ---: | ---: | ---: | ---: |
| Early Churn | 34 cancelamentos | 0 / 0 / 9 / 25 | 32 / 1 / 1 / 0 | 34 / 0 / 0 / 0 | — |
| Early Churn | 100 controles | 0 / 0 / 27 / 73 | 97 / 2 / 0 / 1 | 100 / 0 / 0 / 0 | — |
| Revenue Churn | 34 cancelamentos | 12 / 2 / 14 / 6 | 31 / 2 / 0 / 1 | 34 / 0 / 0 / 0 | — |
| Revenue Churn | 100 controles | 31 / 0 / 53 / 16 | 97 / 2 / 0 / 1 | 100 / 0 / 0 / 0 | — |

## Sensibilidade aos limiares

Os cortes usam o score gravado na escala de 0 a 100. As regras de classe disparam quando pelo menos uma das duas dimensões atinge uma classe indicada. Um traço na precisão indica zero alertas.

Cada célula mostra VP / FP. Os valores completos do V3 estão no relatório dedicado. A escala de score e as classes das regras abaixo pertencem aos motores Laya.

| Regra | laya:latest | laya-interjato-v2 | laya-interjato-v3 | Regressão logística |
| --- | ---: | ---: | ---: | ---: |
| alto | 19 / 62 | 1 / 0 | 0 / 0 | — |
| medio ou alto | 20 / 62 | 3 / 3 | 0 / 0 | — |
| score_risco ≥ 20 | 30 / 85 | 3 / 4 | 0 / 0 | — |
| score_risco ≥ 30 | 30 / 85 | 3 / 3 | 0 / 0 | — |
| score_risco ≥ 40 | 15 / 44 | 3 / 2 | 0 / 0 | — |
| score_risco ≥ 50 | 0 / 0 | 1 / 1 | 0 / 0 | — |

O maior F1 entre as seis regras foi 0,00%. Houve empate entre alto, medio ou alto, score_risco ≥ 20, score_risco ≥ 30, score_risco ≥ 40, score_risco ≥ 50.

## Latência por cliente

| Medição | laya:latest | laya-interjato-v2 | laya-interjato-v3 | Regressão logística |
| --- | ---: | ---: | ---: | ---: |
| Média (ms) | 3.760,70 | 3.899,94 | 2.892,93 | 2,89 |
| p95 (ms) | 3.869,56 | 4.116,69 | 3.134,10 | 3,68 |

Os tempos do Laya incluem a chamada HTTP local com as duas perguntas, em rodadas distintas. A medição da regressão logística cronometrou predict_proba individual em memória, incluindo a transformação dos atributos já consolidados. A leitura das planilhas e o treino foram excluídos.

[Benchmark V3 e limiares detalhados](relatorio_laya_v3.md) · [Diagnóstico tabular](diagnostico_sinal_tabular.md) · [Resultados base](../../arquivo_ia/benchmarks/baseline/resultados.json) · [Resultados V2](../../arquivo_ia/benchmarks/v2/resultados_laya-interjato-v2.json) · [Resultados V3](../../arquivo_ia/benchmarks/v3/resultados_laya-interjato-v3.json)
