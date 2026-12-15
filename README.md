# preVIo

O painel Flask usa as planilhas simuladas de Bitrix24, Omie e Zabbix para priorizar clientes pelo risco de desativação em 177 dias. Ao iniciar, a aplicação consolida os indicadores no corte, carrega a regressão logística treinada em `modelos/` e avalia cada cliente. O HTML e a API consultam a mesma lista em memória, ordenada por score. O score vai de 0 a 100. A faixa média começa em 30 e a alta em 50.

## Rodar com Docker

Na raiz da branch `feat/laya`, com Docker e o plugin Compose v2.20 ou superior, execute o modo padrão com triagem por regras locais.

```sh
docker compose up --build
```

A imagem inclui Python, as dependências, o pipeline e as planilhas. Aguarde a linha `Carga` com a quantidade avaliada e o tempo total. O corte padrão é 02/03/2026 às 12h, horário de Fortaleza, o mesmo do benchmark. O painel avalia os clientes cadastrados até o corte. O Compose monta `./dados:/app/dados` com acesso de escrita.

- Dashboard para filtrar por faixa, área, nome ou ID — [http://localhost:5000/](http://localhost:5000/)
- Lista de clientes em JSON — [http://localhost:5000/api/clientes](http://localhost:5000/api/clientes)
- Fila de alto risco do Financeiro — [http://localhost:5000/api/clientes?faixa=alto&area=Financeiro](http://localhost:5000/api/clientes?faixa=alto&area=Financeiro)
- Detalhe do cliente 1982 — [http://localhost:5000/cliente/1982](http://localhost:5000/cliente/1982)
- Payload completo do cliente 1982 — [http://localhost:5000/api/clientes/1982](http://localhost:5000/api/clientes/1982)

As URLs acima podem ser clicadas ou copiadas e coladas no navegador. Substitua o ID em `/api/clientes/<id>` para consultar outra empresa. Um ID ausente retorna HTTP 404.

## Atualizar os dados e o corte

Copie as planilhas atualizadas para `./dados`, mantendo os nomes e as colunas originais. Ao concluir a cópia, use **Reprocessar corte** no painel ou execute:

```sh
curl -sS http://localhost:5000/api/recarregar -H 'Content-Type: application/json' \
  -d '{"data_corte":"2026-03-03 12:00:00"}'
curl -sS http://localhost:5000/health
```

O campo aceita um horário de Fortaleza no formato `YYYY-MM-DD HH:MM:SS`, `agora` ou `ultima_data`. Esta última opção usa o maior valor nas colunas de data das tabelas consolidadas pelo conector, inclusive vencimentos e fins de vigência futuros. Para usar um desses cortes desde a inicialização, execute, por exemplo, `DATA_CORTE=agora docker compose up -d`. Uma recarga com `{}` reaplica a última escolha. O cache é publicado após a conclusão do lote. Durante a recarga as consultas continuam usando o corte anterior.

O formulário **Enviar e reprocessar** aceita uma ou várias planilhas. Pela API, envie uma parte `arquivos` por arquivo e, opcionalmente, `data_corte`. O serviço valida a carga do conjunto antes de substituir os arquivos no volume. Nomes aceitos: `bitrix_empresas.xlsx`, `bitrix_pontos.xlsx`, `bitrix_chamados_suporte.xlsx`, `bitrix_cancelamentos.xlsx`, `bitrix_faturamento.xlsx`, `omie_clientes.xlsx`, `omie_contas_receber.xlsx` e `zabbix_eventos.xlsx`.

```sh
curl -sS http://localhost:5000/api/upload \
  -F 'arquivos=@dados/bitrix_empresas.xlsx' -F 'data_corte=ultima_data'
```

## Avaliar um cliente ou lote via JSON

Envie os indicadores já consolidados para o corte em campos numéricos, junto do cadastro obrigatório. Indicadores omitidos ou `null` passam pela imputação do pipeline. Use os nomes de entrada do motor, por exemplo `dias_atraso_max`, que aparece como `dias_atraso_maximo` na resposta.

```sh
curl -sS http://localhost:5000/api/avaliar -H 'Content-Type: application/json' \
  -d '{"cliente_id":900001,"nome_cliente":"Empresa de teste","segmento":"B2B","area_atuacao":"Tecnologia","quedas_30d":4,"dias_atraso_max":null}'
```

Um objeto retorna uma avaliação. Uma lista retorna as avaliações na ordem de entrada. A inferência avulsa mantém os dados e a fila do painel intactos. O parâmetro `?modo_acao=laya` vale para toda a requisição. Cada objeto também pode definir `modo_acao`, com precedência sobre a query. O padrão da inferência avulsa é `regras`.

## Filtros de GET /api/clientes

| Parâmetro | Critério |
| --- | --- |
| `faixa` | `alto`, `medio` ou `baixo` |
| `area` | `Suporte`, `Comercial`, `Financeiro` ou `Monitoramento` |
| `segmento`, `area_atuacao` | `B2B` ou `B2G`, e nome exato do setor |
| `score_min`, `score_max` | Limites inclusivos de 0 a 100 |
| `somente_qwen=1` | Tem diretriz proposta |
| `somente_com_sinal=1` | Quedas em 30 dias, maior atraso ou violações de SLA em 30 dias acima de zero |
| `busca` | Trecho do nome ou ID exato |

Os filtros combinam critérios sobre a avaliação já calculada. [Consultar clientes B2G com score ≥ 70 e diretriz](http://localhost:5000/api/clientes?segmento=B2G&score_min=70&somente_qwen=1).

## Rodar com Laya

```sh
MODO_ACAO=laya docker compose --profile laya up --build
```

O profile inicia o Ollama na porta 11434. O serviço `ollama-init` aguarda o servidor e baixa `laya:latest` do catálogo oficial na primeira execução. O download exige acesso ao registry e fica no volume `ollama_data` para reutilização. A aplicação usa `TYPESAFE_BASE_URL=http://ollama:11434` e consulta Laya na carga dos clientes médios e altos. O score vem do mesmo pipeline nos dois modos. Se o download ou a inferência falhar, confira `origem` no cliente. O valor `logistica+regras_fallback` identifica triagem recuperada por regras. Clientes de risco baixo seguem para Monitoramento.

## Comandos úteis

```sh
docker compose logs -f app
docker compose --profile laya logs ollama-init ollama
docker compose up -d --build
docker compose down
docker compose --profile laya down
```

## Mapa do repositório

- [Servidor e rotas](app.py) · [Conectores](conectores/fontes.py) · [Indicadores por corte](motor/features.py) · [Avaliação e triagem](motor/hibrido_engine.py) · [Gerador de mensagem (IA 2)](motor/ai_mensagem.py)
- [Fluxo do motor híbrido](docs/FLUXO_MOTOR_HIBRIDO.md) · [Guia de avaliação individual](docs/MOTOR_HIBRIDO.md) · [Integração IA 1 + IA 2 e contrato para o frontend](docs/CONTRATO_INTEGRACAO_IAS.md)
- [Índice dos benchmarks](docs/benchmarks/README.md) · [Comparativo final](docs/benchmarks/COMPARATIVO_FINAL.md) · [Dicionário de métricas](dados/benchmarks/DICIONARIO.md) · [Código do benchmark](motor/benchmark_hibrido.py)
- [Repositório no GitHub](https://github.com/dev-poliana-escolar/preVIo) · [Docker Compose](https://docs.docker.com/compose/) · [Ollama em Docker](https://docs.ollama.com/docker) · [Laya no catálogo do Ollama](https://ollama.com/library/laya)
