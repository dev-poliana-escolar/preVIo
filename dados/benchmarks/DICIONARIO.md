# Dicionário dos benchmarks de churn

**Churn** é a perda de um cliente ou de parte dos serviços que ele contratou. Neste benchmark, a unidade é **um cliente**. Uma empresa com vários pontos de serviço conta uma vez, inclusive quando desativa apenas parte deles. Para ler qualquer resultado, responda a duas perguntas: o motor teria dado um alerta na data de corte? Houve desativação depois?

## 1. O que é um falso positivo?

Imagine a equipe de retenção recebendo a fila do motor híbrido. Cada cliente ocupa exatamente uma célula desta tabela. As contagens são da rodada oficial.

| Decisão do motor no corte | Houve desativação depois | Cliente de controle, sem desativação observada | Total |
|---|---:|---:|---:|
| Gerou alerta | **20 VP** · verdadeiros positivos, casos detectados | **41 FP** · falsos positivos, contatos sugeridos para clientes que permaneceram ativos no período | 61 |
| Ficou fora do alerta | **14 FN** · falsos negativos, casos que passaram sem alerta | **59 VN** · verdadeiros negativos, controles que ficaram fora da fila | 73 |
| Total | 34 | 100 | 134 |

Um **falso positivo** pode ter sofrido quedas ou ter saldo vencido. O que torna o alerta falso para esta avaliação é o desfecho observado. Um **falso negativo** pode até ter recebido risco médio. No híbrido, somente a faixa alta conta como alerta oficial. [Métricas da rodada](../../docs/benchmarks/hibrido/metricas.json)

## 2. Como ler as métricas

| Nome no relatório ou no JSON | Pergunta que responde | Exemplo do híbrido |
|---|---|---|
| Recall ou sensibilidade · `recall` | Dos clientes que desativaram, quantos foram detectados? | VP / (VP + FN) = 20/34 = **58,82%**. |
| Precisão · `precisao` | Dos clientes chamados para a fila, quantos desativaram? | VP / (VP + FP) = 20/61 = **32,79%**. |
| Taxa de falsos positivos · `taxa_falsos_positivos` | Dos controles, quantos receberam alerta? | FP / (FP + VN) = 41/100 = **41%**. Se a pergunta for “qual parcela da fila era de controles?”, o denominador muda para 61: 41/61 = **67,21%**. |
| F1 · `f1` | Qual o equilíbrio entre precisão e recall neste limiar? | 2 × VP / (2 × VP + FP + FN) = **42,11%**. |
| ROC-AUC · `roc_auc` | Ao escolher um cliente que desativou e um controle, com que frequência o primeiro recebe score maior? | **0,5944**, contando empate como meio acerto. 0,5 corresponde à ordenação aleatória em média e 1 à ordenação perfeita. |
| PR-AUC · `pr_auc` | Como a precisão varia à medida que o limiar muda e o motor recupera mais casos? | **0,4250** é a área sob a curva precisão–recall, calculada por trapézios. A proporção de positivos desta amostra é **0,2537**, referência para interpretar a curva. |
| AP · precisão média | Que precisão o ranking entrega a cada aumento de recall? | O diagnóstico do V2 também mostra AP. O cálculo pondera a precisão pelos incrementos de recall e pode produzir valor diferente da PR-AUC trapezoidal. |
| Impacto mensal capturado · `impacto_mensal_capturado_brl` | Quanto da perda mensal observada estava nos clientes detectados? | **R$ 156.750,14** dos **R$ 203.458,54** observados. Receita efetivamente recuperada depende de medir o resultado de uma intervenção. |
| Latência · `latencia_ms`, `media`, `p95` | Quanto tempo levou a avaliação individual? | A unidade é milissegundo (1.000 ms = 1 s). O p95 é o tempo até o qual se completaram aproximadamente 95% das avaliações. O modo Laya inclui o tempo da chamada local quando ela ocorre. |

No JSON, `0.588235` representa uma fração e corresponde a aproximadamente 58,82% de recall. A ROC-AUC e a PR-AUC avaliam o **ranking** ao longo de vários limiares. VP, FP, FN, VN, precisão, recall, F1 e impacto capturado dependem do **limiar escolhido**. Se o motor não emitir nenhum alerta, a precisão fica indefinida (0/0), registrada como `null` no JSON e “—” no relatório. Isso aconteceu com o V3. [Comparativo dos motores](../../docs/benchmarks/COMPARATIVO_FINAL.md)

## 3. Corte, amostra e nomes dos arquivos

