# Contrato de integração das IAs e da API

O [Flask](../app.py) entrega à API e ao painel as avaliações produzidas por [regressão logística e regras determinísticas](motor_risco_e_regras.md). O [adaptador de mensagens](../motor/ai_mensagem.py) usa Qwen sob demanda para clientes de risco médio ou alto com diretriz. O Compose aponta para o Ollama do host por `OLLAMA_URL` (endpoint de geração) e `OLLAMA_MODELO` (`qwen2.5:1.5b` por padrão). Se o serviço falhar ou a resposta não passar na validação, o Flask devolve o texto de contingência. O operador pode editar, aprovar ou rejeitar o rascunho. A aprovação monta o payload de integração.

O híbrido com Laya permaneceu no laboratório: mudou 83 dos 121 encaminhamentos elegíveis, manteve a mesma capacidade de detectar desativações e foi mais lento. A amostra não aponta a equipe correta, então a mudança não comprova melhora. Veja a [comparação detalhada e a proposta de segunda opinião](../arquivo_ia/decisoes_e_benchmarks_ia.md#hibrido-com-regras-e-laya-online).

Para executar o sistema, use `docker compose up --build`. A avaliação avulsa em `POST /api/avaliar` usa as regras oficiais e rejeita `modo_acao`. Veja também [ingestão e corte](ingestao_e_dados.md) e o [fluxo completo](arquitetura_sistema.md).

## ADR-01: Decisões de Implementação da Camada de Integração

### Contexto
As duas IAs foram construídas de forma independente com contratos distintos:
- A **IA 1** combina regressão logística tabular com triagem por regras determinísticas, produzindo `score_risco`, `faixa_risco`, `motivos`, `indicadores_resumo`, `area_responsavel`, `acao_sugerida` e `diretriz_proposta`.
- A **IA 2** usa um modelo generativo local (`qwen2.5:1.5b` via Ollama) para redigir uma mensagem empática de retenção ao cliente, com validação de palavras proibidas e fallback determinístico.

Era necessário integrar as duas IAs sem alterar as regras de decisão internas de cada modelo e entregar uma API pronta para o frontend, contemplando a etapa de revisão humana (**AVALIAR**) antes do contato com o cliente.

### Decisões de integração

1. **Arquitetura Híbrida (*Tabular ML + LLM*) com Acionamento Sob Demanda**
   - **Decisão:** Manter a IA 1 responsável pela pontuação e priorização na carga do lote (~5 ms/cliente em regras) e acionar a IA 2 apenas sob demanda via `POST /api/clientes/<id>/mensagem` para clientes com `diretriz_proposta != null` (faixas `medio` e `alto`).
   - **Motivação:** O pipeline e as regras mantêm a avaliação oficial reproduzível. Gerar o rascunho apenas quando o operador solicitar mantém o custo do Qwen fora da carga do painel.

2. **Camada Anticorrupção (*Anti-Corruption Layer — ACL*) em `motor/ai_mensagem.py`**
   - **Decisão:** Isolar a tradução de contratos dentro de `montar_contexto(cliente)`.
   - **Motivação:** Evita acoplamento (*Model Leak*) entre as duas IAs. A IA 2 consome apenas um contexto sanitizado (`nome_cliente`, `segmento`, `area_responsavel`, `diretriz_proposta` e frases derivadas de `indicadores_resumo`), **sem receber `score_risco` ou termos internos**. Se qualquer uma das IAs evoluir o modelo ou o prompt, apenas o adaptador precisa ser ajustado.

3. ***Backend for Frontend (BFF)* em `previo/rotas.py` com CORS habilitado em `/api/*`**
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

### Campos da avaliação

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
| `origem` | Rastreia o encaminhamento: `logistica+monitoramento` para risco baixo, `logistica+regras` para a triagem oficial por regras. |
| `latencia_ms` | Tempo da avaliação individual em milissegundos. Serve à auditoria de desempenho. |

Para revisar um caso concreto, compare os valores em `motivos` e `indicadores_resumo` com a abordagem sugerida em `diretriz_proposta`. A diretriz orienta uma proposta sujeita à aprovação. [Três exemplos reais do benchmark](benchmarks/hibrido/exemplos.json) · [Dicionário dos campos e métricas](../arquivo_ia/relatorios/dicionario_benchmarks.md)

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
