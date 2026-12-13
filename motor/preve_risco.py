"""Treina e aplica um modelo de risco de cancelamento de contratos."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from conectores.fontes import Fonte, FonteArquivos
from motor.pontuacao_churn import gerar_indicadores

ALVO = "cancelou"
FEATURES = [
    "chamados_recentes",
    "chamados_anteriores",
    "variacao_chamados",
    "chamados_repetidos",
    "indisponibilidade_recente",
    "indisponibilidade_anterior",
    "duracao_indisponibilidade_min",
    "indisponibilidade_nao_resolvida",
    "latencia_recente",
    "latencia_anterior",
    "duracao_latencia_min",
    "oscilacao_recente",
    "oscilacao_anterior",
    "duracao_oscilacao_min",
    "tempo_medio_resolucao_horas",
    "chamados_abertos",
    "chamados_fora_sla",
    "titulos_atrasados",
    "valor_titulos_atrasados",
    "pontos_anteriores",
    "pontos_recentes",
    "variacao_pontos",
]

FATORES = {
    "chamados_recentes": "Chamados recentes",
    "chamados_anteriores": "Histórico de chamados",
    "variacao_chamados": "Aumento de chamados",
    "chamados_repetidos": "Problemas recorrentes",
    "indisponibilidade_recente": "Indisponibilidades recentes",
    "indisponibilidade_anterior": "Histórico de indisponibilidades",
    "duracao_indisponibilidade_min": "Duração das indisponibilidades",
    "indisponibilidade_nao_resolvida": "Indisponibilidades não resolvidas",
    "latencia_recente": "Problemas recentes de latência",
    "latencia_anterior": "Histórico de latência",
    "duracao_latencia_min": "Duração dos problemas de latência",
    "oscilacao_recente": "Oscilações recentes de conexão",
    "oscilacao_anterior": "Histórico de oscilações",
    "duracao_oscilacao_min": "Duração das oscilações",
    "tempo_medio_resolucao_horas": "Tempo de resolução dos chamados",
    "chamados_abertos": "Chamados em aberto",
    "chamados_fora_sla": "Chamados fora do SLA",
    "titulos_atrasados": "Títulos em atraso",
    "valor_titulos_atrasados": "Valor em atraso",
    "pontos_anteriores": "Pontos contratados anteriormente",
    "pontos_recentes": "Pontos contratados atualmente",
    "variacao_pontos": "Variação de pontos contratados",
}


class _FonteCache(Fonte):
    """Reutiliza os DataFrames de métricas ao analisar muitos clientes."""

    def __init__(self, fonte: Fonte):
        self._fonte = fonte
        self._dados = {
            "pontos": fonte.pontos(),
            "chamados": fonte.chamados(),
            "titulos": fonte.titulos(),
            "eventos": fonte.eventos(),
        }

    def empresas(self) -> pd.DataFrame:
        return self._fonte.empresas()

    def pontos(self) -> pd.DataFrame:
        return self._dados["pontos"]

    def chamados(self) -> pd.DataFrame:
        return self._dados["chamados"]

    def cancelamentos(self) -> pd.DataFrame:
        return self._fonte.cancelamentos()

    def faturamento(self) -> pd.DataFrame:
        return self._fonte.faturamento()

    def titulos(self) -> pd.DataFrame:
        return self._dados["titulos"]

    def eventos(self) -> pd.DataFrame:
        return self._dados["eventos"]


def indicadores_cliente(
    fonte: Fonte,
    cliente_id: object,
    data_referencia: object,
    empresa: pd.Series,
) -> dict[str, object]:
    """Calcula os indicadores usados pelo modelo para um cliente."""
    if "cliente_id" not in empresa:
        raise KeyError("A empresa precisa conter cliente_id.")
    if empresa["cliente_id"] != cliente_id:
        raise ValueError("O cliente_id não corresponde à empresa informada.")
    indicadores = gerar_indicadores(fonte, cliente_id, data_referencia)
    return {feature: indicadores[feature] for feature in FEATURES}


def _data_corte_atual(fonte: Fonte) -> pd.Timestamp:
    """Usa a observação operacional mais recente como corte dos dados."""
    datas = []
    for dados, coluna in (
        (fonte.chamados(), "abertura"),
        (fonte.eventos(), "inicio"),
    ):
        if coluna not in dados:
            raise KeyError(f"A coluna {coluna} não existe na fonte.")
        datas.append(pd.to_datetime(dados[coluna], errors="coerce").max())

    datas_validas = [data for data in datas if not pd.isna(data)]
    if not datas_validas:
        raise ValueError(
            "Não foi possível determinar a data de corte; informe "
            "data_referencia explicitamente."
        )
    return pd.Timestamp(max(datas_validas))


def gerar_dados_treinamento(
    fonte: Fonte,
    data_referencia: object | None = None,
) -> pd.DataFrame:
    """Monta exemplos históricos de cancelamento e de contratos ativos.

    Para cancelados, os indicadores são calculados na primeira solicitação
    de cancelamento completo. Ativos são avaliados no mesmo corte de dados.
    """
    fonte_metricas = _FonteCache(fonte)
    empresas = fonte.empresas()
    cancelamentos = fonte.cancelamentos()
    colunas_empresa = {"cliente_id", "nome", "status_contrato"}
    colunas_cancelamento = {"cliente_id", "tipo", "data"}
    faltantes_empresa = colunas_empresa - set(empresas.columns)
    faltantes_cancelamento = colunas_cancelamento - set(cancelamentos.columns)
    if faltantes_empresa:
        raise KeyError(f"Colunas ausentes em empresas: {sorted(faltantes_empresa)}")
    if faltantes_cancelamento:
        raise KeyError(
            f"Colunas ausentes em cancelamentos: {sorted(faltantes_cancelamento)}"
        )

    status = empresas["status_contrato"].astype("string").str.strip().str.casefold()
    canceladas = empresas[status.eq("cancelada")].copy()
    ativas = empresas[status.eq("ativa")].copy()

    pedidos_completos = cancelamentos[
        cancelamentos["tipo"]
        .astype("string")
        .str.strip()
        .str.casefold()
        .eq("contrato completo")
    ].dropna(subset=["data"]).sort_values("data")
    pedidos_completos = pedidos_completos.drop_duplicates(
        "cliente_id", keep="first"
    )
    data_cancelamento = pedidos_completos.set_index("cliente_id")["data"]

    if data_referencia is None:
        corte = _data_corte_atual(fonte_metricas)
    else:
        corte = pd.to_datetime(data_referencia, errors="coerce")
        if pd.isna(corte):
            raise ValueError("Data de referência inválida.")
        corte = pd.Timestamp(corte)

    registros = []
    for _, empresa in canceladas.iterrows():
        cliente_id = empresa["cliente_id"]
        if cliente_id not in data_cancelamento.index:
            continue
        data_cancelou = data_cancelamento.loc[cliente_id]
        registro = {
            "cliente_id": cliente_id,
            "empresa": empresa["nome"],
            **indicadores_cliente(
                fonte_metricas, cliente_id, data_cancelou, empresa
            ),
            ALVO: 1,
        }
        registros.append(registro)

    for _, empresa in ativas.iterrows():
        cliente_id = empresa["cliente_id"]
        registro = {
            "cliente_id": cliente_id,
            "empresa": empresa["nome"],
            **indicadores_cliente(fonte_metricas, cliente_id, corte, empresa),
            ALVO: 0,
        }
        registros.append(registro)

    return pd.DataFrame(registros, columns=["cliente_id", "empresa", *FEATURES, ALVO])


def treinar(dados: pd.DataFrame) -> Pipeline:
    """Treina a regressão logística com features e o alvo `cancelou`."""
    faltantes = (set(FEATURES) | {ALVO}) - set(dados.columns)
    if faltantes:
        raise KeyError(f"Colunas ausentes para treinamento: {sorted(faltantes)}")
    if dados[ALVO].isna().any():
        raise ValueError("O alvo cancelou não pode conter valores ausentes.")

    y = dados[ALVO]
    classes = set(y.unique())
    if not classes.issubset({0, 1}) or len(classes) != 2:
        raise ValueError("O treinamento requer exemplos das classes 0 e 1.")

    x = dados[FEATURES].replace([np.inf, -np.inf], np.nan)
    modelo = Pipeline(
        steps=[
            ("imputacao", SimpleImputer(strategy="median", keep_empty_features=True)),
            ("escala", StandardScaler()),
            ("classificador", LogisticRegression(max_iter=1000, random_state=0)),
        ]
    )
    modelo.fit(x, y.astype(int))
    return modelo


def _faixa(probabilidade: float) -> str:
    if probabilidade >= 0.7:
        return "Alto"
    if probabilidade >= 0.4:
        return "Médio"
    return "Baixo"


def _motivos(
    modelo: Pipeline,
    valores: pd.DataFrame,
) -> list[dict[str, object]]:
    """Retorna até três contribuições positivas em log-odds padronizados."""
    transformador = Pipeline(modelo.steps[:-1])
    valores_escalados = transformador.transform(valores)
    coeficientes = modelo.named_steps["classificador"].coef_[0]
    contribuicoes = valores_escalados[0] * coeficientes
    motivos = []
    for indice in np.argsort(contribuicoes)[::-1]:
        peso = float(contribuicoes[indice])
        if peso <= 0:
            continue
        feature = FEATURES[indice]
        direcao = "acima" if valores_escalados[0][indice] >= 0 else "abaixo"
        motivos.append({
            "fator": FATORES[feature],
            "descricao": f"{FATORES[feature]} está {direcao} do padrão da base.",
            "valor": float(valores.iloc[0][feature])
            if pd.notna(valores.iloc[0][feature])
            else None,
            "peso": peso,
        })
        if len(motivos) == 3:
            break
    return motivos


def _resultado_ativos(
    modelo: Pipeline,
    empresas: pd.DataFrame,
    indicadores: list[dict[str, object]],
) -> pd.DataFrame:
    if not indicadores:
        return pd.DataFrame(
            columns=[
                "cliente_id",
                "empresa",
                "probabilidade",
                "probabilidade_percentual",
                "faixa",
                "motivos",
            ]
        )
    if "nome" in empresas.columns:
        coluna_empresa = "nome"
    elif "empresa" in empresas.columns:
        coluna_empresa = "empresa"
    else:
        raise KeyError("A fonte precisa conter a coluna nome ou empresa.")

    dados = pd.DataFrame(indicadores, columns=FEATURES).replace(
        [np.inf, -np.inf], np.nan
    )
    probabilidades = modelo.predict_proba(dados)[:, 1]
    resultado = []
    for indice, probabilidade in enumerate(probabilidades):
        valores = dados.iloc[[indice]]
        resultado.append({
            "cliente_id": empresas.iloc[indice]["cliente_id"],
            "empresa": empresas.iloc[indice][coluna_empresa],
            "probabilidade": float(probabilidade),
            "probabilidade_percentual": float(probabilidade * 100),
            "faixa": _faixa(float(probabilidade)),
            "motivos": _motivos(modelo, valores),
        })
    return (
        pd.DataFrame(resultado)
        .sort_values("probabilidade", ascending=False)
        .reset_index(drop=True)
    )


def prever_ativos(
    fonte: Fonte,
    modelo: Pipeline,
    data_referencia: object,
) -> pd.DataFrame:
    """Prevê o risco de cancelamento somente para contratos ativos."""
    empresas = fonte.empresas()
    fonte_metricas = _FonteCache(fonte)
    status = empresas["status_contrato"].astype("string").str.strip().str.casefold()
    ativas = empresas[status.eq("ativa")].reset_index(drop=True)
    indicadores = [
        indicadores_cliente(
            fonte_metricas,
            empresa["cliente_id"],
            data_referencia,
            empresa,
        )
        for _, empresa in ativas.iterrows()
    ]
    return _resultado_ativos(modelo, ativas, indicadores)


def gerar_analise_risco(
    fonte: Fonte | None = None,
    data_referencia: object | None = None,
) -> pd.DataFrame:
    """Treina e analisa contratos ativos.

    `probabilidade` é a saída `predict_proba` (0 a 1) e `peso` nos motivos
    representa contribuição positiva em log-odds padronizados, não percentual.
    """
    if fonte is None:
        fonte = FonteArquivos(Path(__file__).resolve().parents[1] / "dados")

    dados_treinamento = gerar_dados_treinamento(fonte, data_referencia)
    modelo = treinar(dados_treinamento)
    ativos = dados_treinamento[dados_treinamento[ALVO].eq(0)].reset_index(drop=True)
    indicadores = ativos[FEATURES].to_dict(orient="records")
    return _resultado_ativos(modelo, ativos, indicadores)
