# preVIo

Aplicação web em Flask para visualizar uma análise demonstrativa de risco de perda de clientes. Os dados usados atualmente são simulados. Requisitos

## Pré-requisitos

1. Docker com Docker Compose para executar em contêiner.
2. 20GB de armazenamento livre
3. 8GB+ de RAM

# Como executar o sistema?

1. Suba o container
```bash
docker compose up --build
```
2. Após subir o container, abra outro terminal e ative o modo ação da Laya:

```sh
MODO_ACAO=laya docker compose --profile laya up --build
```
> O profile inicia o Ollama na porta 11434.\
>  O serviço `ollama-init` aguarda o servidor e baixa `laya:latest` do catálogo oficial na primeira execução.\

3. Reinicie o container do `app` com `Ctrl+C` e execute:\
   3.1 ``` docker compose up```


#### Comandos úteis

```sh
docker compose logs -f app
docker compose --profile laya logs ollama-init ollama
docker compose up -d --build
docker compose down
docker compose --profile laya down
```
