"""Gera train.jsonl e val.jsonl para o contrato churn-v1."""
import json
from pathlib import Path
from random import Random

import pandas as pd

from arquivo_ia.scripts.benchmark_laya import SEED
from arquivo_ia.scripts.laya_engine_v1 import OPCOES, QUESTIONS, montar_state
from conectores.fontes import FonteArquivos
from motor.features import consolidar_clientes
from motor.preve_risco import PASTA_DADOS

SAIDA = Path(__file__).resolve().parents[1] / "dados_treino"
HORIZONTE = pd.Timedelta(days=27)
EARLY, REVENUE = QUESTIONS
PERGUNTAS = {nome: pergunta.model_dump(mode="json", exclude_none=True)
             for nome, pergunta in QUESTIONS.items()}
AUSENTE = "dados_insuficientes"


def _rotular(linha, eventos, ativacao):
    idade = linha["dias_desde_ativacao"]

    def acima(campo, limite):
        valor = linha[campo]
        return pd.notna(valor) and valor >= limite

    if pd.isna(idade):
        early = AUSENTE
    elif idade > 90:
        early = "baixo"
    elif eventos["data_efetiva"].le(ativacao + pd.Timedelta(days=90)).any():
        early = "alto"
    elif pd.isna(linha["quedas_7d"]) and pd.isna(linha["chamados_abertos"]):
        early = AUSENTE
    elif any(acima(campo, limite) for campo, limite in (
        ("quedas_7d", 3), ("minutos_queda_7d", 120), ("chamados_abertos", 3), ("violacoes_sla", 2),
    )):
        early = "alto"
    elif any(acima(campo, 1) for campo in ("quedas_7d", "chamados_abertos", "chamados_semelhantes", "violacoes_sla")):
        early = "medio"
    else:
        early = "baixo"

    if eventos.empty:
        campos_centrais = (linha["variacao_receita_pct"], linha["dias_atraso_max"])
        return early, AUSENTE if any(pd.isna(v) for v in campos_centrais) else "baixo"

    impacto = eventos["valor_mensal"].sum(skipna=False)
    receita = linha["receita_recorrente_atual"]
    if pd.isna(impacto):
        revenue = AUSENTE
    elif impacto <= 0:
        revenue = "baixo"
    elif (eventos["tipo"].eq("Contrato completo").any()
          or (pd.notna(receita) and receita > 0 and impacto >= receita * 0.20)
          or ((pd.isna(receita) or receita <= 0) and impacto >= 1000)):
        revenue = "alto"
    else:
        revenue = "medio"
    return early, revenue


def _registro(linha, early, revenue, auditoria):
    return {"state": montar_state(linha), "questions": PERGUNTAS,
            "expected": {EARLY: early, REVENUE: revenue}, "metadata": auditoria}


def _historico(dados, corte, clientes):
    fim = corte + HORIZONTE
    canc = dados["cancelamentos"]
    base = consolidar_clientes({**dados, "cancelamentos": canc.iloc[:0]}, corte)
    base = base.loc[base["cliente_id"].isin(clientes) & base["pontos_ativos"].gt(0)]
    futuros = canc.loc[canc["data_efetiva"].gt(corte) & canc["data_efetiva"].le(fim)
                       & canc["tipo"].isin(["Contrato completo", "Ponto(s) específico(s)"])]
    por_cliente = dict(tuple(futuros.groupby("cliente_id")))
    pontos = dados["pontos"]
    ativacoes = pontos.loc[pontos["criado_em"].le(corte) & pontos["inicio"].le(corte)].groupby("cliente_id")["inicio"].min()
    for linha in base.to_dict(orient="records"):
        cliente = linha["cliente_id"]
        rotulos = _rotular(linha, por_cliente.get(cliente, futuros.iloc[:0]), ativacoes[cliente])
        yield _registro(linha, *rotulos, {
            "origem": "historico", "cliente_id": cliente, "data_corte": str(corte), "fim_horizonte": str(fim),
        })


