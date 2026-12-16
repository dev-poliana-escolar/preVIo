# Ingestão e dados

A [interface `Fonte`](../conectores/fontes.py) entrega ao motor sete tabelas com colunas padronizadas. Hoje o Flask usa `FonteArquivos` para ler oito planilhas simuladas em `PREVIO_DADOS`, que aponta para `dados/` na execução local e `/app/dados` no Compose. A interface também prevê uma futura implementação via API.

| Origem | Planilhas e tabelas | Como os dados se relacionam |
| --- | --- | --- |
| Bitrix24 | `bitrix_empresas.xlsx`, `bitrix_pontos.xlsx`, `bitrix_chamados_suporte.xlsx`, `bitrix_cancelamentos.xlsx`, `bitrix_faturamento.xlsx` → empresas, pontos, chamados, cancelamentos e faturamento | O ID da empresa e o par cliente/ponto ligam cadastro e ocorrências. O faturamento também é cruzado com os títulos Omie por `cliente_id` e `numero_fiscal`. |
| Omie | `omie_clientes.xlsx`, `omie_contas_receber.xlsx` → títulos | A ligação passa pelo código do cliente no Omie e pelo CNPJ normalizado para recuperar o ID do Bitrix. |
| Zabbix | `zabbix_eventos.xlsx` → eventos | O conector pareia abertura e recuperação do evento e usa a etiqueta do ponto para identificar o cliente. |

As datas Bitrix e os timestamps Zabbix são convertidos para horário local de Fortaleza e armazenados sem fuso nas tabelas. O Omie entrega datas no formato dia/mês/ano. Registros sem correspondência são contabilizados nos logs de vínculos órfãos.

## Cache e atualização das planilhas

Na inicialização, o Flask usa `.cache_<nome>.pkl` ao lado do XLSX quando o cache é tão recente quanto a planilha ou mais novo. Quando a planilha é atualizada ou o cache não existe, o conector lê o XLSX e recria o cache. Isso evita repetir a leitura do arquivo de eventos do Zabbix, com cerca de 190 mil linhas. O volume `./dados:/app/dados` precisa permitir escrita. Os caches são derivados das planilhas e ficam fora do Git.

A rota `POST /api/recarregar` e a validação de arquivos em `POST /api/upload` leem diretamente os XLSX. O upload aceita campos multipart `arquivos` com os nomes de planilha da tabela. O Flask valida o lote com as planilhas novas e as anteriores antes de publicar a nova fila. A troca de corte limpa as revisões mantidas em memória.

## Corte e carteira ativa

`DATA_CORTE` define o corte inicial. O padrão é `2026-03-02 12:00:00`, no fuso `America/Fortaleza`. O Flask aceita uma data no formato `YYYY-MM-DD HH:MM:SS`, `agora` ou `ultima_data`. Esta última opção pega a maior data entre as colunas temporais carregadas, inclusive datas futuras já registradas.

Para reprocessar o corte com as planilhas disponíveis:

```sh
curl -X POST http://localhost:5000/api/recarregar \
  -H 'Content-Type: application/json' \
  -d '{"data_corte":"2026-03-02 12:00:00"}'
```

O corte limita quais dados entram na [engenharia de indicadores](motor_risco_e_regras.md). A fila oficial inclui clientes cadastrados até essa data com `pontos_ativos > 0` naquele momento. Na filtragem, um total de pontos ausente conta como zero. A API de saúde informa quantos clientes ativos foram avaliados e quantos inativos foram descartados entre os cadastrados no corte.

[Voltar à arquitetura do sistema](arquitetura_sistema.md)
