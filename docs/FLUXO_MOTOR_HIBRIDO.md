# Das planilhas ao JSON de retenção

Na branch `feat/laya`, a regressão logística calcula o risco de churn. As regras locais ou o `laya:latest` escolhem o encaminhamento. A implementação atual termina no dicionário devolvido por `avaliar_cliente` e nos JSONs gravados pelo benchmark. A integração com Qwen, a aprovação e o uso do híbrido no dashboard são etapas futuras. [Guia de execução](MOTOR_HIBRIDO.md) · [Comparativo dos motores](benchmarks/COMPARATIVO_FINAL.md)

## Fluxo de dados

```mermaid
flowchart TD
  subgraph atual["Implementado no motor híbrido"]
    B["Bitrix24 em dados/<br/>bitrix_empresas.xlsx · bitrix_pontos.xlsx<br/>bitrix_chamados_suporte.xlsx · bitrix_cancelamentos.xlsx<br/>bitrix_faturamento.xlsx"]
    O["Omie em dados/<br/>omie_clientes.xlsx · omie_contas_receber.xlsx"]
    Z["Zabbix em dados/<br/>zabbix_eventos.xlsx"]
    F["conectores/fontes.py<br/>FonteArquivos._ler · carregar_tudo"]
    B --> F
    O --> F
    Z --> F
    F --> C["motor/features.py · consolidar_clientes<br/>cruzamentos e indicadores no corte"]
    F --> E["empresas() → empresa<br/>cadastro pelo mesmo cliente_id"]
    C --> I["linha · 20 entradas do pipeline<br/>e violacoes_sla_30d para o resumo"]
    A["dados/benchmarks/amostra.json"] -->|no benchmark fornece a linha congelada| I
    M["modelos/hibrido_logistica.joblib<br/>joblib.load"] --> R
    E --> R
    I --> R["avaliar_cliente · risco e explicação<br/>mediana e flags de ausência → padronização<br/>LogisticRegression com class_weight balanced"]
    R --> S["score_risco entre 0 e 100 · faixa_risco<br/>fatores e sinal_de_risco → motivos<br/>RESUMO e valores observados → indicadores_resumo"]
    S --> D{"faixa_risco"}
    D -->|"baixo · score menor que 30"| Bx["Monitoramento<br/>diretriz_proposta: null<br/>origem: logistica+monitoramento"]
    D -->|"medio · 30 até abaixo de 50<br/>alto · 50 ou mais"| H{"modo_acao"}
    H -->|regras · padrão| T["area_por_regras<br/>origem: logistica+regras"]
    H -->|laya · opcional| L["cliente_laya · laya:latest<br/>system_one → POST /v1/systemone"]
    L -->|resposta válida| U["Suporte, Comercial ou Financeiro<br/>origem: logistica+laya:latest"]
    L -->|fallback automático em falha ou offline| V["area_por_regras<br/>origem: logistica+regras_fallback"]
    T --> K["area_responsavel → ACOES e PROPOSTAS<br/>acao_sugerida e diretriz_proposta"]
    V --> K
    U --> K
    K --> J["Dicionário do cliente → JSON<br/>motor/benchmark_hibrido.py · main"]
    Bx --> J
  end
  subgraph futuro["Consumo previsto · integração futura"]
    P{"diretriz_proposta != null"}
    P -->|sim · medio ou alto| Q["Qwen redige o rascunho<br/>motivos · indicadores_resumo<br/>segmento · diretriz_proposta"]
    P -->|não · baixo| W["Acompanhamento de rotina"]
    Q --> Hm["Administrador revisa, edita e aprova"]
    Hm -->|após aprovação| N["Envio ao cliente"]
    Dash["Dashboard Flask · exibição do resultado do híbrido"]
  end
  J -.-> P
  J -.-> Dash
  style atual fill:#f2f7ff,stroke:#42668a
  style futuro fill:#fff8e8,stroke:#976f22,stroke-dasharray:5 4
```

