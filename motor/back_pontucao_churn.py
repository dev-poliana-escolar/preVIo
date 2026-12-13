#motor/back_pontuacao_churn.py
import pandas as pd

from conectores.fontes import Fonte
from motor import comportamento_cancelados
from motor import pontuacao_churn


def gerar_indicadores_cancelados(fonte: Fonte) -> pd.DataFrame:
    clientes = comportamento_cancelados.clientes_cancelados(fonte)
    cancelamentos = comportamento_cancelados.cancelamentos_clientes(fonte)

    cancelamentos = cancelamentos[
        cancelamentos["tipo"] == "Contrato completo"
    ].sort_values("data")

    resultados = []

    for _, cliente in clientes.iterrows():
        cliente_id = cliente["cliente_id"]

        registros = cancelamentos[
            cancelamentos["cliente_id"] == cliente_id
        ]

        if registros.empty:
            continue

        data_referencia = registros.iloc[0]["data"]

        indicadores = pontuacao_churn.gerar_indicadores(
            fonte=fonte,
            cliente_id=cliente_id,
            data_referencia=data_referencia
        )

        resultados.append({
            "cliente_id": cliente_id,
            "data_referencia": data_referencia,
            **indicadores
        })

    if not resultados:
        return pd.DataFrame(columns=["cliente_id", "data_referencia"])

    return pd.DataFrame(resultados)