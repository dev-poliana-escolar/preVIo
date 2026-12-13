#motor/comportamento_ativos.py
from conectores.fontes import Fonte
import pandas as pd


def clientes_ativos(fonte: Fonte) -> pd.DataFrame:
    """
    Retorna empresas cujo contrato está ativo.
    """
    empresas = fonte.empresas()

    ativos = empresas[
        empresas["status_contrato"]
        .astype("string")
        .str.strip()
        .str.casefold()
        .eq("ativa")
    ].copy()

    return ativos.sort_values("nome").reset_index(drop=True)


def _filtrar_clientes(
    dados: pd.DataFrame,
    cliente_ids: list
) -> pd.DataFrame:
    """
    Filtra um DataFrame considerando uma lista de IDs de clientes.
    """
    return dados[dados["cliente_id"].isin(cliente_ids)].copy()


def pontos_ativos(fonte: Fonte) -> pd.DataFrame:
    clientes = clientes_ativos(fonte)
    return _filtrar_clientes(
        fonte.pontos(), clientes["cliente_id"].tolist()
    )


def chamados_clientes(fonte: Fonte) -> pd.DataFrame:
    clientes = clientes_ativos(fonte)
    return _filtrar_clientes(
        fonte.chamados(), clientes["cliente_id"].tolist()
    )


def eventos_clientes(fonte: Fonte) -> pd.DataFrame:
    clientes = clientes_ativos(fonte)
    return _filtrar_clientes(
        fonte.eventos(), clientes["cliente_id"].tolist()
    )


def financeiro_clientes(fonte: Fonte) -> tuple[pd.DataFrame, pd.DataFrame]:
    clientes = clientes_ativos(fonte)
    cliente_ids = clientes["cliente_id"].tolist()

    faturamento = _filtrar_clientes(
        fonte.faturamento(), cliente_ids
    )

    titulos = _filtrar_clientes(
        fonte.titulos(), cliente_ids
    )

    return faturamento, titulos