def _sintetico(rng, early, revenue):
    idade = rng.randint(91, 1800) if early == "baixo" and rng.random() < .8 else rng.randint(10, 90)
    intenso = idade > 90 or early == "alto"
    quedas = rng.randint(3, 7) if intenso else int(early == "medio")
    chamados = rng.randint(1, 4) if intenso else rng.randint(0, quedas)
    pontos = rng.randint(2, 14)
    anterior = rng.randint(1200, 34000)
    variacao = {"baixo": rng.randint(-4, 3), "medio": rng.randint(-18, -5),
                "alto": rng.randint(-45, -20), AUSENTE: None}[revenue]
    atual = round(anterior * (1 + variacao / 100), 2) if variacao is not None else None
    atraso = rng.randint(0, 12) if revenue != "alto" else rng.randint(45, 75)
    linha = {
        "dias_desde_ativacao": idade, "pontos_ativos": pontos,
        "quedas_7d": quedas, "quedas_30d": quedas + rng.randint(0, 4),
        "minutos_queda_7d": quedas * rng.randint(15, 70),
        "pontos_afetados_7d": min(quedas, pontos), "chamados_abertos": chamados,
        "chamados_semelhantes": rng.randint(0, chamados), "violacoes_sla": rng.randint(0, chamados),
        "receita_recorrente_atual": atual, "receita_recorrente_anterior": anterior,
        "variacao_receita_rs": None if atual is None else atual - anterior,
        "variacao_receita_pct": variacao, "pontos_ativos_perdidos_30d": int(revenue == "alto"),
        "pontos_faturados_perdidos": int(revenue == "alto"), "dias_ate_fim_vigencia": rng.randint(45, 420),
        "saldo_vencido": round(anterior * rng.uniform(.1, .7), 2) if atraso else 0,
        "dias_atraso_max": atraso,
    }
    linha["minutos_queda_30d"] = linha["minutos_queda_7d"] + (linha["quedas_30d"] - quedas) * rng.randint(10, 60)
    linha["pontos_afetados_30d"] = min(linha["quedas_30d"], pontos)
    if early == AUSENTE:
        for campo in ("quedas_7d", "quedas_30d", "pontos_afetados_7d", "pontos_afetados_30d",
                      "minutos_queda_7d", "minutos_queda_30d", "chamados_abertos"):
            linha[campo] = None
    if revenue == AUSENTE:
        linha["saldo_vencido"] = linha["dias_atraso_max"] = None
    if early != AUSENTE and revenue != AUSENTE and rng.random() < .5:
        linha[rng.choice(("pontos_afetados_30d", "chamados_semelhantes", "dias_ate_fim_vigencia"))] = None
    return _registro(linha, early, revenue, {"origem": "sintetico"})


def _distribuicao(linhas):
    return {pergunta: {classe: sum(r["expected"][pergunta] == classe for r in linhas) for classe in OPCOES}
            for pergunta in QUESTIONS}


def main():
    amostra = json.loads((PASTA_DADOS / "benchmarks/amostra.json").read_text())
    corte_teste = pd.Timestamp(amostra["data_corte"])
    ids_teste = {linha["cliente_id"] for linha in amostra["clientes"]}
    rng = Random(SEED)
    dados = FonteArquivos(PASTA_DADOS).carregar_tudo()
    candidatos = sorted(set(dados["empresas"]["cliente_id"]) - ids_teste)
    ids_val = set(rng.sample(candidatos, len(candidatos) * 2 // 5))
    ids_treino = set(candidatos) - ids_val
    cortes = [corte_teste - pd.Timedelta(days=dias) for dias in (90, 60, 30)]
    if cortes[-1] + HORIZONTE >= corte_teste or cortes[1] + HORIZONTE >= cortes[-1]:
        raise ValueError("Os horizontes precisam terminar antes da próxima partição")

    treino = [r for corte in cortes[:2] for r in _historico(dados, corte, ids_treino)]
    val = list(_historico(dados, cortes[-1], ids_val))
    reais_treino = len(treino)
    dist = _distribuicao(treino)
    meta = max(max(contagens.values()) for contagens in dist.values()) + 40
    faltantes = []
    for contagens in dist.values():
        classes = [classe for classe in OPCOES for _ in range(meta - contagens[classe])]
        rng.shuffle(classes)
        faltantes.append(classes)
    treino.extend(_sintetico(rng, a, b) for a, b in zip(*faltantes, strict=True))
    rng.shuffle(treino)

    ids_reais = [{r["metadata"]["cliente_id"] for r in parte if r["metadata"]["origem"] == "historico"}
                 for parte in (treino, val)]
    if ids_reais[0] & ids_reais[1] or any(ids & ids_teste for ids in ids_reais):
        raise ValueError("Cliente compartilhado entre partições")
    states_teste = {json.dumps(montar_state(linha), sort_keys=True) for linha in amostra["clientes"]}
    if any(json.dumps(r["state"], sort_keys=True) in states_teste for r in treino + val):
        raise ValueError("State congelado encontrado nas partições")
    if not val or any(pd.Timestamp(r["metadata"]["fim_horizonte"]) >= corte_teste for r in treino + val
                      if r["metadata"]["origem"] == "historico"):
        raise ValueError("Validação vazia ou horizonte sobreposto ao teste")

    SAIDA.mkdir(exist_ok=True)
    for nome, linhas, historicos in (("train", treino, reais_treino), ("val", val, len(val))):
        caminho = SAIDA / f"{nome}.jsonl"
        with caminho.open("w", encoding="utf-8") as arquivo:
            for linha in linhas:
                arquivo.write(json.dumps(linha, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n")
        print(json.dumps({"arquivo": caminho.name, "total": len(linhas), "historicos": historicos,
                          "sinteticos": len(linhas) - historicos, "classes": _distribuicao(linhas)}, ensure_ascii=False))
    print(f"Teste congelado: {len(ids_teste)} IDs excluídos, zero IDs ou states compartilhados.")


if __name__ == "__main__":
    main()
