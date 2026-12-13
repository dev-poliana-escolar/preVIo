# preVIo

Aplicação web em Flask para visualizar uma análise demonstrativa de risco de
perda de clientes. Os dados usados atualmente são simulados.

## Requisitos

a. Python 3.12+ para executar localmente; ou \
b. Docker com Docker Compose para executar em contêiner.

## Sumário
1. [Executar localmente com venv](#1-executar-localmente-com-venv)
2. [Executar com Docker Compose](#2-executar-com-docker-compose)
3. [Configurar geração de mensagens](#geração-de-mensagens-ollama)

## 1. Executar localmente com `venv`

1. Crie um ambiente virtual:
   ```bash
   python -m venv .venv
   ```

2. Ative o ambiente virtual:

   ```bash
   # Linux/macOS
   source .venv/bin/activate
   ```
   ```powershell
   # Windows (PowerShell)
   .venv\Scripts\Activate.ps1
   ```

3. Instale as dependências:

   ```bash
   python -m pip install -r requirements.txt
   ```

4. Inicie a aplicação:

   ```bash
   python app.py
   ```

5. Acesse [http://localhost:5000](http://localhost:5000) no navegador.

    >Para encerrar, use `Ctrl+C` no terminal e, se quiser sair do ambiente virtual, execute `deactivate`.

## 2. Executar com Docker Compose

1. Construa a imagem e inicie a aplicação:
    ```bash
    docker compose up --build
    ```

    Quando o servidor estiver pronto, acesse
    [http://localhost:5000](http://localhost:5000). \
    Para encerrar, use `Ctrl+C` e execute:

    ```bash
    docker compose down
    ```

## Geração de mensagens (Ollama)

A função de geração de mensagens usa o Ollama local e o modelo `qwen2.5:1.5b`.\
Instale o Ollama na sua máquina e baixe o modelo:

```bash
ollama pull qwen2.5:1.5b
ollama list
```

Antes de gerar uma mensagem, mantenha o serviço do Ollama em execução.\
No Docker Compose, o projeto já aponta para o Ollama.

## Modelo experimental de risco de cancelamento

`motor.preve_risco.gerar_analise_risco()` treina uma regressão logística com
indicadores de chamados, eventos, financeiro e pontos contratados. O resultado
contém apenas contratos ativos, ordenados por `probabilidade` (0 a 1), faixa de
risco e até três fatores que mais contribuíram para cada previsão. É possível
informar uma fonte de dados e uma `data_referencia` para reproduzir o corte.

As probabilidades são exploratórias, não calibradas nem validadas em uma base
independente. A base atual tem 80 solicitações históricas de cancelamento
completo, portanto o resultado deve apoiar a triagem humana, não decisões
automáticas.