## Como cada etapa produz a próxima

1. **Ler e identificar o cliente.** Em `conectores/fontes.py`, `Fonte.carregar_tudo()` reúne as sete tabelas produzidas por `FonteArquivos`. Os métodos `empresas()`, `pontos()`, `chamados()`, `cancelamentos()` e `faturamento()` leem os cinco arquivos Bitrix24. `titulos()` liga as duas planilhas Omie ao Bitrix por código de cliente e CNPJ. `eventos()` pareia abertura e recuperação do Zabbix e identifica o ponto por etiqueta. A leitura bruta passa por `_ler()`, que usa o Excel ou o cache local válido. [Leitores de planilhas](../conectores/fontes.py)
2. **Reconstruir o corte.** `consolidar_clientes(dados, data_corte)` gera uma linha por empresa. Limita as quedas ao período observável, considera em aberto chamados fechados após o corte e só usa títulos com emissão e registro conhecidos. O faturamento mensal exige correspondência por `cliente_id` e `numero_fiscal`. Os cancelamentos posteriores alimentam `alvo_*` para validação. O modelo seleciona suas entradas por `pipeline.feature_names_in_`, excluindo esses desfechos. [Consolidação temporal](../motor/features.py) · [Treino e seleção de colunas](../motor/treino_hibrido.py)
3. **Montar os argumentos.** Para uso direto, `linha` vem da base consolidada e `empresa` vem de `empresas()` para o mesmo ID. No benchmark, `main()` verifica o SHA-256 de `amostra.json`, usa as 134 linhas congeladas no corte de 02/03/2026 às 12h em Fortaleza e acrescenta `violacoes_sla_30d` da consolidação. O cadastro fornece `nome`, `segmento` e `area`. [Amostra](../dados/benchmarks/amostra.json) · [Montagem da entrada](../motor/benchmark_hibrido.py)
4. **Carregar e pontuar.** `main()` executa `joblib.load(MODELO)` uma vez antes do laço. Em `avaliar_cliente`, o pipeline aplica `SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True)`, `StandardScaler()` e `LogisticRegression(class_weight="balanced", max_iter=2000)`. O cálculo é `float(pipeline.predict_proba(entrada)[0, 1]) * 100`. A faixa usa o score antes de arredondar. Ele serve para priorização e requer calibração para representar frequência de cancelamento. [Pipeline salvo](../modelos/hibrido_logistica.joblib) · [Avaliação](../motor/hibrido_engine.py)
5. **Explicar.** `fatores()` multiplica valores transformados por coeficientes, soma a contribuição da flag de ausência ao respectivo atributo e ordena as contribuições positivas. `sinal_de_risco()` exige direção compatível, como redução de receita ou vigência terminando em até 30 dias. Com dois ou mais sinais elegíveis, saem até três motivos com valores observados. Na faixa baixa ou com menos de dois sinais, sai “Sem sinais críticos de risco no corte”. `indicadores_resumo` contém os seis indicadores fixos e os adicionais citados. [Fatores, rótulos e resumo](../motor/hibrido_engine.py)
6. **Escolher a ação.** O ramo baixo retorna `Monitoramento` e `ACAO_ROTINA`. Para médio e alto, `modo_acao="regras"` usa o primeiro motivo aplicável em `area_por_regras()`, com `Comercial` como última opção. Em `modo_acao="laya"`, `system_one` envia score, motivos e segmento ao Ollama. A escolha válida define a área. `ACOES` e `PROPOSTAS` fornecem os textos. `TypeSafeError`, `KeyError` ou `ValueError` acionam o retorno automático às regras. [Triagem e catálogo](../motor/hibrido_engine.py)
7. **Entregar o contrato.** `avaliar_cliente` retorna um dicionário por cliente. `main()` confere a igualdade de score, faixa, motivos e indicadores entre os modos e usa `_gravar` para escrever `resultados_regras.json` e `resultados_laya.json` com `metadados` e a lista `clientes`. Cada item dessa lista é o contrato descrito abaixo. `exemplos.json` contém uma lista direta de três itens. [Benchmark](../motor/benchmark_hibrido.py) · [Exemplos de JSON](benchmarks/hibrido/exemplos.json)
8. **Consumir após a integração.** O fluxo previsto filtra pela diretriz, passa os fatos ao Qwen e apresenta o rascunho ao administrador para revisão e aprovação antes do envio. Hoje a rota Flask `/` chama `gerar_analise_risco()` em `motor/preve_risco.py`. Exibir a saída de `avaliar_cliente` nessa rota é uma integração futura. [Rota Flask](../app.py) · [Cálculo atual do painel](../motor/preve_risco.py)

