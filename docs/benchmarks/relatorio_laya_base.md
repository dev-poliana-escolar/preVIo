# Benchmark do Laya base para previsão de churn

O Laya base sinalizou **19 das 34 desativações** na amostra, com **55,88% de recall**, **23,46% de precisão** e **62 falsos positivos**. Os alertas corretos cobriram **R$ 133.632,46** dos **R$ 203.458,54** de impacto mensal observado. A rodada mede o modelo disponível no Ollama antes de qualquer ajuste com dados do preVIo.

## Como o benchmark foi executado

- **Corte em 02/03/2026 às 12h**, no fuso de Fortaleza. Os indicadores de entrada usam dados disponíveis até o corte. Os alvos vêm das desativações efetivas posteriores registradas nas planilhas.
- **Amostra congelada de 134 clientes**, com todos os 34 casos de desativação pós-corte e 100 controles sorteados com a seed `20260302`. Cada controle tinha pelo menos um ponto ativo no corte e nenhuma desativação posterior observada na extração.
- **Modelo `laya:latest` no Ollama 0.40.22**, com o contrato `churn-v1`. As duas perguntas de risco foram enviadas na mesma chamada local por cliente. Indicadores ausentes chegaram ao modelo como `unknown/missing`.
- **Regra de alerta pela classe `alto`** em cada dimensão. O alerta combinado dispara quando pelo menos uma dimensão retorna `alto`. As demais classes não disparam alerta na dimensão. As métricas usam as decisões do modelo tal como foram retornadas.

As três avaliações usam o mesmo alvo binário, uma desativação total ou parcial posterior ao corte. Esta rodada mede a capacidade de sinalizar essas desativações. O alvo específico de Early Churn exigiria cruzar a data efetiva de desativação com a idade do contrato no momento do evento. A precisão também depende da proporção de cancelamentos na amostra, de **25,37%**. Para estimar a precisão em operação, é preciso medir o desempenho em uma carteira com sua prevalência natural e um prazo de observação definido.

## Resultados

A latência média por cliente foi de **3.760,70 ms**, com **p95 de 3.869,56 ms**, para uma chamada local com as duas perguntas, executada de forma sequencial.

| Alerta | VP | FP | FN | VN | Recall | Precisão | F1 | Taxa de FP | Impacto mensal capturado |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Early Churn | 9 | 27 | 25 | 73 | 26,47% | 25,00% | 25,71% | 27,00% | R$ 70.055,46 |
| Revenue Churn | 14 | 53 | 20 | 47 | 41,18% | 20,90% | 27,72% | 53,00% | R$ 99.988,01 |
| Combinado | 19 | 62 | 15 | 38 | 55,88% | 23,46% | 33,04% | 62,00% | R$ 133.632,46 |

VP e FP são os alertas em clientes com e sem desativação observada, respectivamente. FN e VN são as mesmas duas contagens entre clientes sem alerta. O recall mede a fração dos cancelamentos detectados. A precisão mede a fração dos alertas que corresponderam a cancelamentos observados. O F1 combina precisão e recall. A taxa de falsos positivos usa os controles como denominador.

O impacto mensal capturado soma os valores mensais registrados para os clientes alertados que de fato tiveram desativação. O alerta combinado cobriu **65,68%** do impacto observado e deixou **R$ 69.826,08** fora dos alertas.

| Tipo de desativação | Casos observados | Capturados pelo combinado | Recall | Impacto observado | Impacto capturado |
|---|---:|---:|---:|---:|---:|
| Total | 19 | 11 | 57,89% | R$ 158.704,11 | R$ 107.543,90 |
| Parcial | 15 | 8 | 53,33% | R$ 44.754,43 | R$ 26.088,56 |

| Dimensão | `baixo` | `medio` | `alto` | `dados_insuficientes` |
|---|---:|---:|---:|---:|
| Early Churn | 0 | 0 | 36 | 98 |
| Revenue Churn | 43 | 2 | 67 | 22 |

Ao menos uma dimensão retornou `dados_insuficientes` para **101 clientes**. Ambas retornaram essa classe para **19 clientes**, dos quais **4** tiveram desativação posterior.

## Pontos fracos observados

- **O modelo não aplicou a regra dos 90 dias de Early Churn.** O contrato orienta a classe `baixo` depois de 90 dias de ativação. Entre os 128 clientes acima desse limite, o modelo retornou `alto` para 34 e `dados_insuficientes` para 94. Somente seis clientes da amostra estavam nos primeiros 90 dias, o que limita a avaliação justamente no grupo de interesse.
- **O alerta combinado amplia a cobertura e aumenta a fila de revisão.** Ele recuperou cinco desativações a mais que Revenue Churn isolado, enquanto os falsos positivos passaram de 53 para 62. No total, 81 clientes gerariam alerta para 19 desativações observadas.
- **A classe de dados insuficientes foi usada com frequência.** A concentração em Early Churn inclui clientes com idade de ativação conhecida. A distribuição de classes, sozinha, é insuficiente para atribuir as abstenções à falta real de dados.
- **A avaliação cobre um único corte e o futuro disponível na extração.** O prazo entre o corte e o fim da observação pode afetar tanto a composição da amostra quanto a comparação com outras rodadas. O impacto capturado mede receita mensal associada a casos alertados. O resultado financeiro de uma intervenção exigiria outra avaliação.

## O que melhorar no treinamento e na avaliação

1. **Definir os alvos de cada pergunta.** Para Early Churn, marcar desativações efetivas dentro dos primeiros 90 dias de contrato e avaliar clientes elegíveis no corte. Para Revenue Churn, distinguir perda parcial e total de receita recorrente dentro de um horizonte fixo. Manter o atraso como indicador de risco e a perda efetiva como resultado medido.
2. **Treinar com casos próximos aos limites e com controles difíceis.** Incluir clientes próximos de 90 dias, com dados faltantes, com quedas de serviço seguidas de recuperação e com atrasos pagos sem perda de receita. Usar exemplos rotulados de forma consistente para ensinar a diferença entre risco baixo e dados insuficientes. Avaliar também uma regra determinística para a idade de ativação, já que o limite pode ser aplicado diretamente em código.
3. **Usar vários cortes históricos com separação temporal.** Gerar os exemplos com os dados que existiam em cada corte e usar apenas períodos cujo horizonte de observação já terminou para rotular controles. Usar um conjunto de validação separado para escolher critérios e limiares. Reservar esta amostra congelada como teste de comparação e manter um segundo teste posterior, com prevalência natural, para estimar o volume de alertas na carteira.
4. **Comparar o modelo treinado com regras simples e medir o custo dos alertas.** Reexecutar a comparação com o mesmo conjunto e a regra original de alerta. Em avaliação adicional, escolher um limiar no conjunto de validação e medir recall, precisão, falsos positivos e impacto mensal capturado para a capacidade disponível de revisão. Acompanhar também a abstenção por dimensão, o respeito à regra dos 90 dias e a latência p95.

## Reprodução e arquivos

Na raiz do projeto, com as dependências instaladas e o Ollama local disponível, execute:

```bash
python -m arquivo_ia.scripts.benchmark_laya
```

- [amostra.json](../../dados/benchmarks/amostra.json) contém a amostra congelada, os indicadores no corte e os alvos observados.
- [resultados.json](../../arquivo_ia/benchmarks/baseline/resultados.json) contém as respostas, probabilidades e latências por cliente, além dos hashes da amostra e do motor e do digest do modelo.
- [metricas.json](../../arquivo_ia/benchmarks/baseline/metricas.json) contém os indicadores agregados. Com o checkpoint compatível, o script reutiliza as 134 respostas gravadas.
