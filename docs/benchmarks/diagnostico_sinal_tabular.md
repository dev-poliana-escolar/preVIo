# Sinal histórico de churn antes do V3

Quedas e duração em 30 dias foram os indicadores individuais que mais distinguiram os grupos. A regressão logística treinada em 1.531 exemplos de 811 clientes históricos detectou 20 das 34 desativações com 41 falsos positivos. Na mesma amostra, o V2 detectou uma com zero falsos positivos usando a classe alto. A comparação inclui diferenças de modelo e de regra de alerta.

## Dados e método

Teste congelado em 02/03/2026 ao meio-dia, com 34 clientes que tiveram desativação total ou parcial e 100 controles ativos. O horizonte de 177 dias termina em 26/08/2026 e reproduz os 134 rótulos. Os cortes históricos usam a mesma duração, clientes com pontos ativos e eventos efetivos no intervalo (corte, fim]. Os 134 IDs do teste são excluídos de todos os cortes históricos. Um cliente histórico pode contribuir uma linha em cada corte.

| Corte | Fim do horizonte | Clientes no corte | Positivos |
| --- | --- | --- | --- |
| 2025-02-28 | 2025-08-24 | 749 | 35 |
| 2025-08-30 | 2026-02-23 | 782 | 35 |

## Perfil na amostra congelada

Média e mediana consideram os valores observados. Cobertura é a fração de clientes com valor disponível. A ordenação considera o módulo de (2 × ROC-AUC univariada − 1) nos valores observados, multiplicado pelas coberturas dos dois grupos. Isso mede separação ordinal e dá peso zero aos pares com valor ausente. Sinal positivo indica valores geralmente maiores nos cancelamentos. As cinco primeiras linhas são o top 5 descritivo.

| Feature | Mediana canc. | Média canc. | Cobertura canc. | Mediana ctrl. | Média ctrl. | Cobertura ctrl. | Efeito |
| --- | --- | --- | --- | --- | --- | --- | --- |
| quedas_30d | 4,50 | 5,91 | 100,0% | 2,00 | 4,30 | 98,0% | 0,2300 |
| minutos_queda_30d | 134,85 | 246,85 | 100,0% | 72,97 | 186,09 | 98,0% | 0,2206 |
| violacoes_sla | 3,00 | 4,69 | 94,1% | 3,00 | 3,67 | 98,0% | 0,1415 |
| quedas_7d | 1,00 | 1,53 | 100,0% | 1,00 | 1,05 | 98,0% | 0,1406 |
| minutos_queda_7d | 19,24 | 54,68 | 100,0% | 5,01 | 48,56 | 98,0% | 0,1150 |
| pontos_afetados_30d | 2,00 | 3,09 | 100,0% | 2,00 | 2,43 | 98,0% | 0,1050 |
| pontos_afetados_7d | 1,00 | 1,26 | 100,0% | 1,00 | 0,96 | 98,0% | 0,1003 |
| chamados_abertos | 0,00 | 0,09 | 94,1% | 0,00 | 0,00 | 98,0% | 0,0865 |
| dias_desde_ativacao | 1092,00 | 1150,35 | 100,0% | 1149,00 | 1238,85 | 100,0% | -0,0862 |
| dias_ate_fim_vigencia | 44,50 | 158,24 | 100,0% | 71,00 | 72,29 | 99,0% | 0,0712 |
| receita_recorrente_anterior | 7910,32 | 12511,37 | 94,1% | 7068,32 | 10472,07 | 98,0% | 0,0712 |
| chamados_semelhantes | 0,50 | 0,88 | 94,1% | 0,00 | 0,72 | 98,0% | 0,0647 |
| dias_atraso_max | 0,00 | 11,38 | 100,0% | 0,00 | 2,73 | 99,0% | 0,0612 |
| receita_recorrente_atual | 7318,94 | 12203,00 | 100,0% | 6973,62 | 10479,83 | 99,0% | 0,0535 |
| saldo_vencido | 0,00 | 4133,94 | 100,0% | 0,00 | 2920,77 | 99,0% | 0,0335 |
| pontos_ativos | 3,00 | 4,71 | 100,0% | 2,50 | 4,13 | 100,0% | 0,0268 |
| variacao_receita_rs | 0,00 | 198,62 | 94,1% | 0,00 | 88,18 | 98,0% | 0,0212 |
| variacao_receita_pct | 0,00 | 0,91 | 94,1% | 0,00 | 0,62 | 98,0% | 0,0194 |
| pontos_ativos_perdidos_30d | 0,00 | 0,00 | 100,0% | 0,00 | 0,00 | 100,0% | 0,0000 |
| pontos_faturados_perdidos | 0,00 | 0,00 | 94,1% | 0,00 | 0,00 | 98,0% | 0,0000 |

