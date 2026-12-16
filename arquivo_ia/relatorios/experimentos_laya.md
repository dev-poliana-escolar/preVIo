# Experimentos com Laya

Resultados históricos, método e comandos para as rodadas base, V2 e V3. Para decidir entre abordagens, consulte o [comparativo do laboratório](../decisoes_e_benchmarks_ia.md).

Navegação: [Laya base](#laya-base) · [V2: comparação com o Laya base](#v2-comparativo) · [V2: diagnóstico das classes e do score](#v2-diagnostico) · [V3: execução e resultados](#v3-relatorio) · [V3: comparação com as rodadas anteriores](#v3-comparativo) · [Protótipo local Interjato](#prototipo-local)

<a id="laya-base"></a>

## Laya base

O Laya base sinalizou **19 das 34 desativações** na amostra, com **55,88% de recall**, **23,46% de precisão** e **62 falsos positivos**. Os alertas corretos cobriram **R$ 133.632,46** dos **R$ 203.458,54** de impacto mensal observado. A rodada mede o modelo disponível no Ollama antes de qualquer ajuste com dados do preVIo.

### Como o benchmark foi executado

- **Corte em 02/03/2026 às 12h**, no fuso de Fortaleza. Os indicadores de entrada usam dados disponíveis até o corte. Os alvos vêm das desativações efetivas posteriores registradas nas planilhas.
- **Amostra congelada de 134 clientes**, com todos os 34 casos de desativação pós-corte e 100 controles sorteados com a seed `20260302`. Cada controle tinha pelo menos um ponto ativo no corte e nenhuma desativação posterior observada na extração.
- **Modelo `laya:latest` no Ollama 0.40.22**, com o contrato `churn-v1`. As duas perguntas de risco foram enviadas na mesma chamada local por cliente. Indicadores ausentes chegaram ao modelo como `unknown/missing`.
- **Regra de alerta pela classe `alto`** em cada dimensão. O alerta combinado dispara quando pelo menos uma dimensão retorna `alto`. As demais classes não disparam alerta na dimensão. As métricas usam as decisões do modelo tal como foram retornadas.

As três avaliações usam o mesmo alvo binário, uma desativação total ou parcial posterior ao corte. Esta rodada mede a capacidade de sinalizar essas desativações. O alvo específico de Early Churn exigiria cruzar a data efetiva de desativação com a idade do contrato no momento do evento. A precisão também depende da proporção de cancelamentos na amostra, de **25,37%**. Para estimar a precisão em operação, é preciso medir o desempenho em uma carteira com sua prevalência natural e um prazo de observação definido.

### Resultados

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

### Pontos fracos observados

- **O modelo não aplicou a regra dos 90 dias de Early Churn.** O contrato orienta a classe `baixo` depois de 90 dias de ativação. Entre os 128 clientes acima desse limite, o modelo retornou `alto` para 34 e `dados_insuficientes` para 94. Somente seis clientes da amostra estavam nos primeiros 90 dias, o que limita a avaliação justamente no grupo de interesse.
- **O alerta combinado amplia a cobertura e aumenta a fila de revisão.** Ele recuperou cinco desativações a mais que Revenue Churn isolado, enquanto os falsos positivos passaram de 53 para 62. No total, 81 clientes gerariam alerta para 19 desativações observadas.
- **A classe de dados insuficientes foi usada com frequência.** A concentração em Early Churn inclui clientes com idade de ativação conhecida. A distribuição de classes, sozinha, é insuficiente para atribuir as abstenções à falta real de dados.
- **A avaliação cobre um único corte e o futuro disponível na extração.** O prazo entre o corte e o fim da observação pode afetar tanto a composição da amostra quanto a comparação com outras rodadas. O impacto capturado mede receita mensal associada a casos alertados. O resultado financeiro de uma intervenção exigiria outra avaliação.

### O que melhorar no treinamento e na avaliação

1. **Definir os alvos de cada pergunta.** Para Early Churn, marcar desativações efetivas dentro dos primeiros 90 dias de contrato e avaliar clientes elegíveis no corte. Para Revenue Churn, distinguir perda parcial e total de receita recorrente dentro de um horizonte fixo. Manter o atraso como indicador de risco e a perda efetiva como resultado medido.
2. **Treinar com casos próximos aos limites e com controles difíceis.** Incluir clientes próximos de 90 dias, com dados faltantes, com quedas de serviço seguidas de recuperação e com atrasos pagos sem perda de receita. Usar exemplos rotulados de forma consistente para ensinar a diferença entre risco baixo e dados insuficientes. Avaliar também uma regra determinística para a idade de ativação, já que o limite pode ser aplicado diretamente em código.
3. **Usar vários cortes históricos com separação temporal.** Gerar os exemplos com os dados que existiam em cada corte e usar apenas períodos cujo horizonte de observação já terminou para rotular controles. Usar um conjunto de validação separado para escolher critérios e limiares. Reservar esta amostra congelada como teste de comparação e manter um segundo teste posterior, com prevalência natural, para estimar o volume de alertas na carteira.
4. **Comparar o modelo treinado com regras simples e medir o custo dos alertas.** Reexecutar a comparação com o mesmo conjunto e a regra original de alerta. Em avaliação adicional, escolher um limiar no conjunto de validação e medir recall, precisão, falsos positivos e impacto mensal capturado para a capacidade disponível de revisão. Acompanhar também a abstenção por dimensão, o respeito à regra dos 90 dias e a latência p95.

### Reprodução e arquivos

Na raiz do projeto, com as dependências instaladas e o Ollama local disponível, execute:

```bash
python -m arquivo_ia.scripts.benchmark_laya
```

- [amostra.json](../../dados/benchmarks/amostra.json) contém a amostra congelada, os indicadores no corte e os alvos observados.
- [resultados.json](../benchmarks/baseline/resultados.json) contém as respostas, probabilidades e latências por cliente, além dos hashes da amostra e do motor e do digest do modelo.
- [metricas.json](../benchmarks/baseline/metricas.json) contém os indicadores agregados. Com o checkpoint compatível, o script reutiliza as 134 respostas gravadas.

<a id="v2-comparativo"></a>

## V2: comparação com o Laya base

Os dois modelos foram avaliados nos mesmos 134 clientes da amostra congelada de 2 de março de 2026 às 12h (Fortaleza), com 34 desativações e 100 controles. O contrato é `churn-v1` e o alerta dispara com a classe `alto`. No combinado, basta uma dimensão em `alto`.

O V2 emitiu um único alerta combinado e acertou uma das 34 desativações, com zero falsos positivos. O baseline detectou 19 desativações, com 62 falsos positivos. O V2 também zerou os alertas de Early Churn acima de 90 dias, e as respostas de dados insuficientes em ao menos uma dimensão caíram de 101 para 2 clientes.

### Desempenho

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

### Regra de 90 dias, dados insuficientes e latência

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

### Reprodução

```bash
python -m arquivo_ia.scripts.benchmark_laya --model laya-interjato-v2
```

Os checkpoints registram o mesmo SHA-256 da amostra (`f6561b8f0bee60ec5415168880665d096a75085764f005cc1f987692051aa9b6`) e contêm respostas para os mesmos 134 clientes. [Amostra](../../dados/benchmarks/amostra.json), [respostas do baseline](../benchmarks/baseline/resultados.json), [métricas do baseline](../benchmarks/baseline/metricas.json), [respostas do V2](../benchmarks/v2/resultados_laya-interjato-v2.json), [métricas do V2](../benchmarks/v2/metricas_laya-interjato-v2.json).

<a id="v2-diagnostico"></a>

## V2: diagnóstico das classes e do score

**Ajustar apenas o limiar do score salvo não recupera a cobertura do modelo base.** O V2 atribuiu score zero a 97 dos 134 clientes, incluindo 25 dos 34 cancelamentos. Qualquer limiar positivo deixa esses 25 casos fora da fila. Para alcançar os 19 cancelamentos detectados pelo alerta original do modelo base, seria preciso incluir o zero e alertar todos os 134 clientes.

A análise usa o corte de **2 de março de 2026 às 12h**, no fuso de Fortaleza. Os mesmos 34 clientes com desativação total ou parcial posterior ao corte e os mesmos 100 controles entram nas duas dimensões. Em Early Churn, portanto, o recall abaixo mede a detecção desse alvo comum. [Amostra congelada](../../dados/benchmarks/amostra.json) · [Predições do V2](../benchmarks/v2/resultados_laya-interjato-v2.json) · [Predições do modelo base](../benchmarks/baseline/resultados.json)

### Classes atribuídas pelo V2

| Dimensão | Desfecho observado | baixo | medio | alto | dados_insuficientes |
|---|---|---:|---:|---:|---:|
| Early Churn | Cancelamento (34) | 32 | 1 | 1 | 0 |
| Early Churn | Controle (100) | 97 | 2 | 0 | 1 |
| Revenue Churn | Cancelamento (34) | 31 | 2 | 0 | 1 |
| Revenue Churn | Controle (100) | 97 | 2 | 0 | 1 |

O V2 eliminou os alertas de Early Churn em `alto` nos 128 clientes com mais de 90 dias de ativação (34 no modelo base). Os casos com `dados_insuficientes` em pelo menos uma dimensão caíram de 101 para 2. Ao mesmo tempo, a classe `baixo` passou a concentrar tanto os controles quanto os cancelamentos. [Comparativo por dimensão e latência](#v2-comparativo)

### Capacidade de ordenar clientes por risco

O cálculo usa o `score_risco` gravado, incluindo seus empates. Para as probabilidades, soma-se P(alto) e P(medio) em cada dimensão. O indicador combinado usa a maior das duas somas. A PR-AUC foi calculada pela regra trapezoidal e a AP representa a precisão média ponderada pelos incrementos de recall. A prevalência de cancelamentos nesta amostra é 25,37%.

| Indicador | ROC-AUC base | ROC-AUC V2 | PR-AUC base | PR-AUC V2 | AP base | AP V2 |
|---|---:|---:|---:|---:|---:|---:|
| Score salvo | 0,5226 | 0,5021 | 0,2657 | 0,3020 | 0,2771 | 0,3132 |
| P(alto) + P(medio) em Early | 0,5918 | 0,5691 | 0,2857 | 0,2812 | 0,3028 | 0,2987 |
| P(alto) + P(medio) em Revenue | 0,5032 | 0,5671 | 0,2804 | 0,3363 | 0,2906 | 0,3481 |
| Máximo das duas somas | 0,5656 | 0,5738 | 0,2832 | 0,3053 | 0,3011 | 0,3236 |

### Efeito do limiar no alerta combinado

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

### Decisão sobre o V3

Para uma fila de retenção que precise recuperar a cobertura do modelo base, os resultados justificam revisar o score e o treino antes de promover o V2. As probabilidades preservam algum sinal que o score salvo perde, sobretudo em Revenue Churn. Isso justifica avaliar essas probabilidades em uma validação temporal separada antes de decidir pelo retreino.

O excesso de previsões em `baixo` é observável. O papel dos dados sintéticos continua em aberto. Para testar essa hipótese em um V3, a comparação relevante é treinar com e sem os sintéticos, mantendo os exemplos históricos, a configuração de treino e a validação temporal iguais nas duas rodadas.

<a id="v3-relatorio"></a>

## V3: execução e resultados

**Decisão para o dashboard do Grupo Interjato: reprovar o V3 como origem dos alertas de retenção.** Os 134 clientes receberam baixo nas duas dimensões, inclusive os 34 que cancelaram. As seis regras solicitadas produziram filas vazias. Mesmo baixando o corte para 5,67, o V3 encontrou 15 cancelamentos em 60 alertas. Com orçamento semelhante, a regressão logística encontrou 20 em 61 e identificou R$ 36.774,43 a mais de impacto mensal. Ela é a referência mais forte desta amostra para validar em um novo corte temporal.

### Amostra e execução

Corte de 02/03/2026 às 12h (Fortaleza). Os mesmos 134 clientes incluem 34 com desativação total ou parcial posterior ao corte e 100 controles. As três avaliações usam esse desfecho comum. O recall de Early mede quantos desses 34 receberam alerta nessa dimensão. A validade da regra dos 90 dias é avaliada à parte. O impacto soma a perda mensal observada dos verdadeiros positivos, de R$ 203.458,54 disponíveis. Esse valor mede exposição identificada, sem estimar receita recuperada.

Inferência local em CPU com Ollama 0.40.22, modelo `laya-interjato-v3:latest`, contrato `churn-v2`. O teste inicial de /v1/systemone retornou HTTP 200 e as duas classificações. Uma chamada sequencial por cliente responde às duas perguntas. O score por dimensão usa 50 × P(medio) + 100 × P(alto). O score salvo é o máximo entre as dimensões com avaliação, arredondado a duas casas decimais, ou zero quando ambas são insuficientes. O motor preserva IDs, alvos e atributos congelados e reconstrói no corte os quatro indicadores adicionais do V3. Early trata desativação nos primeiros 90 dias. Revenue estima perda recorrente em 177 dias e usa 20% da receita como fronteira entre médio e alto. O alerta oficial usa a classe alto. Os arquivos locais de treino (569 linhas) e validação (257 linhas) têm sobreposição zero com os IDs congelados, incluindo origens de sintéticos.

Comando na raiz do projeto: `python -m arquivo_ia.scripts.benchmark_laya --model laya-interjato-v3`. SHA-256 da amostra: `f6561b8f0bee60ec5415168880665d096a75085764f005cc1f987692051aa9b6`. Digest do modelo: `be3f680feb05f6f5f2b1dc597f524565484be416268283e41786902e5048760d`.

### Desempenho com alerta alto

| Dimensão | VP | FP | FN | VN | Recall | Precisão | F1 | Taxa de FP | Impacto mensal (R$) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Early Churn | 0 | 0 | 34 | 100 | 0,00% | — | 0,00% | 0,00% | 0,00 |
| Revenue Churn | 0 | 0 | 34 | 100 | 0,00% | — | 0,00% | 0,00% | 0,00 |
| Combinado | 0 | 0 | 34 | 100 | 0,00% | — | 0,00% | 0,00% | 0,00 |

### Ordenação dos clientes

ROC-AUC mede a ordenação entre positivos e controles. PR-AUC usa integração trapezoidal da curva precisão–recall. A prevalência na amostra é 25,37%. O indicador combinado de probabilidades usa o máximo das duas somas por cliente.

| Indicador | ROC-AUC | PR-AUC |
| --- | ---: | ---: |
| Score combinado | 0,4718 | 0,2448 |
| P(alto) + P(medio) · Early | 0,5482 | 0,2638 |
| P(alto) + P(medio) · Revenue | 0,4726 | 0,2419 |
| Maior soma entre dimensões | 0,4726 | 0,2419 |

O score V3 tem 114 valores distintos. Receberam zero 0 dos 134 clientes, incluindo 0 dos 34 cancelamentos. No V2, esses totais eram 97 e 25. A ROC-AUC do score passou de 0,5021 para 0,4718.

### Distribuição das classes e regra de 90 dias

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

### Limiares para a fila do dashboard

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

### Latência

A chamada local por cliente levou em média **2.892,93 ms** e teve **p95 de 3.134,10 ms**. A medição exclui a preparação das planilhas e a gravação dos resultados.

[Amostra](../../dados/benchmarks/amostra.json) · [Respostas individuais](../benchmarks/v3/resultados_laya-interjato-v3.json) · [Métricas oficiais](../benchmarks/v3/metricas_laya-interjato-v3.json) · [Comparação com os baselines](#v3-comparativo)

<a id="v3-comparativo"></a>

## V3: comparação com as rodadas anteriores

**Decisão para o dashboard do Grupo Interjato: reprovar o V3 como origem dos alertas de retenção.** Os 134 clientes receberam baixo nas duas dimensões, inclusive os 34 que cancelaram. As seis regras solicitadas produziram filas vazias. Mesmo baixando o corte para 5,67, o V3 encontrou 15 cancelamentos em 60 alertas. Com orçamento semelhante, a regressão logística encontrou 20 em 61 e identificou R$ 36.774,43 a mais de impacto mensal. Ela é a referência mais forte desta amostra para validar em um novo corte temporal.

Corte de 02/03/2026 às 12h (Fortaleza). Os mesmos 134 clientes incluem 34 com desativação total ou parcial posterior ao corte e 100 controles. As três avaliações usam esse desfecho comum. O recall de Early mede quantos desses 34 receberam alerta nessa dimensão. A validade da regra dos 90 dias é avaliada à parte. O impacto soma a perda mensal observada dos verdadeiros positivos, de R$ 203.458,54 disponíveis. Esse valor mede exposição identificada, sem estimar receita recuperada.

Base e V2 usam churn-v1. O V3 usa churn-v2 e quatro indicadores adicionais. O comparativo mede o efeito conjunto de contrato, atributos e modelo. A regressão logística produz uma probabilidade binária de desativação. Usa 20 atributos, pesos balanceados, imputação e padronização ajustadas em 1.531 exemplos históricos de 811 clientes, com os 134 IDs de teste excluídos. O alerta tabular usa probabilidade ≥ 0,50. Seus totais e AUCs reproduziram o diagnóstico original.

### Alertas oficiais por dimensão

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

### Poder de ranqueamento

ROC-AUC mede a ordenação entre positivos e controles. PR-AUC usa integração trapezoidal da curva precisão–recall. A prevalência na amostra é 25,37%. O indicador combinado de probabilidades usa o máximo das duas somas por cliente.

| Indicador (ROC-AUC / PR-AUC) | laya:latest | laya-interjato-v2 | laya-interjato-v3 | Regressão logística |
| --- | ---: | ---: | ---: | ---: |
| Score combinado¹ | 0,5226 / 0,2657 | 0,5021 / 0,3020 | 0,4718 / 0,2448 | 0,5944 / 0,4250 |
| P(alto) + P(medio) · Early | 0,5918 / 0,2857 | 0,5691 / 0,2812 | 0,5482 / 0,2638 | — |
| P(alto) + P(medio) · Revenue | 0,5032 / 0,2804 | 0,5671 / 0,3363 | 0,4726 / 0,2419 | — |
| Maior soma entre dimensões | 0,5656 / 0,2832 | 0,5738 / 0,3053 | 0,4726 / 0,2419 | — |

¹ Score de risco salvo nos modelos Laya e probabilidade de desativação na regressão logística.

O score V3 tem 114 valores distintos. Receberam zero 0 dos 134 clientes, incluindo 0 dos 34 cancelamentos. No V2, esses totais eram 97 e 25. A ROC-AUC do score passou de 0,5021 para 0,4718.

### Regras e distribuição das quatro classes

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

### Sensibilidade aos limiares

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

### Latência por cliente

| Medição | laya:latest | laya-interjato-v2 | laya-interjato-v3 | Regressão logística |
| --- | ---: | ---: | ---: | ---: |
| Média (ms) | 3.760,70 | 3.899,94 | 2.892,93 | 2,89 |
| p95 (ms) | 3.869,56 | 4.116,69 | 3.134,10 | 3,68 |

Os tempos do Laya incluem a chamada HTTP local com as duas perguntas, em rodadas distintas. A medição da regressão logística cronometrou predict_proba individual em memória, incluindo a transformação dos atributos já consolidados. A leitura das planilhas e o treino foram excluídos.

[Benchmark V3 e limiares detalhados](#v3-relatorio) · [Diagnóstico tabular](diagnostico_sinal_tabular.md) · [Resultados base](../benchmarks/baseline/resultados.json) · [Resultados V2](../benchmarks/v2/resultados_laya-interjato-v2.json) · [Resultados V3](../benchmarks/v3/resultados_laya-interjato-v3.json)

<a id="prototipo-local"></a>

## Protótipo local Interjato

Instale Ollama 0.40 ou superior no Linux:

```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama --version
```

Se `curl http://localhost:11434/api/version` não responder, inicie `ollama serve`
em outro terminal e deixe-o aberto. Para uma instalação manual em
`~/.local/ollama`, adicione o binário ao `PATH` antes dos comandos abaixo:

```bash
export PATH="$HOME/.local/ollama/bin:$PATH"
```

O Laya está no catálogo oficial do Ollama; não precisa de GGUF ou Modelfile.

Execute da raiz do repositório, com o ambiente Python do [guia do laboratório](../README.md) ativo.

```bash
ollama pull laya
curl http://localhost:11434/api/version
python -m pip install -r arquivo_ia/interjato-churn/requirements.txt
cp -n arquivo_ia/interjato-churn/.env.example arquivo_ia/interjato-churn/.env
python arquivo_ia/interjato-churn/src/test_laya.py
```

`TYPESAFE_API_KEY=ollama` é um valor fictício aceito pelo servidor local.
O `.env` local fica fora do Git. O teste usa somente um caso inventado e faz
uma chamada a `/v1/systemone`. Laya é treinado para inglês; este exemplo
mantém a descrição e os critérios em inglês, com rótulos em português.
