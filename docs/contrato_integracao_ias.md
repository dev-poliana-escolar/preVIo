# Integração IA 1 + IA 2 e Contrato da API para o Frontend

Este documento registra as decisões arquiteturais (ADR) da camada de integração entre a **IA 1** ([motor/hibrido_engine.py](../motor/hibrido_engine.py)) e a **IA 2** ([motor/ai_mensagem.py](../motor/ai_mensagem.py)), além do contrato REST exposto por [app.py](../app.py) para consumo pelo frontend.

## Modelo usado pelo `app.py` hoje

Ao iniciar o Flask, `criar_app()` carrega o [pipeline já treinado](../modelos/hibrido_logistica.joblib) uma vez por instância da aplicação. Ao reiniciar o Flask depois de editar `app.py`, ele volta a carregar o artefato salvo. Para refazer o treino, execute `python -m motor.hibrido_engine`, que substitui esse arquivo. O [pipeline tabular](../motor/treino_hibrido.py) usa 20 indicadores de entrada, imputação pela mediana com indicadores de ausência, padronização e regressão logística com pesos de classe balanceados. O alvo é a desativação parcial ou total em até 177 dias após o corte. O score de 0 a 100 serve para priorizar a fila. As faixas são baixa abaixo de 30, média de 30 até abaixo de 50 e alta a partir de 50.

Na carga inicial, o Flask lê as planilhas em `PREVIO_DADOS` (por padrão, `dados/` localmente e `/app/dados` no Compose), usa `DATA_CORTE` para consolidar os indicadores e avalia os clientes cadastrados até o corte com pontos ativos. O painel e `GET /api/clientes` leem a mesma fila em memória. Reprocessar os dados recalcula a fila com o pipeline já carregado.

| Configuração | O que a aplicação executa |
| --- | --- |
| `MODO_ACAO=regras` (padrão) | A regressão calcula o risco. Para as faixas média e alta, regras locais escolhem a área e o sistema usa a ação e a diretriz do catálogo. |
| `MODO_ACAO=laya` | A mesma regressão calcula o risco. Para as faixas média e alta, `laya:latest` recebe score, segmento e motivos e escolhe uma área do mesmo catálogo. O motor usa regras se a chamada falhar ou a resposta for inválida e registra `logistica+regras_fallback` em `origem`. |
| Ambas as configurações | A faixa baixa segue para Monitoramento sem consulta ao Laya. O Qwen (`qwen2.5:1.5b` por padrão) gera rascunhos sob demanda na rota de mensagens e também funciona com a triagem por regras. |

No Compose, use `docker compose up --build` para regras ou `MODO_ACAO=laya docker compose up --build` para habilitar Laya no lote. A avaliação avulsa em `POST /api/avaliar` tem padrão próprio (`regras`) e permite escolher `modo_acao=laya` por requisição ou por item. [Configuração do Compose](../docker-compose.yml)

## Comparativo do híbrido com e sem Laya

A rodada com Laya online, registrada no commit `6307930`, avaliou os mesmos 134 clientes no corte de 02/03/2026 às 12h, em Fortaleza. O hash do pipeline dessa rodada coincide com o do artefato atual. Foram 34 desativações observadas e 100 controles. A tabela usa a faixa alta como alerta. [Comparativo completo](benchmarks/comparativo_final_motores.md)

| Medida | Híbrido com regras | Híbrido com Laya online |
| --- | ---: | ---: |
| Desativações detectadas | 20 de 34 | 20 de 34 |
| Falsos positivos | 41 | 41 |
| Recall / precisão | 58,82% / 32,79% | 58,82% / 32,79% |
| Latência média por cliente | 4,92 ms | 440,24 ms |
| Latência p95 por cliente | 6,79 ms | 552,28 ms |
| Soma dos tempos das 134 avaliações | 0,66 s | 58,99 s |
| Encaminhamentos para Suporte / Comercial / Financeiro | 77 / 29 / 15 | 52 / 65 / 4 |

Os tempos medem a avaliação com o pipeline e os indicadores já em memória. A rodada online teve 121 chamadas ao Laya e 13 casos de Monitoramento. Já os [JSONs atuais do benchmark](benchmarks/hibrido/metricas.json) registram outra rodada, em que os 121 casos elegíveis usaram fallback. Seus tempos medem a execução com fallback.