## Baselines tabulares

Os modelos usam todas as 20 features, sem seleção pelo top 5. Medianas de imputação, indicadores de ausência e padronização são ajustados no histórico. Regressão logística e floresta (300 árvores, mínimo de 5 linhas por folha) usam pesos balanceados por classe. O alerta dispara em probabilidade ≥ 0,5. PR-AUC usa integração trapezoidal. A prevalência neste teste é 25,37%.

| Modelo | ROC-AUC | PR-AUC | Recall | Precisão | F1 | VP / alertas |
| --- | --- | --- | --- | --- | --- | --- |
| Logística | 0,594 | 0,425 | 58,8% | 32,8% | 42,1% | 20 / 61 |
| Floresta | 0,572 | 0,317 | 17,6% | 54,5% | 26,7% | 6 / 11 |

Importância por permutação no teste. O valor é a queda média de ROC-AUC em dez embaralhamentos da coluna original, incluindo sua ausência. Features correlacionadas podem dividir a importância.

| Modelo | Principais quedas médias de ROC-AUC |
| --- | --- |
| Logística | quedas_7d (0,049), pontos_ativos (0,046), dias_atraso_max (0,043), pontos_afetados_7d (0,029), minutos_queda_30d (0,016) |
| Floresta | minutos_queda_30d (0,062), dias_atraso_max (0,060), saldo_vencido (0,023) |

Com 34 positivos, um único teste enriquecido e dois modelos simples, estes resultados estimam o sinal acessível a esses modelos. O teto atingível e a precisão na carteira completa continuam incertos.

## Plano para o V3

1. **State.** O state já contém quedas e minutos em 7 e 30 dias. Explicitar frequência por ponto ativo e a mudança da taxa diária nos últimos 7 dias em relação aos 23 anteriores. Acrescentar violações de SLA nos últimos 30 dias para distinguir piora recente do acumulado. Representar ausência e denominador zero como desconhecidos. Manter dias de atraso e saldo vencido no state financeiro, registrando separadamente se existe título conhecido. Preservar receita para estimar impacto. Nesta amostra, as duas contagens de pontos perdidos valem zero sempre que observadas.

2. **Planilhas.** Testar a severidade registrada na abertura do evento Zabbix (severity), com contagens de incidentes graves em 7 e 30 dias. Avaliar também o SLA contratado por ponto (SLA (Em minutos), Bitrix), se for possível reconstruir sua vigência no corte. São candidatos ainda sem ganho incremental medido.

3. **Exemplos.** Usar primeiro clientes históricos reais e desativações efetivas em horizonte fixo. Para Early, rotular a desativação até o 90º dia de ativação; para Revenue, usar perda recorrente observada e congelar a regra de magnitude antes do treino. Incluir controles com muitas quedas que permaneceram ativos e positivos com pouca evidência operacional. Reservar clientes e cortes posteriores para validação com horizonte completo. Comparar treino apenas real com treino real mais sintéticos nas mesmas partições. Os quatro rótulos precisam de critérios explícitos e suporte medido por pergunta. Ausência de dados, risco médio e desfecho observado são conceitos distintos.

4. **Checkpoint no Colab.** Em validar, agrupar logits por pergunta e mapear o argmax para o nome da opção na ordem usada em cada registro. Calcular F1 macro sobre baixo, medio, alto e dados_insuficientes com lista fixa e zero_division=0 para cada pergunta. Salvar os pesos que maximizam a média dos dois Macro-F1 em validação real. Registrar suporte e F1 por classe, val_loss como desempate e recall combinado contra desativações. Se faltar uma classe na validação, explicitar a lacuna e ampliar os cortes antes de confiar na seleção. Restaurar e exportar a época escolhida por esse critério. Como a amostra de março já orientou hipóteses, reservar também um teste temporal novo para a decisão final.

Reprodução na raiz do projeto com `python -m arquivo_ia.scripts.diagnostico_sinal`. As saídas CSV ficam em [`arquivo_ia/benchmarks/diagnostico_sinal/`](../../arquivo_ia/benchmarks/diagnostico_sinal/). Os estimadores tabulares são usados somente em memória.
