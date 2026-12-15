# Integração IA 1 + IA 2 e Contrato da API para o Frontend

Este documento registra as decisões arquiteturais (ADR) da camada de integração entre a **IA 1** ([motor/hibrido_engine.py](../motor/hibrido_engine.py)) e a **IA 2** ([motor/ai_mensagem.py](../motor/ai_mensagem.py)), além do contrato REST exposto por [app.py](../app.py) para consumo pelo frontend.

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
   - **Motivação:** Na literatura de previsão de churn, modelos tabulares superam LLMs em precisão numérica e auditabilidade, enquanto LLMs são ideais para síntese textual. Acionar a LLM generativa apenas no clique evita latência excessiva na abertura do dashboard e economiza processamento.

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
