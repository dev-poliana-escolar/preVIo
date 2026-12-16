# Motor de risco e regras

O [motor oficial](../motor/hibrido_engine.py) recebe os indicadores do corte e o cadastro do mesmo `cliente_id`. A regressão logística estima o risco de desativação parcial ou total nos 177 dias seguintes; as regras determinam quem deve atender e qual ação sugerir. O [comparativo do laboratório](../arquivo_ia/decisoes_e_benchmarks_ia.md) detalha treino, métricas e a escolha do modelo.

## Calcular os indicadores no corte

[`consolidar_clientes()`](../motor/features.py) gera uma linha por empresa a partir das [tabelas normalizadas](ingestao_e_dados.md). Conta pontos que estavam ativos e os que foram perdidos até o corte, recorta os incidentes Zabbix às janelas de 7 e 30 dias e considera em aberto chamados fechados depois do corte. Os títulos exigem emissão e registro conhecidos. O faturamento mensal cruza o ID do cliente e o número fiscal com os títulos conhecidos. Cancelamentos posteriores entram em `alvo_*` apenas para treino ou avaliação; o pipeline usa as entradas em `pipeline.feature_names_in_`.

### Os 20 indicadores de entrada da regressão

| Grupo | Colunas em `pipeline.feature_names_in_` |
|---|---|
| Contrato e pontos | `dias_desde_ativacao`, `pontos_ativos`, `pontos_ativos_perdidos_30d`, `dias_ate_fim_vigencia` |
| Zabbix | `quedas_7d`, `quedas_30d`, `minutos_queda_7d`, `minutos_queda_30d`, `pontos_afetados_7d`, `pontos_afetados_30d` |
| Suporte | `chamados_abertos`, `chamados_semelhantes`, `violacoes_sla` |
| Faturamento | `receita_recorrente_atual`, `receita_recorrente_anterior`, `variacao_receita_rs`, `variacao_receita_pct`, `pontos_faturados_perdidos` |
| Contas a receber | `saldo_vencido`, `dias_atraso_max` |

## Calcular e explicar o score

Ao iniciar, `criar_app()` carrega o [pipeline salvo](../modelos/hibrido_logistica.joblib) uma vez por instância. Ele imputa faltantes pela mediana, registra indicadores de ausência e padroniza os valores antes da regressão logística (`class_weight="balanced"`, `max_iter=2000`). O score é `predict_proba(...)[0, 1] * 100` e serve para ordenar a carteira. Interpretá-lo como frequência esperada de cancelamento exigiria calibração.