### Os 20 indicadores de entrada da regressão

| Grupo | Colunas em `pipeline.feature_names_in_` |
|---|---|
| Contrato e pontos | `dias_desde_ativacao`, `pontos_ativos`, `pontos_ativos_perdidos_30d`, `dias_ate_fim_vigencia` |
| Zabbix | `quedas_7d`, `quedas_30d`, `minutos_queda_7d`, `minutos_queda_30d`, `pontos_afetados_7d`, `pontos_afetados_30d` |
| Suporte | `chamados_abertos`, `chamados_semelhantes`, `violacoes_sla` |
| Faturamento | `receita_recorrente_atual`, `receita_recorrente_anterior`, `variacao_receita_rs`, `variacao_receita_pct`, `pontos_faturados_perdidos` |
| Contas a receber | `saldo_vencido`, `dias_atraso_max` |

## Tempos do ciclo

A rodada **online** do commit `6307930` contém 134 avaliações por modo, com 13 clientes de risco baixo e 121 médios ou altos. Os tempos individuais começam dentro de `avaliar_cliente`, com o cadastro, os indicadores e o pipeline em memória. O p95 é o percentil 95 das latências individuais. [Comparativo da rodada online](benchmarks/COMPARATIVO_FINAL.md)

| Etapa e unidade | Média ou tempo observado | p95 | Origem e escopo |
|---|---:|---:|---|
| Leitura e normalização de todas as fontes, por lote | 0,932 s com cache / 31,546 s sem cache | — | Medição local com `perf_counter`. Uma chamada a `FonteArquivos.carregar_tudo()` por configuração. Sem cache, `usar_cache=False` lê os oito XLSX. |
| Consolidação no corte, por lote de 1.000 cadastros | 0,213 s / 0,092 s | — | Medição local de `consolidar_clientes()` logo após cada leitura, na mesma ordem. As tabelas já estavam em memória. |
| Carga de `hibrido_logistica.joblib`, por lote | 2,23 ms / 0,80 ms | — | Duas chamadas observadas a `joblib.load` no mesmo processo, com dependências importadas. |
| Faixa baixa, por cliente | 2,80 ms | 4,05 ms | 13 itens com `origem="logistica+monitoramento"` no arquivo da rodada online por regras. Subconjunto da linha seguinte. |
| Modo `regras`, por cliente | **4,92 ms** | **6,79 ms** | Média e p95 registrados no benchmark online, incluindo os 13 casos baixos. |
| Modo `laya`, por cliente | **440,24 ms** | **552,28 ms** | Mesmo lote. Inclui 121 chamadas sequenciais a `laya:latest` e 13 casos baixos resolvidos localmente. |
| Gravação dos JSONs | Sem medição isolada | — | `_gravar` roda após a avaliação e a comparação entre modos. |
| Qwen, revisão, aprovação e envio | Sob demanda, sem medição | — | Etapas posteriores à saída do motor. O benchmark termina antes delas. |

