# preVIo

Aplicação web em Flask para visualizar uma análise demonstrativa de risco de
perda de clientes. Os dados usados atualmente são simulados.

Para executar a previsão por cliente e consultar os relatórios, veja o [guia do motor híbrido](docs/MOTOR_HIBRIDO.md).

## Requisitos

a. Python 3.12+ para executar localmente; ou \
b. Docker com Docker Compose para executar em contêiner.

## Sumário
1. [Executar localmente com venv](#1-executar-localmente-com-venv)
2. [Executar com Docker Compose](#2-executar-com-docker-compose)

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