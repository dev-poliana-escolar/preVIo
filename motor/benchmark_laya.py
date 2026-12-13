"""Avalia modelos Laya na mesma amostra de churn."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from random import Random
from statistics import mean
from tempfile import NamedTemporaryFile
from urllib.parse import quote
from urllib.request import urlopen

import pandas as pd
from typesafe_sdk import TypeSafeClient

from motor import laya_engine, laya_engine_v1
from motor.laya_engine_v1 import CAMPOS, MODELO
from motor.preve_risco import preparar_base_clientes

CORTE = "2026-03-02 12:00:00"
SEED = 20260302
POSITIVOS = 34
NEGATIVOS = 100
OLLAMA_LOCAL = "http://127.0.0.1:11434"
PASTA_PADRAO = Path(__file__).resolve().parents[1] / "docs/benchmarks"


def _gravar(caminho: Path, dados: dict | list[dict]) -> None:
    # A troca atômica preserva o último checkpoint completo se a execução parar.
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=caminho.parent, delete=False) as arquivo:
        temporario = Path(arquivo.name)
        try:
            json.dump(dados, arquivo, ensure_ascii=False, indent=2, allow_nan=False)
            arquivo.write("\n")
            arquivo.flush()
            temporario.replace(caminho)
        finally:
            temporario.unlink(missing_ok=True)


def _amostra(caminho: Path) -> dict:
    if caminho.exists():
        return json.loads(caminho.read_text(encoding="utf-8"))

    base = preparar_base_clientes(CORTE).set_index("cliente_id")
    evento = base["alvo_cancelamento_total"] | base["alvo_cancelamento_parcial"]
    ativos = sorted(base.index[~evento & base["pontos_ativos"].gt(0)].tolist())
    positivos = sorted(base.index[evento].tolist())
    if len(positivos) != POSITIVOS:
        raise ValueError(f"Esperados {POSITIVOS} clientes com desativação, encontrados {len(positivos)}")
    ids = sorted(positivos + Random(SEED).sample(ativos, NEGATIVOS))
    features = [coluna for grupo in CAMPOS.values() for coluna in grupo.values()]
    alvos = ["alvo_cancelamento_total", "alvo_cancelamento_parcial", "alvo_valor_mensal_impactado"]
    linhas = base.loc[ids, features + alvos].reset_index()
    amostra = {
        "data_corte": CORTE,
        "fuso": "America/Fortaleza",
        "seed": SEED,
        "criterio_controle": "Ponto ativo no corte e sem desativação efetiva posterior observada",
        "clientes": json.loads(linhas.to_json(orient="records", double_precision=15)),
    }
    _gravar(caminho, amostra)
    return amostra


def _json_ollama(endpoint: str) -> dict:
    with urlopen(f"{OLLAMA_LOCAL}/api/{endpoint}", timeout=10) as resposta:
        return json.load(resposta)


def _inferir(amostra: dict, amostra_path: Path, caminho: Path, modelo: str) -> dict:
    tag = next((m for m in _json_ollama("tags")["models"] if m["name"] == modelo), None)
    if tag is None:
        raise ValueError(f"Modelo local {modelo} ausente")
    motor = laya_engine if modelo.split(":")[0] == "laya-interjato-v3" else laya_engine_v1
    linhas = amostra["clientes"]
    if motor is laya_engine:
        # Reconstituir apenas os indicadores novos; IDs, alvos e features originais vêm do JSON.
        base = preparar_base_clientes(amostra["data_corte"]).set_index("cliente_id")
        colunas = {c for campos in motor.CAMPOS.values() for c in campos.values()}
        novos = sorted(colunas - linhas[0].keys())
        extras = json.loads(base.loc[[r["cliente_id"] for r in linhas], novos].to_json(
            orient="records", double_precision=15))
        linhas = [dict(r, **e) for r, e in zip(linhas, extras, strict=True)]
    metadados = {
        "contrato": motor.CONTRATO,
        "modelo": modelo,
        "modelo_digest": tag["digest"],
        "ollama": _json_ollama("version")["version"],
        "amostra_sha256": hashlib.sha256(amostra_path.read_bytes()).hexdigest(),
        "motor_sha256": hashlib.sha256(Path(motor.__file__).read_bytes()).hexdigest(),
    }
    if motor is laya_engine:
        metadados["states_sha256"] = hashlib.sha256(json.dumps([motor.montar_state(r) for r in linhas], sort_keys=True).encode()).hexdigest()
    checkpoint = {"metadados": metadados, "clientes": {}}
    if caminho.exists():
        checkpoint = json.loads(caminho.read_text(encoding="utf-8"))
        if checkpoint["metadados"] != metadados:
            raise ValueError("Checkpoint incompatível com a amostra, contrato ou modelo atual")

    resultados = checkpoint["clientes"]
    pendentes = [linha for linha in linhas if str(linha["cliente_id"]) not in resultados]
    total = len(amostra["clientes"])
    print(f"Checkpoint: {len(resultados)}/{total} clientes concluídos.", flush=True)
    if pendentes:
        with TypeSafeClient(
            base_url=OLLAMA_LOCAL,
            api_key=os.environ.get("TYPESAFE_API_KEY", "ollama"),
            model=modelo,
            timeout=120,
        ) as cliente:
            for linha in pendentes:
                resultado = motor.avaliar_cliente(linha, cliente)
                if modelo != MODELO:
                    resultado["origem"] = modelo
                resultados[str(resultado["cliente_id"])] = resultado
                _gravar(caminho, checkpoint)
                if len(resultados) % 10 == 0 or len(resultados) == total:
                    print(f"Inferência: {len(resultados)}/{total}", flush=True)
    return resultados


def _metricas(linhas: list[dict], alertas: list[bool]) -> dict:
    reais = [linha["alvo_cancelamento_total"] or linha["alvo_cancelamento_parcial"] for linha in linhas]
    tp = sum(real and alerta for real, alerta in zip(reais, alertas, strict=True))
    fp = sum(not real and alerta for real, alerta in zip(reais, alertas, strict=True))
    fn = sum(reais) - tp
    tn = len(reais) - sum(reais) - fp
    capturado = sum(linha["alvo_valor_mensal_impactado"] or 0
                    for linha, real, alerta in zip(linhas, reais, alertas, strict=True) if real and alerta)
    return {
        "vp": tp, "fp": fp, "fn": fn, "vn": tn,
        "recall": tp / (tp + fn) if tp + fn else None,
        "precisao": tp / (tp + fp) if tp + fp else None,
        "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None,
        "taxa_falsos_positivos": fp / (fp + tn) if fp + tn else None,
        "impacto_mensal_capturado_brl": round(capturado, 2),
    }


def _relatorio(amostra: dict, resultados: dict) -> dict:
    linhas = amostra["clientes"]
    avaliacoes = [resultados[str(linha["cliente_id"])] for linha in linhas]
    perguntas = ("early_churn_risk", "revenue_churn_risk")
    latencias = pd.Series([r["latencia_ms"] for r in avaliacoes])
    alertas = {p: [r[p] == "alto" for r in avaliacoes] for p in perguntas}
    alertas["combinado"] = [any(par) for par in zip(*(alertas[p] for p in perguntas), strict=True)]
    sem_dados = {p: [r[p] == "dados_insuficientes" for r in avaliacoes] for p in perguntas}
    pares = list(zip(*(sem_dados[p] for p in perguntas), strict=True))
    acima_90 = [r for linha, r in zip(linhas, avaliacoes, strict=True)
                if linha["dias_desde_ativacao"] is not None and linha["dias_desde_ativacao"] > 90]
    return {
        "clientes": len(linhas),
        "positivos": sum(linha["alvo_cancelamento_total"] or linha["alvo_cancelamento_parcial"] for linha in linhas),
        "regra_alerta": "Classe alto na dimensão avaliada, ou em pelo menos uma dimensão no combinado",
        "impacto_mensal_observado_brl": round(sum(linha["alvo_valor_mensal_impactado"] or 0 for linha in linhas), 2),
        "latencia_ms": {"media": round(mean(latencias), 2), "p95": round(float(latencias.quantile(0.95)), 2)},
        "classes": {p: {classe: sum(r[p] == classe for r in avaliacoes)
                        for classe in ("baixo", "medio", "alto", "dados_insuficientes")} for p in perguntas},
        "dados_insuficientes": {**{p: sum(lista) for p, lista in sem_dados.items()},
                                "ao_menos_uma_dimensao": sum(map(any, pares)),
                                "ambas_dimensoes": sum(map(all, pares))},
        "early_churn_acima_90_dias": {
            "clientes": len(acima_90),
            "alto": sum(r["early_churn_risk"] == "alto" for r in acima_90),
        },
        "metricas": {nome: _metricas(linhas, sinais) for nome, sinais in alertas.items()},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pasta", type=Path, help="Pasta personalizada com amostra e saídas")
    parser.add_argument("--model", default=MODELO, help="Nome ou tag do modelo local no Ollama")
    args = parser.parse_args()
    modelo = args.model if ":" in args.model.rsplit("/", 1)[-1] else f"{args.model}:latest"
    rodada = {"laya-interjato-v2:latest": "v2", "laya-interjato-v3:latest": "v3"}.get(modelo, "baseline")
    pasta = args.pasta or PASTA_PADRAO / rodada
    pasta.mkdir(parents=True, exist_ok=True)
    amostra_path = (args.pasta or PASTA_PADRAO / "baseline") / "amostra.json"
    if modelo != MODELO and not amostra_path.is_file():
        parser.error(f"A amostra congelada precisa existir em {amostra_path}")
    sufixo = "" if modelo == MODELO else f"_{quote(modelo.removesuffix(':latest'), safe='')}"
    amostra = _amostra(amostra_path)
    resultados = _inferir(amostra, amostra_path, pasta / f"resultados{sufixo}.json", modelo)
    relatorio = _relatorio(amostra, resultados)
    _gravar(pasta / f"metricas{sufixo}.json", relatorio)
    print(json.dumps(relatorio, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