**Como conferir as rodadas.** Para consultar as métricas online, use `git show 6307930:docs/benchmarks/hibrido/metricas.json`. Os tempos da faixa baixa vêm de `resultados_regras.json` no mesmo commit. Na cópia de trabalho inspecionada, os JSONs registram **outra execução**: regras com média de 5,71 ms e p95 de 6,67 ms, modo Laya com média de 7,44 ms e p95 de 7,90 ms. Nesta última, os 121 casos elegíveis caíram em `logistica+regras_fallback`. Para estimar inferência online, use a rodada em que o Laya respondeu. [Métricas da cópia de trabalho](benchmarks/hibrido/metricas.json)

| Lote sequencial | Avaliações por regras | Avaliações com Laya online | Subtotal com preparação local em cache, regras / Laya |
|---|---:|---:|---:|
| 134 clientes da amostra | 0,66 s | 58,99 s | ≈ 1,81 s / 60,14 s |
| 1.000 clientes | ≈ 4,92 s | ≈ 440,24 s (7 min 20 s) | ≈ 6,07 s / 441,39 s |

Para 134 clientes, as duas primeiras colunas somam as latências observadas. Para 1.000, multiplicam a média pela carteira, assumindo hardware, execução sequencial e proporção de risco semelhantes à amostra. A última coluna é uma estimativa que acrescenta uma preparação de cerca de 1,15 s por lote. Indexação, controle do laço, escrita em disco e consumo posterior ficam fora desse subtotal.

As regras permitem recalcular a carteira em segundos com os dados em cache. A chamada HTTP por caso elegível domina o tempo no modo Laya. Para o fluxo futuro, faz sentido executar a triagem Laya quando solicitada e acionar o Qwen apenas quando houver diretriz e demanda por um rascunho.

## Mapa do JSON para Qwen e administrador

| Campo | Leitura para consumo e revisão |
|---|---|
| `cliente_id` | Identifica a conta e permite cruzar o resultado com o cadastro. |
| `nome_cliente` | Identifica o destinatário para conferência do administrador. |
| `segmento` | `B2B` ou `B2G`. Orienta o tratamento do responsável pela conta ou do gestor do contrato público. |
| `area_atuacao` | Setor da empresa, vindo de `empresa["area"]`. Dá contexto ao revisor. |
| `score_risco` | Pontuação da regressão, de 0 a 100. Ordena a fila para revisão. |
| `faixa_risco` | `baixo`, `medio` ou `alto`. Situa a prioridade do caso. |
| `motivos` | Lista de explicações derivadas do modelo. Sustenta as afirmações do rascunho, inclusive quando o motor informa ausência de sinais críticos. |
| `indicadores_resumo` | Evidência numérica no corte. Os campos fixos são `quedas_30d`, `minutos_queda_30d`, `violacoes_sla_30d`, `chamados_repetidos`, `dias_atraso_maximo` e `saldo_vencido`. Um valor `null` significa dado indisponível. Zero é um valor observado. |
| `area_responsavel` | Destino interno da triagem: `Suporte`, `Comercial`, `Financeiro` ou `Monitoramento`. |
| `acao_sugerida` | Providência interna para a equipe. Ajuda o administrador a conferir o que precisa ser validado antes do contato. |
| `diretriz_proposta` | Abordagem do catálogo para orientar o texto do Qwen. `null` significa acompanhamento de rotina e encerra o fluxo antes da redação. |
| `origem` | Rastreia o encaminhamento: `logistica+monitoramento` para risco baixo, `logistica+regras` para regras, `logistica+laya:latest` para resposta válida e `logistica+regras_fallback` para recuperação de falha. Todos usam a mesma regressão. |
| `latencia_ms` | Tempo da avaliação individual em milissegundos. Serve à auditoria de desempenho. |

Para revisar um caso concreto, compare os valores em `motivos` e `indicadores_resumo` com a abordagem sugerida em `diretriz_proposta`. A diretriz orienta uma proposta sujeita à aprovação. [Três exemplos reais do benchmark](benchmarks/hibrido/exemplos.json) · [Dicionário dos campos e métricas](../dados/benchmarks/DICIONARIO.md)
