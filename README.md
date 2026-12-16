# SUMÁRIO

1. [Sobre o sistema](#sobre-o-sistema)
2. [Documentação e Arquitetura](#documentacao-e-arquitetura)
3. [Como executar o sistema](#como-executar-o-sistema)
4. [Testes e Qualidade de Software](#testes-e-qualidade-de-software)

<a id="sobre-o-sistema"></a>

# Prévio: Monitoramento preventivo de cancelamentos

O Prévio ajuda o Grupo Interjato a identificar clientes ativos com risco de cancelamento e priorizar ações de retenção. A aplicação Flask consolida dados de Bitrix24, Omie e Zabbix, calcula um score com regressão logística e aplica regras determinísticas para definir a área responsável e a ação sugerida. O Qwen gera rascunhos de abordagem sob demanda para revisão humana antes do contato com o cliente.

> **Modelo oficial em execução na `main`:** Modelo Híbrido com Regressão Logística (`scikit-learn`) e regras determinísticas de triagem, integrado ao Qwen (`qwen2.5:1.5b`) para gerar rascunhos sob demanda.
>
> **Experimento com Laya:** devido ao prazo de entrega, o modo online do Laya ficou fora do fluxo oficial da `main` e permanece na branch experimental `feat/laya`. O uso como segunda opinião em casos ambíguos segue como proposta para essa frente experimental. Os benchmarks existentes são preliminares, e a proposta ainda não passou por testes operacionais nem por validação aprofundada.

#### Ferramentas de IA utilizadas:

1. **Apoio ao desenvolvimento e à pesquisa:** Codex para revisão de código e documentação. Laya via Ollama e notebooks no Google Colab para experimentos de triagem e ajuste fino.
2. **Em execução no sistema oficial:** Regressão Logística do `scikit-learn` para pontuar o risco, regras determinísticas para encaminhar cada caso e `qwen2.5:1.5b` via Ollama para gerar rascunhos de mensagem.

<a id="documentacao-e-arquitetura"></a>

#### Documentação e Arquitetura:

- **[Arquitetura e Fluxo Completo](./docs/arquitetura_sistema.md):** das planilhas ao painel e ao rascunho. O guia aponta para o conector em `fontes.py`, o motor em `motor/` e o modelo em uso.
- **[Benchmarks, Trade-offs e Decisões de IA](./arquivo_ia/README.md):** ponto de entrada para as IAs testadas, a comparação do híbrido com regras e com Laya, os relatórios e os comandos de reprodução.
- **[Contrato de Integração da API e IAs](./docs/contrato_integracao_ias.md):** rotas, payloads, fallback do Qwen e fluxo de geração, revisão e aprovação de rascunhos.

#### Scaffolding

```text
.
├── .dockerignore
├── .gitignore
├── app.py
├── docker-compose.yml
├── Dockerfile
├── LICENSE
├── README.md
├── requirements.txt
├── arquivo_ia/
│   ├── __init__.py
│   ├── decisoes_e_benchmarks_ia.md
│   ├── hibrido_laya_online.py
│   ├── README.md
│   ├── requirements.txt
│   ├── benchmarks/
│   │   ├── baseline/
│   │   │   ├── metricas.json
│   │   │   └── resultados.json
│   │   ├── diagnostico_sinal/
│   │   │   ├── cortes.csv
│   │   │   ├── importancia.csv
│   │   │   ├── metricas.csv
│   │   │   └── perfil.csv
│   │   ├── v2/
│   │   │   ├── metricas_laya-interjato-v2.json
│   │   │   └── resultados_laya-interjato-v2.json
│   │   └── v3/
│   │       ├── metricas_laya-interjato-v3.json
│   │       └── resultados_laya-interjato-v3.json
│   ├── interjato-churn/
│   │   ├── .env.example
│   │   ├── .gitignore
│   │   ├── requirements.txt
│   │   ├── data/
│   │   │   └── .gitkeep
│   │   └── src/
│   │       └── test_laya.py
│   ├── modelfiles/
│   │   ├── Modelfilev2
│   │   └── Modelfilev3
│   ├── notebooks/
│   │   ├── treino_laya_colab.ipynb
│   │   └── treino_laya_colab_v3.ipynb
│   ├── relatorios/
│   │   ├── diagnostico_sinal_tabular.md
│   │   ├── dicionario_benchmarks.md
│   │   └── experimentos_laya.md
│   └── scripts/
│       ├── __init__.py
│       ├── benchmark_hibrido.py
│       ├── benchmark_laya.py
│       ├── diagnostico_sinal.py
│       ├── gerar_dataset_treino.py
│       ├── gerar_dataset_treino_v3.py
│       ├── laya_engine.py
│       ├── laya_engine_v1.py
│       ├── metricas_benchmark.py
│       └── validar_features.py
├── conectores/
│   └── fontes.py
├── dados/
│   ├── bitrix_cancelamentos.xlsx
│   ├── bitrix_chamados_suporte.xlsx
│   ├── bitrix_empresas.xlsx
│   ├── bitrix_faturamento.xlsx
│   ├── bitrix_pontos.xlsx
│   ├── omie_clientes.xlsx
│   ├── omie_contas_receber.xlsx
│   ├── zabbix_eventos.xlsx
│   └── benchmarks/
│       └── amostra.json
├── docs/
│   ├── arquitetura_sistema.md
│   ├── contrato_integracao_ias.md
│   ├── ingestao_e_dados.md
│   ├── motor_risco_e_regras.md
│   └── benchmarks/
│       └── hibrido/
│           ├── exemplos.json
│           ├── metricas.json
│           ├── resultados_laya.json
│           └── resultados_regras.json
├── modelos/
│   └── hibrido_logistica.joblib
├── motor/
│   ├── ai_mensagem.py
│   ├── features.py
│   ├── hibrido_engine.py
│   ├── preve_risco.py
│   └── treino_hibrido.py
├── static/
│   ├── css/
│   │   └── style.css
│   └── js/
│       └── revisao.js
├── templates/
│   ├── base.html
│   ├── cliente.html
│   └── dashboard.html
└── tests/
    └── test_integracao_ias.py
```

# Como executar o sistema?

Use **Docker (recomendado)** para executar o Flask com as dependências da imagem. A execução **local** é útil para desenvolver e depurar com seu ambiente Python.

## Opção 1 - Executando com Docker (recomendado)

### Passo 1 — Prepare o Ollama no host para rascunhos com Qwen

Tenha Docker com Compose. Para gerar rascunhos com IA, instale e inicie o Ollama na máquina que executa o Docker e baixe o modelo:

```sh
ollama pull qwen2.5:1.5b
```

O Compose executa apenas o Flask e reutiliza o Ollama do host. Isso evita baixar uma imagem adicional de cerca de 3 GB e duplicar os modelos. O sistema oficial usa o **Híbrido com Regras**. **Não é necessário instalar nem rodar o Laya.** Se o Ollama estiver indisponível, a geração de rascunhos usa um texto de fallback.

Se ocorrer `Connection refused` no Linux ou Windows, defina `OLLAMA_HOST=0.0.0.0` no ambiente do Ollama no host e reinicie o serviço.

### Passo 2 — Confira os dados e as variáveis de ambiente

As planilhas ficam em `./dados`. O Compose monta esse diretório em `/app/dados` com permissão de escrita para o cache das planilhas. Confira os padrões no [docker-compose.yml](./docker-compose.yml) e exporte as variáveis no terminal se precisar substituí-los.

| Variável | Padrão no Compose | Uso |
| --- | --- | --- |
| `PREVIO_DADOS` | `/app/dados` | Diretório das planilhas dentro do container. Se mudar o caminho, ajuste o destino da montagem. |
| `DATA_CORTE` | `2026-03-02 12:00:00` | Data e hora do corte no horário de Fortaleza. |
| `OLLAMA_URL` | `http://host.docker.internal:11434/api/generate` | Endpoint de geração do Ollama no host. |
| `OLLAMA_MODELO` | `qwen2.5:1.5b` | Modelo usado nos rascunhos. |

### Passo 3 — Execute o projeto

Na raiz do repositório:

```sh
docker compose up --build
```

Quando o painel estiver pronto, o log mostrará uma linha `Carga:` com as contagens de clientes ativos e inativos, seguida do Flask escutando na porta `5000`.

- [Painel](http://localhost:5000)
- [API de clientes (JSON)](http://localhost:5000/api/clientes)

Para parar:

```sh
docker compose down
```

Para subir novamente:

```sh
docker compose up
```

## Opção 2 - Executando localmente

### Passo 1 — Crie e ative o ambiente virtual

Use Python 3.12. No Linux:

```sh
python -m venv .venv
source .venv/bin/activate
```

No Windows, pelo PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### Passo 2 — Instale as dependências

```sh
pip install -r requirements.txt
```

### Passo 3 — Confira as planilhas e o Ollama

Mantenha as planilhas em `dados/` ou defina `PREVIO_DADOS` com o caminho da pasta. Use `DATA_CORTE` para escolher outro corte. Localmente, `OLLAMA_URL` aponta por padrão para `http://127.0.0.1:11434/api/generate`, e `OLLAMA_MODELO` usa `qwen2.5:1.5b`.

Para usar o Qwen, inicie o Ollama e execute `ollama pull qwen2.5:1.5b`. Se o Ollama estiver desligado, o Flask continua avaliando a carteira e devolve um texto de fallback ao solicitar um rascunho.

### Passo 4 — Execute a aplicação

```sh
python app.py
```

Acesse o [painel em localhost:5000](http://localhost:5000).

# Testes e Qualidade de Software

A suíte `unittest` verifica a geração de mensagens e seu fallback, os casos que não podem gerar rascunhos e o fluxo da API de geração, edição, aprovação, rejeição e regeneração. Ela usa as planilhas da pasta de dados e valida a geração por IA com respostas simuladas, sem precisar do Ollama. Com as dependências instaladas, execute na raiz:

```sh
python -m unittest discover -s tests -v
```

Para entender como os modelos foram avaliados, consulte [decisões e benchmarks de IA](./arquivo_ia/decisoes_e_benchmarks_ia.md). Os comandos para reproduzir as rodadas estão no [guia do laboratório](./arquivo_ia/README.md).