**Vale usar Laya?** Para detectar desativações e ordenar a fila, os modos são equivalentes. A rodada confirmou score, faixa, motivos e indicadores idênticos para os 134 clientes. O efeito do Laya apareceu no encaminhamento: área e diretriz mudaram em 83 dos 121 casos elegíveis, com uma latência média cerca de 89 vezes maior. Como a amostra tem rótulos de desativação e não tem rótulos sobre a melhor área ou abordagem, essa mudança por si só não demonstra vantagem operacional. Mantenha `regras` como padrão para a carga do painel. Se quiser avaliar a vantagem da triagem Laya, compare os casos divergentes com revisão humana e meça a adequação da área, a necessidade de reencaminhamento e a aceitação da diretriz.

## Arquitetura da Integração

```mermaid
flowchart LR
  subgraph IA1["IA 1 · Modelo de Decisão (Lote / Síncrono)"]
    D["Planilhas / APIs<br/>Bitrix24 · Omie · Zabbix"] --> M["avaliar_cliente<br/>Logística + Regras ou laya:latest"]
  end

  subgraph BFF["Camada de Integração (Flask BFF + ACL)"]
    M --> C["Cache em memória<br/>por data_corte"]
    C --> G["GET /api/clientes<br/>GET /api/clientes/:id"]
    C --> ACL["ACL · montar_contexto()<br/>traduz saída da IA 1"]
    ACL --> IA2["IA 2 · gerar_mensagem()<br/>Ollama qwen2.5:1.5b + fallback"]
    IA2 --> P1["POST /api/clientes/:id/mensagem"]
    P2["POST /api/clientes/:id/avaliar-mensagem"] --> ST["Estado HITL (revisoes)<br/>pendente · rascunho · aprovado · rejeitado"]
  end

  subgraph FE["Frontend + Revisão Humana (AVALIAR)"]
    G --> UI["Painel e Detalhe do Cliente"]
    UI -->|Clique do operador| P1
    P1 -->|Rascunho editável| UI
    UI -->|Aprovar / Rejeitar| P2
    P2 -->|payload_integracao| CRM["Envio futuro Bitrix24 / Cliente"]
  end
```

---

## ADR-01: Decisões de Implementação da Camada de Integração

### Contexto
As duas IAs foram construídas de forma independente com contratos distintos:
- A **IA 1** combina regressão logística tabular com triagem (`regras` ou `laya:latest`), produzindo `score_risco`, `faixa_risco`, `motivos`, `indicadores_resumo`, `area_responsavel`, `acao_sugerida` e `diretriz_proposta`.
- A **IA 2** usa um modelo generativo local (`qwen2.5:1.5b` via Ollama) para redigir uma mensagem empática de retenção ao cliente, com validação de palavras proibidas e fallback determinístico.

Era necessário integrar as duas IAs sem alterar as regras de decisão internas de cada modelo e entregar uma API pronta para o frontend, contemplando a etapa de revisão humana (**AVALIAR**) antes do contato com o cliente.

### Decisões Tomadas (Baseadas na Literatura)

1. **Arquitetura Híbrida (*Tabular ML + LLM*) com Acionamento Sob Demanda**
   - **Decisão:** Manter a IA 1 responsável pela pontuação e priorização na carga do lote (~5 ms/cliente em regras) e acionar a IA 2 apenas sob demanda via `POST /api/clientes/<id>/mensagem` para clientes com `diretriz_proposta != null` (faixas `medio` e `alto`).
   - **Motivação:** O pipeline tabular mantém a pontuação reproduzível nos dois modos. Gerar o rascunho apenas quando o operador solicitar mantém o custo do Qwen fora da carga do painel.

2. **Camada Anticorrupção (*Anti-Corruption Layer — ACL*) em `motor/ai_mensagem.py`**
   - **Decisão:** Isolar a tradução de contratos dentro de `montar_contexto(cliente)`.
   - **Motivação:** Evita acoplamento (*Model Leak*) entre as duas IAs. A IA 2 consome apenas um contexto sanitizado (`nome_cliente`, `segmento`, `area_responsavel`, `diretriz_proposta` e frases derivadas de `indicadores_resumo`), **sem receber `score_risco` ou termos internos**. Se qualquer uma das IAs evoluir o modelo ou o prompt, apenas o adaptador precisa ser ajustado.

