# Experimentos anteriores de IA

Os testes de previsão de churn com Laya base, V2 e V3 estão preservados nesta pasta. O [guia do motor híbrido](../docs/MOTOR_HIBRIDO.md) descreve a execução atual. O [índice de benchmarks](../docs/benchmarks/README.md) reúne os relatórios de cada rodada.

| Pasta | Conteúdo |
| --- | --- |
| `motor/` | Motores Laya, benchmark, geradores de datasets e diagnóstico comparativo dos modelos tabulares. Execute os scripts como módulos a partir da raiz do repositório, por exemplo, `python -m arquivo_ia.motor.benchmark_laya --help`. |
| `modelos/` | Modelfiles V2 e V3 e seus pesos GGUF locais. |
| `notebooks/` | Notebooks de treino e exportação no Colab. |
| `dados_treino/` e `dados_treino_v3/` | Arquivos JSONL locais de treino e validação. |
| `benchmarks/` | Relatórios, métricas e resultados dos experimentos anteriores. |
| `interjato-churn/` | Protótipo de integração local com Laya. |

Os pesos GGUF e os datasets JSONL são ignorados pelo Git. A amostra usada tanto nos testes históricos quanto no benchmark atual está em [dados/benchmarks/amostra.json](../dados/benchmarks/amostra.json).
