# Motor híbrido de risco de cancelamento

A regressão logística combina indicadores de operação, suporte, contrato e faturamento para ordenar clientes pelo risco de desativação em 177 dias. O score vai de 0 a 100. A faixa média começa em 30 e a alta em 50. O score serve para priorização e precisa de calibração para ser interpretado como probabilidade de cancelamento.

Depois do cálculo, a triagem escolhe a área responsável e sugere uma ação. O modo padrão usa regras locais. O modo opcional usa `laya:latest` para a triagem de risco médio ou alto. Ambos usam o mesmo score. Clientes de risco baixo seguem para Monitoramento.

Veja o [fluxo das planilhas ao JSON para o Qwen](FLUXO_MOTOR_HIBRIDO.md) para consultar o diagrama, os tempos por etapa e o contrato de saída.

## Avaliar um cliente por regras

Na raiz do repositório, ative o ambiente virtual e instale as dependências conforme o [README principal](../README.md). O exemplo usa as planilhas de `dados/`, o pipeline já treinado e o cliente 1982 no corte do benchmark. Ele roda localmente, sem Ollama.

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

O painel iniciado por `python app.py` usa o cálculo de `motor/preve_risco.py`. O exemplo acima executa o híbrido diretamente.

## Reproduzir o benchmark

Para avaliar as duas triagens, disponibilize `laya:latest` no Ollama local, em `http://127.0.0.1:11434`. Um servidor em outro endereço pode ser indicado por `TYPESAFE_BASE_URL`. Se a chamada ao Laya falhar, o motor usa regras e registra o fallback no campo `origem`.

```bash
python -m motor.benchmark_hibrido
```

O comando usa o [pipeline versionado](../modelos/hibrido_logistica.joblib) e a [amostra congelada](../dados/benchmarks/amostra.json). Atualiza os arquivos de resultados, métricas e exemplos em `docs/benchmarks/hibrido/`. Para refazer o treino e substituir o pipeline antes dessa avaliação, execute `python -m motor.hibrido_engine`.

## Relatórios

- [Comparativo final](benchmarks/COMPARATIVO_FINAL.md) — explica a arquitetura, os limiares e o resultado de 20 desativações detectadas em 34, com 41 falsos positivos entre 100 controles.
- [Diagnóstico do sinal tabular](../arquivo_ia/benchmarks/diagnostico_sinal/RELATORIO.md) — descreve o treino temporal e a avaliação que fundamentou a escolha da regressão logística.
- [Exemplos de saída](benchmarks/hibrido/exemplos.json) e [métricas do híbrido](benchmarks/hibrido/metricas.json) — mostram os motivos, os encaminhamentos e o desempenho das duas triagens.
- [Dicionário](../dados/benchmarks/DICIONARIO.md) — explica os indicadores, os desfechos observados e as métricas.
- [Arquivo dos experimentos anteriores](../arquivo_ia/README.md) — reúne o histórico dos modelos Laya e os materiais de treino.
