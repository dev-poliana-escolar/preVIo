# Motor híbrido de risco de cancelamento

A regressão logística combina indicadores de operação, suporte, contrato e faturamento para ordenar clientes pelo risco de desativação em 177 dias. O score vai de 0 a 100. A faixa média começa em 30 e a alta em 50. O score serve para priorização e precisa de calibração para ser interpretado como probabilidade de cancelamento.

Depois do cálculo, a triagem escolhe a área responsável e sugere uma ação. O modo padrão usa regras locais. O modo opcional usa `laya:latest` para a triagem de risco médio ou alto. Ambos usam o mesmo score. Clientes de risco baixo seguem para Monitoramento.

Veja o [fluxo das planilhas ao JSON para o Qwen](fluxo_motor_hibrido.md) para consultar o diagrama, os tempos por etapa e o contrato de saída.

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

## Reproduzir o benchmark

O [guia de reprodução](../arquivo_ia/README.md) reúne os comandos para validar indicadores, treinar o pipeline e comparar as duas triagens.

## Relatórios

- [Comparativo final](benchmarks/comparativo_final_motores.md) — explica a arquitetura, os limiares e o resultado de 20 desativações detectadas em 34, com 41 falsos positivos entre 100 controles.
- [Diagnóstico do sinal tabular](benchmarks/diagnostico_sinal_tabular.md) — descreve o treino temporal e a avaliação que fundamentou a escolha da regressão logística.
- [Exemplos de saída](benchmarks/hibrido/exemplos.json) e [métricas do híbrido](benchmarks/hibrido/metricas.json) — mostram os motivos, os encaminhamentos e o desempenho das duas triagens.
- [Dicionário](benchmarks/dicionario_benchmarks.md) — explica os indicadores, os desfechos observados e as métricas.
- [Arquivo dos experimentos anteriores](../arquivo_ia/README.md) — reúne o histórico dos modelos Laya e os materiais de treino.
