"""Partições temporais e pipeline tabular do motor híbrido."""
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from motor.features import consolidar_clientes

JANELA = pd.Timedelta(days=177)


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
