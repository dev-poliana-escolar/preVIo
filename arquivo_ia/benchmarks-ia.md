# Reprodução de experimentos e benchmarks de IA

O [README principal](../README.md) cobre a execução do sistema. Esta pasta reúne ferramentas executadas à parte e os artefatos históricos. Os relatórios e a leitura das métricas estão no [índice de benchmarks](../docs/benchmarks/README.md).

| Caminho | Uso |
| --- | --- |
| [`scripts/validar_features.py`](scripts/validar_features.py) | Valida os indicadores do híbrido e o corte temporal. |
| [`scripts/diagnostico_sinal.py`](scripts/diagnostico_sinal.py) | Compara regressão logística e floresta aleatória em cortes históricos. |
| [`scripts/benchmark_hibrido.py`](scripts/benchmark_hibrido.py) | Mede o híbrido com regras e com Laya na mesma amostra. |
| [`scripts/benchmark_laya.py`](scripts/benchmark_laya.py) e [`metricas_benchmark.py`](scripts/metricas_benchmark.py) | Avaliam Laya base, V2 e V3. O módulo de métricas também serve ao híbrido. |
| [`scripts/gerar_dataset_treino.py`](scripts/gerar_dataset_treino.py) e [`gerar_dataset_treino_v3.py`](scripts/gerar_dataset_treino_v3.py) | Geram os conjuntos de treino e validação históricos de V2 e V3. |
| [`scripts/laya_engine_v1.py`](scripts/laya_engine_v1.py) e [`laya_engine.py`](scripts/laya_engine.py) | Guardam os contratos históricos usados pelo base/V2 e pelo V3, respectivamente. |
| [`notebooks/`](notebooks/) e [`modelfiles/`](modelfiles/) | Guardam o treino em Colab, a exportação GGUF e a configuração para importar V2 e V3 no Ollama. |
| [`benchmarks/`](benchmarks/) | Guarda JSONs de Laya base, V2 e V3 e CSVs do diagnóstico tabular. Os JSONs do híbrido ficam em [docs/benchmarks/hibrido/](../docs/benchmarks/hibrido/). |
| [`interjato-churn/`](interjato-churn/) | Guarda o [protótipo de teste local](../docs/prototipo_interjato_churn.md) com um cliente fictício. |

## Validar os indicadores e reproduzir o híbrido

Execute os comandos na raiz do repositório em um ambiente Python 3.12 com as dependências instaladas.

```sh
python -m pip install -r requirements.txt
python -m arquivo_ia.scripts.validar_features
```

O validador usa as planilhas de `dados/`. Para gerar e inspecionar os indicadores no corte da [amostra congelada](../dados/benchmarks/amostra.json), chame `consolidar_clientes` de [`motor/features.py`](../motor/features.py):

```sh
python - <<'PY'
from conectores.fontes import FonteArquivos
from motor.features import consolidar_clientes

dados = FonteArquivos("dados").carregar_tudo()
indicadores = consolidar_clientes(dados, "2026-03-02 12:00:00")
print(indicadores.head().to_string(index=False))
PY
```

O treino abaixo grava em `modelos/hibrido_logistica.joblib` e substitui o pipeline versionado. Pule o treino para medir o pipeline já disponível. O diagnóstico e o benchmark atualizam os CSVs e JSONs nos diretórios indicados na tabela.

```sh
python -m motor.hibrido_engine
python -m arquivo_ia.scripts.diagnostico_sinal
python -m arquivo_ia.scripts.benchmark_hibrido
```

Para medir a triagem online no benchmark híbrido, inicie `ollama serve` em outro terminal e rode `ollama pull laya` antes do benchmark. O endereço padrão é `http://127.0.0.1:11434` e pode ser configurado em `TYPESAFE_BASE_URL`. Em caso de falha, a origem registra o fallback para regras.

## Reproduzir Laya base, V2 e V3

Com o ambiente acima ativo, gere os conjuntos históricos:

```sh
python -m arquivo_ia.scripts.gerar_dataset_treino
python -m arquivo_ia.scripts.gerar_dataset_treino_v3
```

1. Abra o [notebook V2](notebooks/treino_laya_colab.ipynb) no Colab com GPU T4 e envie `train.jsonl` e `val.jsonl` gerados em `arquivo_ia/dados_treino/`.
2. Para V3, abra o [notebook V3](notebooks/treino_laya_colab_v3.ipynb) com GPU T4 e envie os dois arquivos de `arquivo_ia/dados_treino_v3/`.
3. Execute as células de cada notebook em ordem, até a exportação. Baixe `laya-interjato-v2.gguf` e `laya-interjato-v3.gguf` e coloque-os em `arquivo_ia/modelfiles/`, ao lado dos respectivos Modelfiles.
4. Com o Ollama local em execução, carregue os três modelos e rode os benchmarks a partir da raiz:

```sh
ollama pull laya
ollama create laya-interjato-v2 -f arquivo_ia/modelfiles/Modelfilev2
ollama create laya-interjato-v3 -f arquivo_ia/modelfiles/Modelfilev3
python -m arquivo_ia.scripts.benchmark_laya
python -m arquivo_ia.scripts.benchmark_laya --model laya-interjato-v2
python -m arquivo_ia.scripts.benchmark_laya --model laya-interjato-v3
```

Cada benchmark usa a amostra congelada e escreve na subpasta `baseline/`, `v2/` ou `v3/` de `arquivo_ia/benchmarks/`. Para gravar uma rodada em outro local, copie a amostra como `amostra.json` nesse diretório e passe `--pasta CAMINHO`.

## Arquivos gerados e ignorados pelo Git

- `.gguf` dos modelos V2 e V3 são recriados pela exportação dos notebooks.
- `.jsonl` de treino e validação são recriados pelos dois geradores.
- `dados/.cache_*.pkl` são caches das planilhas, refeitos automaticamente pelo conector ao carregar as fontes. O pipeline de runtime é o `.joblib` versionado.
