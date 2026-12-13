# Experimentos de previsão de churn do Grupo Interjato

Para interpretar siglas, campos e resultados individuais, consulte o [dicionário dos benchmarks](../../dados/benchmarks/DICIONARIO.md).

A [amostra congelada](../../dados/benchmarks/amostra.json) reúne 34 clientes com desativação e 100 controles, no corte de 02/03/2026 às 12h em Fortaleza. O impacto mensal observado soma R$ 203.458,54. SHA-256 da amostra: `f6561b8f0bee60ec5415168880665d096a75085764f005cc1f987692051aa9b6`.

| Experimento | VP / FP | Recall | Impacto mensal capturado | Evidência |
|---|---:|---:|---:|---|
| laya:latest | 19 / 62 | 55,88% | R$ 133.632,46 | [Benchmark base](../../arquivo_ia/benchmarks/baseline/RELATORIO.md) |
| laya-interjato-v2 | 1 / 0 | 2,94% | R$ 8.102,15 | [Comparativo](../../arquivo_ia/benchmarks/v2/COMPARATIVO.md) e [diagnóstico do score](../../arquivo_ia/benchmarks/v2/DIAGNOSTICO_V2.md) |
| laya-interjato-v3 | 0 / 0 | 0,00% | R$ 0,00 | [Benchmark V3](../../arquivo_ia/benchmarks/v3/RELATORIO_V3.md) e [comparativo V3](../../arquivo_ia/benchmarks/v3/COMPARATIVO_V3.md) |
| Regressão logística | 20 / 41 | 58,82% | R$ 156.750,14 | [Diagnóstico do sinal tabular](../../arquivo_ia/benchmarks/diagnostico_sinal/RELATORIO.md) |

O alerta Laya exige alto em pelo menos uma dimensão. O modelo base alertou 62 dos 100 controles. O V2 concentrou 97 scores em zero. O V3 atribuiu baixo nas duas dimensões a todos os 134 clientes. Com probabilidade de corte 0,50, a regressão logística encontrou mais cancelamentos e menos falsos positivos que o Laya base. Sua PR-AUC foi 0,4250, ante 0,2448 do V3.

A arquitetura híbrida usa a regressão para ordenar clientes e explicar os fatores do score. A triagem por regras ou Laya escolhe uma ação interna a partir desses fatos. A qualidade das ações e dos futuros rascunhos do Qwen requer avaliação própria. A amostra é enriquecida e já orientou decisões de desenvolvimento.

O [comparativo final do motor híbrido](COMPARATIVO_FINAL.md) reúne as métricas, os tempos de triagem e os [três exemplos de saída para o Qwen](hibrido/exemplos.json).
