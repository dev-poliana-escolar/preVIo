# Comparativo final dos motores de retenção

O híbrido detectou 20 das 34 desativações e identificou R$ 156.750,14 de impacto mensal observado. Frente ao Laya base, isso significa um acerto adicional, 21 falsos positivos a menos e R$ 23.117,68 a mais de exposição identificada. O score foi idêntico cliente a cliente nos dois modos de triagem.

| Modelo / triagem | VP | FP | FN | VN | Recall | Precisão | F1 | Taxa de FP | Impacto mensal (R$) | ROC-AUC | PR-AUC | Latência média (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| laya:latest | 19 | 62 | 15 | 38 | 55,88% | 23,46% | 33,04% | 62,00% | 133.632,46 | 0,5226 | 0,2657 | 3.760,70 |
| laya-interjato-v2 | 1 | 0 | 33 | 100 | 2,94% | 100,00% | 5,71% | 0,00% | 8.102,15 | 0,5021 | 0,3020 | 3.899,94 |
| laya-interjato-v3 | 0 | 0 | 34 | 100 | 0,00% | — | 0,00% | 0,00% | 0,00 | 0,4718 | 0,2448 | 2.892,93 |
| Híbrido · regras | 20 | 41 | 14 | 59 | 58,82% | 32,79% | 42,11% | 41,00% | 156.750,14 | 0,5944 | 0,4250 | 4,92 |
| Híbrido · laya | 20 | 41 | 14 | 59 | 58,82% | 32,79% | 42,11% | 41,00% | 156.750,14 | 0,5944 | 0,4250 | 440,24 |

## Como ler a comparação

A [amostra congelada](../../dados/benchmarks/amostra.json) mantém os 134 clientes de 02/03/2026 às 12h, em Fortaleza. Há 34 desativações parciais ou totais e 100 controles. O alerta Laya é a classe alto em qualquer dimensão. No híbrido, a regressão estima risco de desativação em 177 dias e alerta em score ≥ 50. O impacto soma a perda mensal observada nos verdadeiros positivos. A receita efetivamente retida após um contato exigiria medição posterior.

A ROC-AUC usa o score numérico e a PR-AUC usa integração trapezoidal. Precisão indefinida indica fila vazia. As latências Laya vêm das rodadas originais. As latências híbridas cobrem a avaliação individual completa em CPU, a partir dos indicadores e cadastro em memória. O modo Laya inclui a chamada HTTP sequencial a /v1/systemone. Treino, leitura de planilhas e gravação dos resultados ficam fora da medição.

## Triagem e contrato para o Qwen

Os 13 clientes de risco baixo seguiram para Monitoramento nos dois modos. O Laya respondeu às 121 chamadas para casos médios ou altos, com zero fallbacks. As duas triagens concordaram sobre a área em 38 desses 121 casos. A amostra possui rótulos de desativação. Avaliar a adequação da equipe escolhida ou da abordagem requer revisão humana.

O pipeline usa 20 atributos originais, imputação por mediana, flags de ausência, padronização e regressão logística com pesos balanceados. Os cortes históricos de 28/02/2025 e 30/08/2025 produziram 1.531 exemplos de 811 clientes. Os 134 IDs de teste foram excluídos dos dois cortes. A faixa alta começa em 50 e a média em 30. O limite de 30 é uma convenção de apresentação. Com pesos balanceados, o score de 0 a 100 serve para priorização e requer calibração antes de ser interpretado como frequência esperada de cancelamento.

Os motivos são até três atributos com contribuição positiva no modelo e direção de risco no corte. O motor soma ao termo padronizado do atributo a contribuição da sua flag de ausência e ordena os sinais elegíveis antes de selecionar os três primeiros. São elegíveis incidentes, atrasos, perdas e violações observados acima de zero, variação negativa de receita e fim de vigência entre zero e 30 dias após o corte. Com menos de dois sinais elegíveis, ou para a faixa baixa, a saída informa “Sem sinais críticos de risco no corte”. Os seis indicadores fixos e os atributos extras citados nos motivos trazem valores do corte. Um valor nulo representa dado indisponível. O total histórico de violações de SLA e as violações nos últimos 30 dias são campos distintos.

Nos casos de risco baixo, a área é Monitoramento e a diretriz é nula. O consumidor deve gerar rascunhos de retenção somente para as faixas média e alta, sujeitos à aprovação do administrador. Nessas duas faixas, o modo regras direciona o atendimento pelo primeiro motivo aplicável e adapta a ação ao segmento. O Laya recebe somente score, segmento e motivos e escolhe um par de área e diretriz de um catálogo fechado. O campo origem identifica regras, Laya ou fallback. Para o Qwen, os motivos e os indicadores sustentam as afirmações factuais. A diretriz expressa uma proposta sujeita à aprovação do administrador. O payload atende à elaboração de rascunhos, e a entrega ao cliente depende dessa aprovação.

## Exemplos e reprodução

[Três payloads completos de clientes da amostra](hibrido/exemplos.json) cobrem o maior score (regras), o score médio mais próximo de 40 (Laya) e o menor score (regras). [Resultados por regras](hibrido/resultados_regras.json) · [Resultados com Laya](hibrido/resultados_laya.json) · [Métricas e hashes](hibrido/metricas.json) · [Diagnóstico tabular](../../arquivo_ia/benchmarks/diagnostico_sinal/RELATORIO.md).

Na raiz do projeto, com as dependências de requirements.txt instaladas e laya:latest no Ollama local, execute:

```sh
python -m motor.hibrido_engine
python -m motor.benchmark_hibrido
```

O primeiro comando treina e grava o [pipeline](../../modelos/hibrido_logistica.joblib). O segundo carrega esse arquivo e mede os dois modos na mesma amostra. Para uso pelo consumidor Python, carregue o pipeline com joblib.load e invoque motor.hibrido_engine.avaliar_cliente com a linha consolidada, o cadastro correspondente de empresas(), o pipeline e o modo de ação.