- **Data de corte** é o instante em que se simula a previsão: **2 de março de 2026 às 12h, em Fortaleza**. Os indicadores descrevem o que era observável até esse momento. Os campos com prefixo `alvo_` descrevem o que aconteceu depois e servem para conferir a previsão.
- **Amostra congelada** significa que as rodadas comparam os mesmos 134 IDs. Há 34 clientes com desativação efetiva total ou parcial e 100 controles com ponto ativo no corte. Essa seleção enriquece a amostra com casos positivos. Os 25,37% de positivos descrevem o teste e não estimam a taxa de churn da carteira.
- **Horizonte** é o período futuro usado para observar o desfecho. No diagnóstico tabular, os 177 dias após o corte reproduzem os 34 casos. **Janela** é o período passado de um indicador, como os últimos 7 ou 30 dias de quedas. Os cortes históricos usados no treino do híbrido excluem os 134 IDs do teste.
- **Versão do modelo e versão do contrato** identificam coisas diferentes. Baseline e V2 usam o contrato de entrada e perguntas `churn-v1`. O modelo V3 usa `churn-v2`. A tag `laya:latest` identifica o Laya base nesta rodada; para identificar exatamente a versão executada, consulte `modelo_digest`. Campos `*_sha256` são impressões digitais dos arquivos ou dados usados.

| Onde procurar | O que se encontra |
|---|---|
| [baseline/amostra.json](../../docs/benchmarks/baseline/amostra.json) | Lista `clientes` com o ID, os indicadores congelados e os alvos. Use `cliente_id` para cruzar com todos os resultados. |
| [baseline](../../docs/benchmarks/baseline/RELATORIO.md), [v2](../../docs/benchmarks/v2/COMPARATIVO.md), [v3](../../docs/benchmarks/v3/RELATORIO_V3.md) | `resultados*.json` contém as respostas individuais do Laya, indexadas pela representação textual do ID. `metricas*.json` agrega a rodada por dimensão e regra combinada. |
| [diagnostico_sinal](../../docs/benchmarks/diagnostico_sinal/RELATORIO.md) | Em `cortes.csv`, cada linha é um corte histórico. Em `perfil.csv`, cada linha é uma variável (`feature`), e `cobertura` é a fração do grupo com valor disponível. `importancia.csv` mede a queda média de ROC-AUC ao embaralhar uma variável. `metricas.csv` compara regressão logística e floresta aleatória. |
| [hibrido](../../docs/benchmarks/hibrido/exemplos.json) | Em `resultados_regras.json` e `resultados_laya.json`, `clientes` é uma lista. Cada item descreve o risco e o encaminhamento de uma empresa. Os dois arquivos cobrem a mesma população: somá-los duplicaria os clientes. |

## 4. Nomes dos campos e unidades

Bitrix fornece cadastro, pontos, chamados e faturamento. Zabbix fornece os eventos de indisponibilidade. Omie fornece títulos, pagamentos e atrasos. Um **ponto** é uma unidade de serviço do cliente. Um **chamado** é um registro de atendimento. Um **SLA** é o acordo de nível de serviço, usado aqui para verificar o prazo de atendimento.

| Campo ou família | Como interpretar |
|---|---|
| `cliente_id`, `nome_cliente`, `segmento`, `area_atuacao` | Chave do cliente e dados de cadastro. B2B indica relação com empresa e B2G, com órgão público. `area_atuacao` é o setor do cliente, como Educação. |
| `alvo_cancelamento_total`, `alvo_cancelamento_parcial`, `alvo_valor_mensal_impactado` | Os dois primeiros são booleanos. Basta um ser `true` para o cliente ser positivo no benchmark. O terceiro guarda o impacto mensal observado em reais. |
| `quedas_7d`, `quedas_30d`, `minutos_queda_*`, `pontos_afetados_*` | Contagem de eventos, soma de minutos de indisponibilidade e quantidade de pontos distintos afetados na janela. Um ponto pode passar por várias quedas. As janelas de 7 e 30 dias se sobrepõem. |
| `quedas_por_ponto_ativo_30d`, `tendencia_quedas_7d_vs_23d`, `severidade_media_zabbix_30d` | Atributos adicionais do V3. Medem quedas em 30 dias por ponto ativo, diferença entre a taxa diária de aberturas dos últimos 7 dias e a dos 23 anteriores, e severidade média registrada na abertura dos eventos recentes. |
| `chamados_abertos`, `chamados_semelhantes` / `chamados_repetidos` | Chamados ainda abertos no corte e quantidade de chamados identificados como repetidos até o corte. `chamados_repetidos` é o nome exibido no resumo híbrido para `chamados_semelhantes`. |
| `violacoes_sla`, `violacoes_sla_30d` | O primeiro acumula violações observadas até o corte. O segundo considera prazos de SLA nos últimos 30 dias. O cliente 7980 tem **3** históricas e **0** na janela recente. |
| `dias_desde_ativacao`, `dias_ate_fim_vigencia`, `pontos_ativos` | Idade desde a ativação mais antiga observada, dias até o final da vigência e quantidade de pontos ativos no corte. Dias negativos até o fim indicam que a data registrada já passou. |
| `receita_recorrente_atual`, `receita_recorrente_anterior`, `variacao_receita_rs`, `variacao_receita_pct` | Receita recorrente nos dois meses fechados de referência e mudança do anterior para o atual. `_rs` indica reais e `_pct` indica percentual: −10 em `_pct` significa queda de 10%. |
| `pontos_ativos_perdidos_30d`, `pontos_faturados_perdidos` | Pontos desativados na janela de 30 dias e redução da quantidade de pontos faturados entre os dois meses. Medem eventos operacionais e variação de faturamento, respectivamente. |
| `saldo_vencido`, `dias_atraso_max` / `dias_atraso_maximo` | Saldo de títulos vencidos em reais e maior atraso em dias no corte. O resumo usa `dias_atraso_maximo`. O saldo é uma dívida observada, enquanto o impacto mensal mede perda recorrente associada à desativação. |

