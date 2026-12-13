"""Execute com python -m motor.diagnostico_sinal para reproduzir as tabelas."""
import json
from pathlib import Path

import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (auc, f1_score, precision_recall_curve, precision_score,
                             recall_score, roc_auc_score)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from conectores.fontes import FonteArquivos
from motor.features import consolidar_clientes

RAIZ = Path(__file__).resolve().parents[1]
SAIDA = RAIZ / "docs/benchmarks/diagnostico_sinal"
JANELA = pd.Timedelta(days=177)
SEED = 20260302


def perfil(teste, colunas):
    registros = []
    for coluna in colunas:
        valores = teste[coluna]
        linha = {"feature": coluna}
        for alvo, nome in [(True, "cancel"), (False, "controle")]:
            grupo = valores[teste.alvo == alvo]
            linha[f"mediana_{nome}"] = grupo.median()
            linha[f"media_{nome}"] = grupo.mean()
            linha[f"cobertura_{nome}"] = grupo.notna().mean()
        ok = valores.notna()
        efeito = 0.0
        if teste.alvo[ok].nunique() == 2:
            efeito = 2 * roc_auc_score(teste.alvo[ok], valores[ok]) - 1
        linha["efeito_com_cobertura"] = efeito * linha["cobertura_cancel"] * linha["cobertura_controle"]
        registros.append(linha)
    return pd.DataFrame(registros).sort_values("efeito_com_cobertura", key=abs, ascending=False)


def preparar_particoes(amostra, fonte):
    corte = pd.Timestamp(amostra["data_corte"])
    teste = pd.DataFrame(amostra["clientes"]).set_index("cliente_id")
    colunas = [c for c in teste if not c.startswith("alvo_")]
    teste["alvo"] = teste.alvo_cancelamento_parcial | teste.alvo_cancelamento_total
    assert teste.index.is_unique and teste.pontos_ativos.gt(0).all() and len(teste) == 134 and teste.alvo.sum() == 34
    dados = fonte.carregar_tudo()
    eventos = dados["cancelamentos"]
    eventos = eventos[eventos.tipo.isin(["Contrato completo", "Ponto(s) específico(s)"])]
    def positivos(inicio):
        data = eventos.data_efetiva
        return eventos.loc[(data > inicio) & (data <= inicio + JANELA), "cliente_id"]

    assert (teste.index.isin(positivos(corte)) == teste.alvo).all()
    partes = []
    cortes = []
    for distancia in (367, 184):
        inicio = corte - pd.Timedelta(days=distancia)
        base = consolidar_clientes({**dados, "cancelamentos": eventos.iloc[:0]}, inicio)
        base = base.set_index("cliente_id")
        base["alvo"] = base.index.isin(positivos(inicio))
        base = base.loc[~base.index.isin(teste.index) & base.pontos_ativos.gt(0)]
        partes.append(base)
        cortes.append(dict(corte=inicio, fim=inicio + JANELA, linhas=len(base), positivos=base.alvo.sum()))
    return pd.concat(partes), teste, colunas, cortes


def pipeline_tabular(estimador):
    return make_pipeline(SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True),
                         StandardScaler(), estimador)


def regressao_logistica():
    return LogisticRegression(class_weight="balanced", max_iter=2000)


def main():
    amostra = json.loads((RAIZ / "docs/benchmarks/baseline/amostra.json").read_text())
    treino, teste, colunas, cortes = preparar_particoes(amostra, FonteArquivos(RAIZ / "dados", usar_cache=False))
    modelos = {
        "Logística": regressao_logistica(),
        "Floresta": RandomForestClassifier(n_estimators=300, min_samples_leaf=5,
                                           class_weight="balanced", random_state=SEED, n_jobs=2),
    }
    importancia = {}
    resultados = []
    for nome, estimador in modelos.items():
        modelo = pipeline_tabular(estimador)
        modelo.fit(treino[colunas], treino.alvo)
        prob = modelo.predict_proba(teste[colunas])[:, 1]
        alerta = prob >= 0.5
        prec, rec, _ = precision_recall_curve(teste.alvo, prob)
        resultados.append(dict(modelo=nome, roc_auc=roc_auc_score(teste.alvo, prob),
                               pr_auc=auc(rec, prec), recall=recall_score(teste.alvo, alerta),
                               precisao=precision_score(teste.alvo, alerta, zero_division=0),
                               f1=f1_score(teste.alvo, alerta), alertas=sum(alerta),
                               vp=sum(alerta & teste.alvo)))
        perm = permutation_importance(modelo, teste[colunas], teste.alvo, scoring="roc_auc",
                                      n_repeats=10, random_state=SEED)
        importancia[nome] = pd.Series(perm.importances_mean, index=colunas)
    SAIDA.mkdir(parents=True, exist_ok=True)
    for arquivo, tabela in [("perfil", perfil(teste, colunas)), ("cortes", pd.DataFrame(cortes)),
                            ("metricas", pd.DataFrame(resultados)),
                            ("importancia", pd.DataFrame(importancia).rename_axis("feature").reset_index())]:
        tabela.to_csv(SAIDA / f"{arquivo}.csv", index=False)
    print(f"{len(treino)} exemplos históricos de {treino.index.nunique()} clientes. Saída em {SAIDA}")


if __name__ == "__main__":
    main()
