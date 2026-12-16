# Arquitetura do sistema oficial

O preVIo organiza a carteira ativa por risco de desativação e sugere o próximo encaminhamento. O Flask calcula a fila no corte escolhido e a mantém em memória para o painel e a API. O Qwen é chamado sob demanda para redigir um rascunho que passa pela revisão humana.

```mermaid
flowchart LR
    X["Planilhas Bitrix24, Omie e Zabbix"] --> I["Ingestão e normalização"]
    I --> F["Indicadores por cliente no corte"]
    F --> R["Regressão logística e regras de encaminhamento"]
    R --> A["API e painel Flask"]
    A -->|Operador pede um rascunho| Q["Qwen ou texto de contingência"]
    Q -->|Revisão e aprovação| P["Payload para integração de envio"]
```

| Documento | Quando consultar |
| --- | --- |
| [Ingestão e dados](ingestao_e_dados.md) | Fontes, cruzamentos, cache das planilhas, atualização dos arquivos, corte e definição de cliente ativo. |
| [Motor de risco e regras](motor_risco_e_regras.md) | Indicadores, cálculo e explicação do score, encaminhamentos e exemplos de consumo do pipeline. |
| [Contrato de integração das IAs](contrato_integracao_ias.md) | Rotas e payloads do painel, geração de mensagens com Qwen, revisão e aprovação. |

O [laboratório de IA](../arquivo_ia/README.md) guarda a documentação do treino, os benchmarks e as decisões sobre abordagens experimentais. Os [resultados brutos do híbrido](benchmarks/hibrido/) permanecem no caminho consumido pelo benchmark.
