"""Gera os JSONL churn-v2. Execute com python -m arquivo_ia.scripts.gerar_dataset_treino_v3."""
import json
from collections import Counter
from pathlib import Path
from random import Random

import pandas as pd

from arquivo_ia.scripts.laya_engine import CONTRATO, OPCOES, QUESTIONS, montar_state
from conectores.fontes import FonteArquivos
from motor.features import consolidar_clientes

PASTA_ARQUIVO = Path(__file__).resolve().parents[1]
RAIZ = PASTA_ARQUIVO.parent
SAIDA = PASTA_ARQUIVO / "dados_treino_v3"
HORIZONTE = pd.Timedelta(days=177)
EARLY, REVENUE = QUESTIONS
PERGUNTAS = {k: v.model_dump(mode="json", exclude_none=True) for k, v in QUESTIONS.items()}
AUSENTE = "dados_insuficientes"


def rotular(idade, eventos_precoces, perda, receita):
    early = "baixo"
    if pd.isna(idade):
        early = AUSENTE
    elif "Contrato completo" in eventos_precoces:
        early = "alto"
    elif "Ponto(s) específico(s)" in eventos_precoces:
        early = "medio"
    if pd.isna(perda) or (perda > 0 and (pd.isna(receita) or receita <= 0)):
        revenue = AUSENTE
    elif perda <= 0:
        revenue = "baixo"
    else:
        revenue = "alto" if perda >= 0.2 * receita else "medio"
    return {EARLY: early, REVENUE: revenue}


def historico(dados, corte, ids):
    fim = corte + HORIZONTE
    eventos = dados["cancelamentos"]
    eventos = eventos[eventos.tipo.isin(["Contrato completo", "Ponto(s) específico(s)"])
                      & eventos.data_efetiva.gt(corte) & eventos.data_efetiva.le(fim)]
    grupos = dict(tuple(eventos.groupby("cliente_id")))
    pontos = dados["pontos"]
    ativacoes = pontos[pontos.criado_em.le(corte) & pontos.inicio.le(corte)].groupby("cliente_id").inicio.min()
    base = consolidar_clientes({**dados, "cancelamentos": eventos.iloc[:0]}, corte)
    registros = []
    for linha in base[base.cliente_id.isin(ids) & base.pontos_ativos.gt(0)].to_dict("records"):
        cid = linha["cliente_id"]
        futuros = grupos.get(cid, eventos.iloc[:0])
        limite = ativacoes[cid] + pd.Timedelta(days=90)
        precoces = futuros.loc[futuros.data_efetiva.le(limite), "tipo"]
        perda = futuros.valor_mensal.sum(skipna=False)
        registros.append({
            "state": montar_state(linha), "questions": PERGUNTAS,
            "expected": rotular(linha["dias_desde_ativacao"], precoces.tolist(), perda,
                                linha["receita_recorrente_atual"]),
            "metadata": {"contrato": CONTRATO, "origem": "historico", "cliente_id": cid,
                         "data_corte": corte.isoformat(), "fim_horizonte": fim.isoformat(),
                         "cancelou": not futuros.empty},
        })
    return registros


