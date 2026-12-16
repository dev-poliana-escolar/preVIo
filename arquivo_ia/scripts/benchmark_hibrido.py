"""Execute na raiz com python -m arquivo_ia.scripts.benchmark_hibrido depois de treinar o motor."""
import hashlib
import json
from collections import Counter
from functools import partial
from statistics import mean

import joblib
import pandas as pd
from sklearn.metrics import auc, precision_recall_curve, roc_auc_score

from arquivo_ia.hibrido_laya_online import avaliar_cliente_laya, cliente_laya
from arquivo_ia.scripts.metricas_benchmark import _gravar, _metricas
from conectores.fontes import FonteArquivos
from motor.features import consolidar_clientes
from motor.hibrido_engine import AMOSTRA, MODELO, RAIZ, avaliar_cliente

SAIDA = RAIZ / "docs/benchmarks/hibrido"
HASH_AMOSTRA = "f6561b8f0bee60ec5415168880665d096a75085764f005cc1f987692051aa9b6"


def main():
    raw = AMOSTRA.read_bytes()
    if hashlib.sha256(raw).hexdigest() != HASH_AMOSTRA:
        raise ValueError("A amostra difere da usada nos benchmarks anteriores")
    amostra = json.loads(raw)
    linhas = amostra["clientes"]
    dados = FonteArquivos(RAIZ / "dados").carregar_tudo()
    empresas = dados["empresas"].set_index("cliente_id", drop=False, verify_integrity=True)
    base = consolidar_clientes(dados, amostra["data_corte"]).set_index("cliente_id", verify_integrity=True)
    pipeline = joblib.load(MODELO)
    SAIDA.mkdir(parents=True, exist_ok=True)
    meta = {"amostra_sha256": HASH_AMOSTRA, "pipeline_sha256": hashlib.sha256(MODELO.read_bytes()).hexdigest(),
            "data_corte": amostra["data_corte"], "clientes": len(linhas)}
    verdade = [r["alvo_cancelamento_total"] or r["alvo_cancelamento_parcial"] for r in linhas]
    metricas = {}
    resultados = {}
    with cliente_laya() as cliente:
        avaliadores = {"regras": avaliar_cliente,
                       "laya": partial(avaliar_cliente_laya, cliente=cliente)}
        for modo, avaliar in avaliadores.items():
            saidas = []
            for linha in linhas:
                id_cliente = linha["cliente_id"]
                entrada = dict(linha, violacoes_sla_30d=base.at[id_cliente, "violacoes_sla_30d"])
                saidas.append(avaliar(entrada, empresas.loc[id_cliente], pipeline))
                if len(saidas) % 25 == 0:
                    print(f"{modo}: {len(saidas)}/{len(linhas)}", flush=True)
            resultados[modo] = saidas
            scores = [r["score_risco"] for r in saidas]
            prec, rec, _ = precision_recall_curve(verdade, scores)
            lat = [r["latencia_ms"] for r in saidas]
            metricas[modo] = {
                **_metricas(linhas, [r["faixa_risco"] == "alto" for r in saidas]),
                "roc_auc": roc_auc_score(verdade, scores), "pr_auc": auc(rec, prec),
                "latencia_ms": {"media": mean(lat), "p95": pd.Series(lat).quantile(.95)},
                "origens": dict(Counter(r["origem"] for r in saidas)),
                "areas": dict(Counter(r["area_responsavel"] for r in saidas)),
            }
    for a, b in zip(resultados["regras"], resultados["laya"], strict=True):
        for chave in ("cliente_id", "score_risco", "faixa_risco", "motivos", "indicadores_resumo"):
            if a[chave] != b[chave]:
                raise ValueError(f"Triagem alterou {chave}")
    for modo, saidas in resultados.items():
        _gravar(SAIDA / f"resultados_{modo}.json", {"metadados": meta, "clientes": saidas})
    _gravar(SAIDA / "metricas.json", {"metadados": meta, **metricas})
    por_id = {modo: {r["cliente_id"]: r for r in saidas} for modo, saidas in resultados.items()}
    exemplos = [por_id["regras"][1982], por_id["laya"][7980], por_id["regras"][2197]]
    _gravar(SAIDA / "exemplos.json", exemplos)
    print(json.dumps(metricas, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
