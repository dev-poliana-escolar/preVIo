# Comparativo de churn do Laya base e do Laya retreinado

Os dois modelos foram avaliados nos mesmos 134 clientes da amostra congelada de 2 de março de 2026 às 12h (Fortaleza), com 34 desativações e 100 controles. O contrato é `churn-v1` e o alerta dispara com a classe `alto`. No combinado, basta uma dimensão em `alto`.

O V2 emitiu um único alerta combinado e acertou uma das 34 desativações, com zero falsos positivos. O baseline detectou 19 desativações, com 62 falsos positivos. O V2 também zerou os alertas de Early Churn acima de 90 dias, e as respostas de dados insuficientes em ao menos uma dimensão caíram de 101 para 2 clientes.

## Desempenho

| Dimensão | Métrica | `laya:latest` | `laya-interjato-v2` |
| --- | --- | ---: | ---: |
| Early Churn | Recall | 26,47% | 2,94% |
| Early Churn | Precisão | 25,00% | 100,00% |
| Early Churn | F1 | 25,71% | 5,71% |
| Early Churn | Taxa de FP | 27,00% | 0,00% |
| Early Churn | Impacto mensal capturado | R$ 70.055,46 | R$ 8.102,15 |
| Revenue Churn | Recall | 41,18% | 0,00% |
| Revenue Churn | Precisão | 20,90% | — |
| Revenue Churn | F1 | 27,72% | 0,00% |
| Revenue Churn | Taxa de FP | 53,00% | 0,00% |
| Revenue Churn | Impacto mensal capturado | R$ 99.988,01 | R$ 0,00 |
| Combinado | Recall | 55,88% | 2,94% |
| Combinado | Precisão | 23,46% | 100,00% |
| Combinado | F1 | 33,04% | 5,71% |
| Combinado | Taxa de FP | 62,00% | 0,00% |
| Combinado | Impacto mensal capturado | R$ 133.632,46 | R$ 8.102,15 |

As três dimensões usam como alvo a desativação total ou parcial após o corte, para manter a comparação com o baseline. A verificação da regra de Early Churn conta separadamente os alertas `alto` nos 128 clientes com mais de 90 dias desde a ativação. A precisão de 100% no V2 corresponde a um único acerto em um único alerta. Em Revenue Churn, a precisão fica indefinida porque o V2 não emitiu alertas.

## Regra de 90 dias, dados insuficientes e latência

| Indicador | `laya:latest` | `laya-interjato-v2` |
| --- | ---: | ---: |
| Early Churn em `alto` acima de 90 dias | 34/128 | 0/128 |
| `dados_insuficientes` · Ao menos uma dimensão | 101 | 2 |
| `dados_insuficientes` · Early Churn | 98 | 1 |
| `dados_insuficientes` · Revenue Churn | 22 | 2 |
| `dados_insuficientes` · Ambas as dimensões | 19 | 1 |
| Latência média (ms) | 3.760,70 | 3.899,94 |
| Latência p95 (ms) | 3.869,56 | 4.116,69 |

A latência mede uma chamada local sequencial por cliente com as duas perguntas. O V2 rodou em CPU no Ollama 0.40.22. Os tempos comparam as duas rodadas registradas e incluem as condições de execução de cada rodada.

## Reprodução

```bash
python -m arquivo_ia.scripts.benchmark_laya --model laya-interjato-v2
```

Os checkpoints registram o mesmo SHA-256 da amostra (`f6561b8f0bee60ec5415168880665d096a75085764f005cc1f987692051aa9b6`) e contêm respostas para os mesmos 134 clientes. [Amostra](../../dados/benchmarks/amostra.json), [respostas do baseline](../../arquivo_ia/benchmarks/baseline/resultados.json), [métricas do baseline](../../arquivo_ia/benchmarks/baseline/metricas.json), [respostas do V2](../../arquivo_ia/benchmarks/v2/resultados_laya-interjato-v2.json), [métricas do V2](../../arquivo_ia/benchmarks/v2/metricas_laya-interjato-v2.json).