`fatores()` soma ao termo de cada atributo a contribuição do indicador de ausência e ordena os sinais positivos. `sinal_de_risco()` exige direção coerente com risco. Exemplos são queda de receita, atraso positivo ou término de vigência entre zero e 30 dias. Com pelo menos dois sinais elegíveis, são exibidos até três motivos com valores observados. Em risco baixo ou com menos de dois sinais, o motor informa “Sem sinais críticos de risco no corte”. Os seis campos fixos de `indicadores_resumo` e os extras citados nos motivos estão no [contrato da API](contrato_integracao_ias.md#campos-da-avaliação).

## Encaminhar a avaliação

| Score | Faixa | Resultado |
| --- | --- | --- |
| Abaixo de 30 | `baixo` | Monitoramento, ação de rotina e diretriz nula. |
| 30 até abaixo de 50 | `medio` | A área vem do primeiro motivo com regra aplicável. |
| 50 ou mais | `alto` | Usa a mesma triagem de risco médio com maior prioridade na fila. |

Atraso e saldo vencido orientam Financeiro. Quedas, indisponibilidade e sinais de suporte orientam Suporte. Receita, vigência e mudanças em pontos orientam Comercial, que também é o destino padrão quando nenhum motivo corresponde a uma regra. Os catálogos `ACOES` e `PROPOSTAS` dão o texto, com adaptação do contato para responsável pela conta ou gestor do contrato público (B2G).

## Avaliar um cliente por regras

Na raiz do repositório, prepare um ambiente Python 3.12 para executar o exemplo localmente:

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

O exemplo usa as planilhas de `dados/`, o pipeline já treinado e o cliente 1982 no corte do benchmark. Ele roda sem Ollama.

```python
import joblib
from motor.hibrido_engine import MODELO, avaliar_cliente
from motor.preve_risco import PASTA_DADOS, preparar_base_clientes
from conectores.fontes import FonteArquivos

fonte = FonteArquivos(PASTA_DADOS)
base = preparar_base_clientes("2026-03-02 12:00:00", fonte)
linha = base.set_index("cliente_id", drop=False).loc[1982]
empresa = fonte.empresas().set_index("cliente_id", drop=False).loc[1982]
resultado = avaliar_cliente(linha, empresa, joblib.load(MODELO))
print(resultado["faixa_risco"], resultado["motivos"], resultado["area_responsavel"])
```

O painel iniciado por `python app.py` usa a mesma função de avaliação e aplica o corte e o modo de triagem configurados para a aplicação.

## Exportar a fila para outro consumidor

O Flask serve a fila em memória. Se outro processo precisar de um lote independente, este exemplo grava um snapshot atômico para leitura posterior. A pasta `dados/operacao/` não faz parte dos resultados congelados.

```python
import hashlib
import json
from pathlib import Path

import joblib
import pandas as pd

from conectores.fontes import FUSO, FonteArquivos
from motor.hibrido_engine import MODELO, avaliar_cliente
from motor.preve_risco import PASTA_DADOS, preparar_base_clientes

corte = pd.Timestamp.now(tz=FUSO)
fonte = FonteArquivos(PASTA_DADOS)
pipeline = joblib.load(MODELO)
base = preparar_base_clientes(corte, fonte)
cadastro = fonte.empresas().set_index("cliente_id", verify_integrity=True)
# Não avaliar cadastros que ainda não existiam no corte.
elegiveis = cadastro.index[
    cadastro["criado_em"].le(corte.tz_localize(None))
]

resultados = []
ativos = base["cliente_id"].isin(elegiveis) & base["pontos_ativos"].fillna(0).gt(0)
for _, linha in base.loc[ativos].iterrows():
    empresa = cadastro.loc[linha["cliente_id"]].to_dict()
    empresa["cliente_id"] = int(linha["cliente_id"])
    resultados.append(avaliar_cliente(linha, empresa, pipeline))
resultados.sort(key=lambda c: c["score_risco"], reverse=True)

snapshot = {
    "schema_versao": 1,
    "data_corte": corte.isoformat(),
    "gerado_em": pd.Timestamp.now(tz=FUSO).isoformat(),
    "modelo_sha256": hashlib.sha256(Path(MODELO).read_bytes()).hexdigest(),
    "clientes": resultados,
}
saida = Path("dados/operacao")
saida.mkdir(parents=True, exist_ok=True)
historico = saida / f"avaliacoes_{corte.strftime('%Y%m%dT%H%M%S%f')}.json"
texto = json.dumps(snapshot, ensure_ascii=False, indent=2, allow_nan=False)
historico.write_text(texto, encoding="utf-8")
# Publicar só depois de concluir o lote; exemplo para um único produtor.
temporario = saida / "latest.json.tmp"
temporario.write_text(texto, encoding="utf-8")
temporario.replace(saida / "latest.json")
```

Os arquivos em `docs/benchmarks/hibrido/` representam o teste congelado e servem para demonstração. Para operação, atualize as planilhas em `dados/` antes de gerar o snapshot; mudar somente a data do corte não atualiza os dados. `FonteAPI` ainda é um esqueleto. Ao implementar APIs reais, preserve a interface de `Fonte`, as chaves de integração e as datas de disponibilidade. Registre também, no snapshot de produção, a última atualização de cada fonte para distinguir risco atual de dados antigos.

Valores ausentes devem continuar como `null`, sem substituição manual por zero. O pipeline faz a imputação, portanto consegue produzir um score mesmo com indicadores ausentes; a tela deve mostrar essa ausência e pedir conferência antes de orientar um contato. As colunas `alvo_*` da base consolidada são resultados posteriores para validação: não devem entrar no modelo nem no prompt. `avaliar_cliente` seleciona as entradas pelo `pipeline.feature_names_in_` e devolve somente o contrato de avaliação.

## Consultar o score de um cliente específico

Use `cliente_id` como chave, evitando ambiguidades entre empresas com nomes parecidos. Para consultar o lote já gerado, sem ler as planilhas novamente:

```python
import json
from pathlib import Path

snapshot = json.loads(Path("dados/operacao/latest.json").read_text(encoding="utf-8"))
cliente_id = 1982  # Substitua pelo ID desejado.
cliente = next(
    (c for c in snapshot["clientes"] if c["cliente_id"] == cliente_id), None,
)
if cliente is None:
    raise LookupError(f"Cliente {cliente_id} ausente no snapshot")
print(snapshot["data_corte"], cliente["nome_cliente"])
print(cliente["score_risco"], cliente["faixa_risco"], cliente["motivos"])
```

Se precisar de uma avaliação atualizada após um incidente ou pagamento, gere novamente a base com as fontes atualizadas e chame `avaliar_cliente` somente para a linha e o cadastro daquele ID. Carregue o pipeline uma vez por processo. O cálculo individual reduz a inferência, mas `preparar_base_clientes` ainda carrega e consolida a base completa. Uma consulta por ID ao snapshot mostra o resultado salvo no corte; ela não dispara uma atualização das fontes.

[Voltar à arquitetura do sistema](arquitetura_sistema.md)