3. ***Backend for Frontend (BFF)* em `app.py` com CORS habilitado em `/api/*`**
   - **Decisão:** Centralizar no Flask a orquestração entre cache da IA 1, chamadas ao Ollama, fallback e estado de aprovação humana, liberando headers CORS nas rotas `/api/*`.
   - **Motivação:** O frontend (seja via templates Jinja ou SPA separada em React/Next/Vite) consome JSONs padronizados sem precisar se comunicar diretamente com o Ollama nem implementar lógica de prompt ou retry.

4. ***Feature Importance Grounding* + *Guardrails* + *Graceful Degradation***
   - **Decisão:** Ancorar o prompt da IA 2 exclusivamente nos indicadores ativos da IA 1, aplicar validação pós-geração (`PROIBIDAS` e `_aceitavel()`) e usar `_modelo_pronto()` como contingência automática se o Ollama estiver indisponível ou responder fora do padrão.
   - **Motivação:** Reduz alucinações (*unfaithfulness*), impede vazamento de termos como *churn*, *score* ou *cancelamento* na mensagem ao cliente e garante disponibilidade contínua da API na demonstração e em produção.

5. ***Human-in-the-Loop (HITL)* — Fluxo `AVALIAR`**
   - **Decisão:** Nenhuma mensagem gerada pela IA 2 é enviada diretamente. O texto nasce como `rascunho` editável e passa por `POST /api/clientes/<id>/avaliar-mensagem` (`aprovar` ou `rejeitar`). Apenas após aprovação o backend monta o `payload_integracao`.
   - **Motivação:** Em contas `B2B` e `B2G`, automação irrestrita gera risco contratual e reputacional. O fluxo garante governança, rastreabilidade (`origem_mensagem`, `observacao_revisor`, `avaliado_em`) e aderência à LGPD.

### Consequências e Trade-offs
- **Positivo:** Desacoplamento total entre IA 1, IA 2 e Frontend; tolerância a falhas com Ollama offline; contrato explícito com exemplos prontos.
- **Trade-off:** O estado `revisoes` é mantido em memória por ciclo de corte (reiniciar o servidor ou reprocessar as planilhas limpa os rascunhos). Em produção futura, basta persistir o dicionário `revisoes` em banco relacional (PostgreSQL/SQLite).

---

## Contrato da API para o Frontend

Todas as rotas `/api/*` aceitam requisições cross-origin (`Access-Control-Allow-Origin: *`, configurável via `CORS_ALLOW_ORIGIN`).

### 1. Listar clientes (com status da revisão)
- **Rota:** `GET /api/clientes`
- **Filtros disponíveis (query string):**
  - `faixa`: `alto` | `medio` | `baixo`
  - `area`: `Suporte` | `Comercial` | `Financeiro` | `Monitoramento`
  - `segmento`: `B2B` | `B2G`
  - `area_atuacao`: nome exato do setor
  - `status_avaliacao`: `rotina` | `pendente` | `rascunho` | `aprovado` | `rejeitado`
  - `score_min`, `score_max`: `0` a `100`
  - `somente_qwen=1`: apenas clientes com `diretriz_proposta != null`
  - `somente_com_sinal=1`: quedas/atraso/violação de SLA > 0
  - `busca`: trecho do nome ou ID exato
- **Campos adicionados em cada item:**
  - `status_avaliacao`: `"rotina"` (faixa `baixo`), `"pendente"` (médio/alto sem rascunho), `"rascunho"`, `"aprovado"` ou `"rejeitado"`.
  - `revisao_mensagem`: objeto com `{status_avaliacao, mensagem_rascunho, mensagem_final, origem_mensagem, modelo_mensagem, aviso_mensagem, observacao_revisor, avaliado_em}`.

### 2. Detalhe de um cliente
- **Rota:** `GET /api/clientes/<cliente_id>`
- **Respostas:** `200 OK` com todos os campos da IA 1 + `status_avaliacao` + `revisao_mensagem`, ou `404 Not Found`.

