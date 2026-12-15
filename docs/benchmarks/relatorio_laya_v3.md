# Benchmark oficial do Laya Interjato V3

**Decisão para o dashboard do Grupo Interjato: reprovar o V3 como origem dos alertas de retenção.** Os 134 clientes receberam baixo nas duas dimensões, inclusive os 34 que cancelaram. As seis regras solicitadas produziram filas vazias. Mesmo baixando o corte para 5,67, o V3 encontrou 15 cancelamentos em 60 alertas. Com orçamento semelhante, a regressão logística encontrou 20 em 61 e identificou R$ 36.774,43 a mais de impacto mensal. Ela é a referência mais forte desta amostra para validar em um novo corte temporal.

## Amostra e execução

Corte de 02/03/2026 às 12h (Fortaleza). Os mesmos 134 clientes incluem 34 com desativação total ou parcial posterior ao corte e 100 controles. As três avaliações usam esse desfecho comum. O recall de Early mede quantos desses 34 receberam alerta nessa dimensão. A validade da regra dos 90 dias é avaliada à parte. O impacto soma a perda mensal observada dos verdadeiros positivos, de R$ 203.458,54 disponíveis. Esse valor mede exposição identificada, sem estimar receita recuperada.

Inferência local em CPU com Ollama 0.40.22, modelo `laya-interjato-v3:latest`, contrato `churn-v2`. O teste inicial de /v1/systemone retornou HTTP 200 e as duas classificações. Uma chamada sequencial por cliente responde às duas perguntas. O score por dimensão usa 50 × P(medio) + 100 × P(alto). O score salvo é o máximo entre as dimensões com avaliação, arredondado a duas casas decimais, ou zero quando ambas são insuficientes. O motor preserva IDs, alvos e atributos congelados e reconstrói no corte os quatro indicadores adicionais do V3. Early trata desativação nos primeiros 90 dias. Revenue estima perda recorrente em 177 dias e usa 20% da receita como fronteira entre médio e alto. O alerta oficial usa a classe alto. Os arquivos locais de treino (569 linhas) e validação (257 linhas) têm sobreposição zero com os IDs congelados, incluindo origens de sintéticos.

Comando na raiz do projeto: `python -m arquivo_ia.scripts.benchmark_laya --model laya-interjato-v3`. SHA-256 da amostra: `f6561b8f0bee60ec5415168880665d096a75085764f005cc1f987692051aa9b6`. Digest do modelo: `be3f680feb05f6f5f2b1dc597f524565484be416268283e41786902e5048760d`.

## Desempenho com alerta alto

| Dimensão | VP | FP | FN | VN | Recall | Precisão | F1 | Taxa de FP | Impacto mensal (R$) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Early Churn | 0 | 0 | 34 | 100 | 0,00% | — | 0,00% | 0,00% | 0,00 |
| Revenue Churn | 0 | 0 | 34 | 100 | 0,00% | — | 0,00% | 0,00% | 0,00 |
| Combinado | 0 | 0 | 34 | 100 | 0,00% | — | 0,00% | 0,00% | 0,00 |

## Ordenação dos clientes

ROC-AUC mede a ordenação entre positivos e controles. PR-AUC usa integração trapezoidal da curva precisão–recall. A prevalência na amostra é 25,37%. O indicador combinado de probabilidades usa o máximo das duas somas por cliente.

| Indicador | ROC-AUC | PR-AUC |
| --- | ---: | ---: |
| Score combinado | 0,4718 | 0,2448 |
| P(alto) + P(medio) · Early | 0,5482 | 0,2638 |
| P(alto) + P(medio) · Revenue | 0,4726 | 0,2419 |
| Maior soma entre dimensões | 0,4726 | 0,2419 |

O score V3 tem 114 valores distintos. Receberam zero 0 dos 134 clientes, incluindo 0 dos 34 cancelamentos. No V2, esses totais eram 97 e 25. A ROC-AUC do score passou de 0,5021 para 0,4718.

## Distribuição das classes e regra de 90 dias

| Dimensão | Grupo | baixo | medio | alto | dados_insuficientes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Early Churn | 34 cancelamentos | 34 | 0 | 0 | 0 |
| Early Churn | 100 controles | 100 | 0 | 0 | 0 |
| Revenue Churn | 34 cancelamentos | 34 | 0 | 0 | 0 |
| Revenue Churn | 100 controles | 100 | 0 | 0 | 0 |

| Indicador | Clientes |
| --- | ---: |
| Early alto acima de 90 dias (de 128) | 0 |
| Dados insuficientes · Early | 0 |
| Dados insuficientes · Revenue | 0 |
| Dados insuficientes · ao menos uma | 0 |
| Dados insuficientes · ambas | 0 |

## Limiares para a fila do dashboard

Os cortes usam o score gravado na escala de 0 a 100. As regras de classe disparam quando pelo menos uma das duas dimensões atinge uma classe indicada. Um traço na precisão indica zero alertas.

| Regra combinada | VP | FP | FN | VN | Recall | Precisão | F1 | Taxa de FP | Impacto mensal (R$) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| alto | 0 | 0 | 34 | 100 | 0,00% | — | 0,00% | 0,00% | 0,00 |
| medio ou alto | 0 | 0 | 34 | 100 | 0,00% | — | 0,00% | 0,00% | 0,00 |
| score_risco ≥ 20 | 0 | 0 | 34 | 100 | 0,00% | — | 0,00% | 0,00% | 0,00 |
| score_risco ≥ 30 | 0 | 0 | 34 | 100 | 0,00% | — | 0,00% | 0,00% | 0,00 |
| score_risco ≥ 40 | 0 | 0 | 34 | 100 | 0,00% | — | 0,00% | 0,00% | 0,00 |
| score_risco ≥ 50 | 0 | 0 | 34 | 100 | 0,00% | — | 0,00% | 0,00% | 0,00 |

O maior F1 entre as seis regras foi 0,00%. Houve empate entre alto, medio ou alto, score_risco ≥ 20, score_risco ≥ 30, score_risco ≥ 40, score_risco ≥ 50.

| Corte exploratório | VP | FP | FN | VN | Recall | Precisão | F1 | Taxa de FP | Impacto mensal (R$) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Maior F1 observado · ≥ 3,56 | 34 | 96 | 0 | 4 | 100,00% | 26,15% | 41,46% | 96,00% | 203.458,54 |
| Até 61 alertas · ≥ 5,67 | 15 | 45 | 19 | 55 | 44,12% | 25,00% | 31,91% | 45,00% | 119.975,71 |

A primeira linha varre todos os scores distintos e, em empate de F1, escolhe menos FP. A segunda preenche a maior fila que cabe nos 61 alertas da regressão logística, mantendo empates de score juntos. São comparações retrospectivas. Escolher um corte nessa amostra exige validá-lo em outro período antes de adotá-lo no dashboard.

## Latência

A chamada local por cliente levou em média **2.892,93 ms** e teve **p95 de 3.134,10 ms**. A medição exclui a preparação das planilhas e a gravação dos resultados.

[Amostra](../../dados/benchmarks/amostra.json) · [Respostas individuais](../../arquivo_ia/benchmarks/v3/resultados_laya-interjato-v3.json) · [Métricas oficiais](../../arquivo_ia/benchmarks/v3/metricas_laya-interjato-v3.json) · [Comparação com os baselines](comparativo_laya_v3.md)