def sinteticos(reais, rng):
    """Recombina perfis inteiros do treino, preservando tamanho da frota e relações entre indicadores."""
    conhecidos = [r for r in reais if isinstance(r["state"]["early_churn"]["outages_30d"], float)]
    quedas = pd.Series([r["state"]["early_churn"]["outages_30d"] for r in conhecidos])
    q25, q75 = quedas.quantile([.25, .75])
    jovens = [r for r in reais if r["state"]["early_churn"]["days_since_activation"] < 90]
    criados = []
    for i in range(len(reais) // 7):  # no máximo 12,5% do treino final
        tipo = ("controle_muitas_quedas", "positivo_sutil", "precoce_parcial",
                "precoce_total", "cobertura_incompleta")[i % 5]
        positivo = tipo != "controle_muitas_quedas"
        candidatos = [r for r in reais if r["metadata"]["cancelou"] == positivo
                      and (not positivo or r["expected"][REVENUE] in ("medio", "alto"))]
        # Distribuir os poucos exemplos positivos entre as duas magnitudes observadas.
        if tipo in ("positivo_sutil", "precoce_parcial"):
            classe = ("medio", "alto")[(i // 5) % 2]
            candidatos = [r for r in candidatos if r["expected"][REVENUE] == classe] or candidatos
        financeiro = rng.choice(candidatos)
        frota = financeiro["state"]["early_churn"]["active_points"]
        pool = [r for r in conhecidos if r["state"]["early_churn"]["active_points"] == frota]
        if tipo == "controle_muitas_quedas":
            pool = [r for r in pool if r["state"]["early_churn"]["outages_30d"] >= max(1, q75)]
        elif tipo == "positivo_sutil":
            pool = [r for r in pool if r["state"]["early_churn"]["outages_30d"] <= q25]
        if not pool:
            continue
        operacional = rng.choice(pool)
        op = operacional["state"]["early_churn"].copy()
        fin = financeiro["state"]["revenue_churn"].copy()
        idade = financeiro["state"]["early_churn"]["days_since_activation"]
        early = financeiro["expected"][EARLY]
        revenue = financeiro["expected"][REVENUE]
        fontes = [financeiro, operacional]
        evento_dias = None
        if tipo.startswith("precoce_"):
            jovem = rng.choice(jovens)
            fontes.append(jovem)
            idade = int(jovem["state"]["early_churn"]["days_since_activation"])
            evento_dias = rng.randint(1, 90 - idade)
            early = "alto" if tipo == "precoce_total" else "medio"
            if tipo == "precoce_total":
                revenue = "alto"  # cenário de perda integral da recorrência
        if tipo == "cobertura_incompleta":
            if (i // 5) % 3 != 0:
                idade = "unknown/missing"
                early = AUSENTE
            if (i // 5) % 3 != 1:
                revenue = AUSENTE
                for campo in ("current_monthly_revenue_brl", "revenue_change_brl", "revenue_change_pct"):
                    fin[campo] = "unknown/missing"
        op["days_since_activation"] = idade
        criados.append({"state": {"early_churn": op, "revenue_churn": fin}, "questions": PERGUNTAS,
                        "expected": {EARLY: early, REVENUE: revenue},
                        "metadata": {"origem": "sintetico", "contrato": CONTRATO, "cenario": tipo,
                                     "dias_ate_evento_simulado": evento_dias, "cancelou": positivo,
                                     "ids_origem": [r["metadata"]["cliente_id"] for r in fontes]}})
    return criados


def main():
    congelada = json.loads((RAIZ / "dados/benchmarks/amostra.json").read_text())
    corte = pd.Timestamp(congelada["data_corte"])
    excluidos = {r["cliente_id"] for r in congelada["clientes"]}
    assert len(excluidos) == 134
    dados = FonteArquivos(RAIZ / "dados").carregar_tudo()
    ids = sorted(set(dados["empresas"].cliente_id) - excluidos)
    rng = Random(20260302)
    rng.shuffle(ids)
    nv = len(ids) // 3
    treino = historico(dados, corte - pd.Timedelta(days=367), ids[nv:])
    val = historico(dados, corte - pd.Timedelta(days=184), ids[:nv])
    sintet = sinteticos(treino, rng)
    assert {"controle_muitas_quedas", "positivo_sutil"} <= {r["metadata"]["cenario"] for r in sintet}
    treino.extend(sintet)
    rng.shuffle(treino)
    SAIDA.mkdir(exist_ok=True)
    for nome, linhas, permitidos in (("train", treino, ids[nv:]), ("val", val, ids[:nv])):
        assert linhas
        permitidos = set(permitidos)
        caminho = SAIDA / f"{nome}.jsonl"
        tmp = caminho.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8") as f:
            for r in linhas:
                m = r["metadata"]
                usados = m["ids_origem"] if m["origem"] == "sintetico" else [m["cliente_id"]]
                assert set(usados) <= permitidos and not excluidos.intersection(usados)
                assert set(r["expected"]) == set(QUESTIONS) and set(r["expected"].values()) <= set(OPCOES)
                f.write(json.dumps(r, ensure_ascii=False, allow_nan=False) + "\n")
        tmp.replace(caminho)
        print(nome, len(linhas), Counter(r["metadata"]["origem"] for r in linhas))
        for q in QUESTIONS:
            print(q, {c: sum(r["expected"][q] == c for r in linhas) for c in OPCOES})


if __name__ == "__main__":
    main()