### 3. Gerar rascunho de mensagem com a IA 2 (sob demanda)
- **Rota:** `POST /api/clientes/<cliente_id>/mensagem`
- **Body:** opcional / vazio.
- **Regras:**
  - `404` se o `cliente_id` não existir.
  - `400` se o cliente estiver na faixa `baixo` (`diretriz_proposta == null`).
- **Resposta `200 OK`:**
```json
{
  "cliente_id": 1982,
  "nome_cliente": "Empresa Exemplo Ltda",
  "segmento": "B2B",
  "area_responsavel": "Financeiro",
  "diretriz_proposta": "Oferecer uma conferência do faturamento e esclarecer dúvidas sobre valores e prazos.",
  "mensagem": "Olá, responsável pela conta de Empresa Exemplo Ltda! ...",
  "origem": "ia",
  "modelo": "qwen2.5:1.5b",
  "aviso": "Rascunho gerado por IA local (qwen2.5:1.5b). Revisão humana obrigatória antes do envio.",
  "status_avaliacao": "rascunho"
}
```
> Quando o Ollama estiver indisponível, `origem` será `"modelo_pronto"` e `modelo` será `"fallback_deterministico"`, mantendo HTTP `200` e o mesmo formato para o frontend.

### 4. Avaliar (Aprovar ou Rejeitar) o rascunho — Etapa `AVALIAR`
- **Rota:** `POST /api/clientes/<cliente_id>/avaliar-mensagem`
- **Body (`Content-Type: application/json`):**
```json
{
  "acao": "aprovar",
  "texto_final": "Olá! Texto revisado pelo analista...",
  "observacao": "Ajustado horário sugerido de contato."
}
```
  - `acao`: obrigatório (`"aprovar"` ou `"rejeitar"`).
  - `texto_final`: obrigatório ao aprovar caso nenhum rascunho tenha sido gerado antes; se omitido após gerar o rascunho, utiliza o `mensagem_rascunho` atual.
  - `observacao`: opcional (string).
- **Resposta `200 OK` (quando `acao == "aprovar"`):**
```json
{
  "cliente_id": 1982,
  "status_avaliacao": "aprovado",
  "mensagem_rascunho": "Olá, ...",
  "mensagem_final": "Olá! Texto revisado pelo analista...",
  "origem_mensagem": "ia",
  "modelo_mensagem": "qwen2.5:1.5b",
  "aviso_mensagem": "...",
  "observacao_revisor": "Ajustado horário sugerido de contato.",
  "avaliado_em": "2026-12-14T23:15:00",
  "payload_integracao": {
    "destino": "bitrix24_comunicacao",
    "cliente_id": 1982,
    "nome_cliente": "Empresa Exemplo Ltda",
    "segmento": "B2B",
    "area_responsavel": "Financeiro",
    "score_risco": 74.2,
    "faixa_risco": "alto",
    "motivos": ["Maior atraso no Omie (dias): 18", "Saldo vencido no Omie (R$): 4500"],
    "diretriz_proposta": "Oferecer uma conferência do faturamento e esclarecer dúvidas sobre valores e prazos.",
    "mensagem_aprovada": "Olá! Texto revisado pelo analista...",
    "aprovado_em": "2026-12-14T23:15:00"
  }
}
```
- **Erros esperados (`400 Bad Request`):** JSON inválido, `acao` fora de `aprovar`/`rejeitar`, cliente de risco `baixo`, ou tentativa de aprovação sem `texto_final` nem rascunho prévio.

---

## Exemplos `curl` para Validação Rápida

```sh
# 1. Buscar um cliente de risco alto pendente
curl -sS "http://localhost:5000/api/clientes?faixa=alto&status_avaliacao=pendente"

# 2. Acionar a IA 2 sob demanda para o cliente 1982
curl -sS -X POST http://localhost:5000/api/clientes/1982/mensagem

# 3. Aprovar (ou editar e aprovar) na etapa AVALIAR
curl -sS -X POST http://localhost:5000/api/clientes/1982/avaliar-mensagem \
  -H "Content-Type: application/json" \
  -d '{"acao":"aprovar","observacao":"Validado para contato"}'

# 4. Conferir o detalhe atualizado do cliente
curl -sS http://localhost:5000/api/clientes/1982
```
