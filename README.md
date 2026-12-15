# preVIo

Motor híbrido de retenção com API e painel Flask. A regressão logística prioriza clientes por risco, e regras locais ou Laya sugerem o encaminhamento. O Docker sobe só a aplicação. O Ollama do host reutiliza os modelos instalados e evita baixar uma imagem extra de cerca de 3 GB.

## Como rodar

1. **Pré-requisitos:** Docker com Compose. Para usar modelos, instale e inicie o Ollama no host. `ollama pull laya:latest` é opcional e só serve à triagem Laya. Para gerar rascunhos com Qwen, execute `ollama pull qwen2.5:1.5b`.
2. **Escolha o modo:** `docker compose up --build` para regras ou `MODO_ACAO=laya docker compose up --build` para triagem Laya.
3. **Acesse:** [Painel](http://localhost:5000) · [Lista de clientes em JSON](http://localhost:5000/api/clientes).

Se aparecer `Connection refused`, defina `OLLAMA_HOST=0.0.0.0` na máquina host e reinicie o Ollama.

## Sumário da documentação

| Documento | O que explica |
| --- | --- |
| [README principal](README.md) | Como iniciar o painel e acessar a API. |
| [Guia do motor híbrido](docs/guia_motor_hibrido.md) | Como avaliar um cliente e interpretar o score e a triagem. |
| [Fluxo do motor híbrido](docs/fluxo_motor_hibrido.md) | Como planilhas viram indicadores, avaliação e JSON para consumo pelo Qwen. |
| [Contrato da integração de IAs](docs/contrato_integracao_ias.md) | Como a API gera rascunhos, aplica fallback e registra a revisão. |
| [Protótipo Interjato](docs/prototipo_interjato_churn.md) | Como testar uma decisão Laya com um cliente fictício. |
| [Índice de benchmarks](docs/benchmarks/README.md) | Quais rodadas foram realizadas e quais resultados podem ser comparados. |
| [Comparativo final dos motores](docs/benchmarks/comparativo_final_motores.md) | Como o híbrido se compara ao Laya e como consumir a avaliação. |
| [Dicionário dos benchmarks](docs/benchmarks/dicionario_benchmarks.md) | O que significam os campos e as métricas. |
| [Diagnóstico do sinal tabular](docs/benchmarks/diagnostico_sinal_tabular.md) | Como os indicadores e os modelos tabulares foram avaliados. |
| [Relatório Laya base](docs/benchmarks/relatorio_laya_base.md) | Quais resultados o modelo base obteve na amostra congelada. |
| [Relatório Laya V2](docs/benchmarks/relatorio_laya_v2.md) | Como o V2 distribuiu as classes e ordenou o risco. |
| [Comparativo Laya V2](docs/benchmarks/comparativo_laya_v2.md) | Como o V2 se saiu frente ao Laya base. |
| [Relatório Laya V3](docs/benchmarks/relatorio_laya_v3.md) | Quais métricas, limiares e latências foram observados no V3. |
| [Comparativo Laya V3](docs/benchmarks/comparativo_laya_v3.md) | Como o V3 se compara às rodadas anteriores e aos modelos tabulares. |
| [Reprodução dos experimentos](arquivo_ia/README.md) | Como validar dados, treinar o híbrido e reproduzir benchmarks e treinos históricos. |
