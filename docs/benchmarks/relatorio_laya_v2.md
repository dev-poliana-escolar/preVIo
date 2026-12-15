# Diagnóstico do Laya Interjato V2 para previsão de churn

**Ajustar apenas o limiar do score salvo não recupera a cobertura do modelo base.** O V2 atribuiu score zero a 97 dos 134 clientes, incluindo 25 dos 34 cancelamentos. Qualquer limiar positivo deixa esses 25 casos fora da fila. Para alcançar os 19 cancelamentos detectados pelo alerta original do modelo base, seria preciso incluir o zero e alertar todos os 134 clientes.

A análise usa o corte de **2 de março de 2026 às 12h**, no fuso de Fortaleza. Os mesmos 34 clientes com desativação total ou parcial posterior ao corte e os mesmos 100 controles entram nas duas dimensões. Em Early Churn, portanto, o recall abaixo mede a detecção desse alvo comum. [Amostra congelada](../../dados/benchmarks/amostra.json) · [Predições do V2](../../arquivo_ia/benchmarks/v2/resultados_laya-interjato-v2.json) · [Predições do modelo base](../../arquivo_ia/benchmarks/baseline/resultados.json)

## Classes atribuídas pelo V2

| Dimensão | Desfecho observado | baixo | medio | alto | dados_insuficientes |
|---|---|---:|---:|---:|---:|
| Early Churn | Cancelamento (34) | 32 | 1 | 1 | 0 |
| Early Churn | Controle (100) | 97 | 2 | 0 | 1 |
| Revenue Churn | Cancelamento (34) | 31 | 2 | 0 | 1 |
| Revenue Churn | Controle (100) | 97 | 2 | 0 | 1 |

O V2 eliminou os alertas de Early Churn em `alto` nos 128 clientes com mais de 90 dias de ativação (34 no modelo base). Os casos com `dados_insuficientes` em pelo menos uma dimensão caíram de 101 para 2. Ao mesmo tempo, a classe `baixo` passou a concentrar tanto os controles quanto os cancelamentos. [Comparativo por dimensão e latência](comparativo_laya_v2.md)

## Capacidade de ordenar clientes por risco

O cálculo usa o `score_risco` gravado, incluindo seus empates. Para as probabilidades, soma-se P(alto) e P(medio) em cada dimensão. O indicador combinado usa a maior das duas somas. A PR-AUC foi calculada pela regra trapezoidal e a AP representa a precisão média ponderada pelos incrementos de recall. A prevalência de cancelamentos nesta amostra é 25,37%.

| Indicador | ROC-AUC base | ROC-AUC V2 | PR-AUC base | PR-AUC V2 | AP base | AP V2 |
|---|---:|---:|---:|---:|---:|---:|
| Score salvo | 0,5226 | 0,5021 | 0,2657 | 0,3020 | 0,2771 | 0,3132 |
| P(alto) + P(medio) em Early | 0,5918 | 0,5691 | 0,2857 | 0,2812 | 0,3028 | 0,2987 |
| P(alto) + P(medio) em Revenue | 0,5032 | 0,5671 | 0,2804 | 0,3363 | 0,2906 | 0,3481 |
| Máximo das duas somas | 0,5656 | 0,5738 | 0,2832 | 0,3053 | 0,3011 | 0,3236 |

## Efeito do limiar no alerta combinado

Para alertas por classe, basta uma dimensão atingir a classe indicada. VP conta cancelamentos detectados e FP conta controles alertados. O impacto capturado soma a receita mensal associada às desativações detectadas. Na amostra, o impacto observado totalizou R$ 203.458,54.

| Modelo | Regra | VP | FP | Recall | Precisão | F1 | Taxa de FP | Impacto mensal capturado |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Base | alto | 19 | 62 | 55,88% | 23,46% | 33,04% | 62% | R$ 133.632,46 |
| Base | medio ou alto | 20 | 62 | 58,82% | 24,39% | 34,48% | 62% | R$ 135.031,02 |
| Base | Score ≥ 20 | 30 | 85 | 88,24% | 26,09% | 40,27% | 85% | R$ 191.240,59 |
| Base | Score ≥ 30 | 30 | 85 | 88,24% | 26,09% | 40,27% | 85% | R$ 191.240,59 |
| Base | Score ≥ 40 | 15 | 44 | 44,12% | 25,42% | 32,26% | 44% | R$ 116.823,24 |
| V2 | alto | 1 | 0 | 2,94% | 100,00% | 5,71% | 0% | R$ 8.102,15 |
| V2 | medio ou alto | 3 | 3 | 8,82% | 50,00% | 15,00% | 3% | R$ 11.681,50 |
| V2 | Score ≥ 10 | 4 | 5 | 11,76% | 44,44% | 18,60% | 5% | R$ 16.222,48 |
| V2 | Score ≥ 20 | 3 | 4 | 8,82% | 42,86% | 14,63% | 4% | R$ 11.681,50 |
| V2 | Score ≥ 30 | 3 | 3 | 8,82% | 50,00% | 15,00% | 3% | R$ 11.681,50 |
| V2 | Score ≥ 40 | 3 | 2 | 8,82% | 60,00% | 15,38% | 2% | R$ 11.681,50 |

## Decisão sobre o V3

Para uma fila de retenção que precise recuperar a cobertura do modelo base, os resultados justificam revisar o score e o treino antes de promover o V2. As probabilidades preservam algum sinal que o score salvo perde, sobretudo em Revenue Churn. Isso justifica avaliar essas probabilidades em uma validação temporal separada antes de decidir pelo retreino.

O excesso de previsões em `baixo` é observável. O papel dos dados sintéticos continua em aberto. Para testar essa hipótese em um V3, a comparação relevante é treinar com e sem os sintéticos, mantendo os exemplos históricos, a configuração de treino e a validação temporal iguais nas duas rodadas.