**Zero, ausência e abstenção têm leituras diferentes.** `0` em `quedas_30d` registra zero quedas na janela observada. `null` indica valor indisponível. O contrato V3 representa indicadores ausentes como `unknown/missing`. Já `dados_insuficientes` é uma **classe de resposta do Laya** para uma dimensão. No cliente 2197, os seis indicadores do resumo são nulos. A faixa baixa orienta acompanhamento de rotina e esses nulos continuam indisponíveis para o texto de uma mensagem. [Exemplos de saída](../../docs/benchmarks/hibrido/exemplos.json)

## 5. Como cada motor transforma dados em alerta

**Laya.** `early_churn_risk` avalia desativação precoce, nos primeiros 90 dias desde a ativação. `revenue_churn_risk` avalia risco de perda de receita recorrente. As classes são `baixo`, `medio`, `alto` e `dados_insuficientes`. O alerta combinado dispara com `alto` em qualquer dimensão e conta o cliente uma vez. Para comparar rodadas, o benchmark usa os mesmos 34 desfechos nas duas dimensões. O recall de Early, portanto, mede quantos desses 34 receberam alerta Early. A auditoria dos 128 clientes já acima de 90 dias é uma verificação separada.

**Classe e score.** `probabilidades` contém os pesos de cada classe previstos pelo Laya. Nos relatórios, `P(alto) + P(medio)` soma as duas probabilidades da dimensão. O V3 calcula seu `score_risco` com pesos distintos para médio e alto. Por isso, todos os 134 clientes puderam receber a classe baixa mesmo com 114 scores distintos. [Relatório V3](../../docs/benchmarks/v3/RELATORIO_V3.md)

**Híbrido.** A regressão logística produz um `score_risco` de 0 a 100 para priorização. Um score 80 requer calibração para ser interpretado como 80% de chance de cancelamento. As faixas são `baixo` para score < 30, `medio` para 30 ≤ score < 50 e `alto` para score ≥ 50. Os modos `regras` e `laya` alteram a triagem posterior ao score. Um cliente médio pode receber proposta de abordagem e continuar fora do alerta usado para calcular VP e FP.

**Motivo e ação.** `indicadores_resumo` contém os valores observados. `motivos` seleciona até três sinais com contribuição positiva no modelo e direção de risco de negócio. Com menos de dois sinais elegíveis ou faixa baixa, aparece “Sem sinais críticos de risco no corte”. `area_responsavel` é quem cuida do caso internamente. `acao_sugerida` orienta a equipe. `diretriz_proposta` orienta um futuro rascunho para aprovação humana. Na faixa baixa, a área é Monitoramento e a diretriz é nula. `origem` informa se houve regras, decisão Laya, retorno às regras por falha (`fallback`) ou monitoramento direto.

## 6. Exemplo completo de leitura

Para o cliente **1982**, cruze o mesmo `cliente_id` no resultado híbrido e na amostra. O score **96,96** gerou alerta alto. Na amostra, `alvo_cancelamento_total` é `true`: o cliente soma **1 VP**. O saldo vencido era **R$ 3.305,80**, mas o valor que entra no impacto mensal capturado é **R$ 826,45**, registrado em `alvo_valor_mensal_impactado`. Assim, um arquivo explica por que o cliente entrou na fila e o outro permite avaliar o que a fila teria identificado. [Saída individual](../../docs/benchmarks/hibrido/exemplos.json) · [Desfecho observado](../../docs/benchmarks/baseline/amostra.json)
