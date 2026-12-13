#motor/comportamento_cancelados.py
from conectores.fontes import Fonte
import pandas as pd


def clientes_cancelados(fonte: Fonte) -> pd.DataFrame:
    """
    Retorna empresas cujo contrato está cancelado.
    """
    empresas = fonte.empresas()

    cancelados = empresas[
        empresas["status_contrato"]
        .astype("string")
        .str.strip()
        .str.casefold()
        .eq("cancelada")
    ].copy()

    return cancelados.sort_values("nome").reset_index(drop=True)


def _filtrar_clientes(
    dados: pd.DataFrame,
    cliente_ids: list
) -> pd.DataFrame:
    """
    Filtra um DataFrame considerando uma lista de IDs de clientes.
    """
    return dados[dados["cliente_id"].isin(cliente_ids)].copy()


def pontos_cancelados(fonte: Fonte) -> pd.DataFrame:
    """
    Retorna os pontos pertencentes aos clientes cancelados.
    """
    clientes = clientes_cancelados(fonte)
    pontos = fonte.pontos()

    return _filtrar_clientes(pontos, clientes["cliente_id"].tolist())


def cancelamentos_clientes(fonte: Fonte) -> pd.DataFrame:
    """
    Retorna os registros de cancelamento dos clientes cancelados.
    """
    clientes = clientes_cancelados(fonte)
    cancelamentos = fonte.cancelamentos()

    return _filtrar_clientes(
        cancelamentos,
        clientes["cliente_id"].tolist()
    )


def chamados_clientes(fonte: Fonte) -> pd.DataFrame:
    """
    Retorna os chamados de suporte dos clientes cancelados.
    """
    clientes = clientes_cancelados(fonte)
    chamados = fonte.chamados()

    return _filtrar_clientes(
        chamados,
        clientes["cliente_id"].tolist()
    )


def eventos_clientes(fonte: Fonte) -> pd.DataFrame:
    """
    Retorna os eventos de monitoramento dos clientes cancelados.
    """
    clientes = clientes_cancelados(fonte)
    eventos = fonte.eventos()

    return _filtrar_clientes(
        eventos,
        clientes["cliente_id"].tolist()
    )


def financeiro_clientes(fonte: Fonte) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Retorna faturamentos e títulos financeiros dos clientes cancelados.
    """
    clientes = clientes_cancelados(fonte)
    cliente_ids = clientes["cliente_id"].tolist()

    faturamento = _filtrar_clientes(
        fonte.faturamento(),
        cliente_ids
    )

    titulos = _filtrar_clientes(
        fonte.titulos(),
        cliente_ids
    )

    return faturamento, titulos