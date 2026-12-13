"""Indicadores por cliente em horário de Fortaleza e alvos observados pós-corte.

O cadastro completo define o universo de IDs. Para cadastros ainda indisponíveis
no corte, a linha fica sem indicadores. Campos de estado da extração, como
`status_contrato` e `ativo_flag`, não são usados para reconstituir o passado.
"""
from collections.abc import Mapping
import logging

import pandas as pd

from conectores.fontes import FUSO

logger = logging.getLogger(__name__)


def _fim_do_dia(datas: pd.Series) -> pd.Series:
    # Datas do Omie têm precisão de dia; só são observáveis no fim do dia.
    return datas.dt.normalize() + pd.Timedelta(days=1) - pd.Timedelta(nanoseconds=1)


def _indicadores_pontos(pontos: pd.DataFrame, corte: pd.Timestamp) -> pd.DataFrame:
    ativados = pontos.loc[pontos["inicio"].le(corte)].copy()
    ativados["dias_desde_ativacao"] = (corte - ativados["inicio"]).dt.days
    ativados["pontos_ativos"] = ativados["fim"].isna() | ativados["fim"].gt(corte)
    ativados["pontos_ativos_perdidos_30d"] = (
        ativados["fim"].le(corte)
        & ativados["fim"].gt(corte - pd.Timedelta(days=30))
        & ativados["fim"].ge(ativados["inicio"])
    )
    return ativados.groupby("cliente_id").agg(
        dias_desde_ativacao=("dias_desde_ativacao", "max"),
        pontos_ativos=("pontos_ativos", "sum"),
        pontos_ativos_perdidos_30d=("pontos_ativos_perdidos_30d", "sum"),
    )


def _indicadores_zabbix(eventos: pd.DataFrame, corte: pd.Timestamp) -> pd.DataFrame:
    eventos = eventos.loc[eventos["inicio"].le(corte)].copy()
    fim = eventos["fim"].where(eventos["fim"].le(corte), corte)
    base = pd.DataFrame(index=eventos.groupby("cliente_id").size().index)
    for dias in (7, 30):
        inicio_janela = corte - pd.Timedelta(days=dias)
        janela = eventos.loc[fim.gt(inicio_janela) & fim.ge(eventos["inicio"])].copy()
        janela["minutos"] = (
            fim.loc[janela.index] - janela["inicio"].clip(lower=inicio_janela)
        ).dt.total_seconds() / 60
        agregado = janela.groupby("cliente_id").agg(**{
            f"quedas_{dias}d": ("inicio", "size"),
            f"minutos_queda_{dias}d": ("minutos", "sum"),
            f"pontos_afetados_{dias}d": ("ponto_id", "nunique"),
        })
        base = base.join(agregado.reindex(base.index, fill_value=0))
    # A tendência conta aberturas em janelas disjuntas; uma queda longa não conta duas vezes.
    ultimos_30 = eventos[eventos["inicio"].gt(corte - pd.Timedelta(days=30))]
    recentes = ultimos_30["inicio"].gt(corte - pd.Timedelta(days=7))
    inicios = ultimos_30.assign(recente=recentes).groupby("cliente_id")["recente"]
    base["tendencia_quedas_7d_vs_23d"] = (
        inicios.sum() / 7 - (inicios.size() - inicios.sum()) / 23
    ).reindex(base.index, fill_value=0)
    base["severidade_media_zabbix_30d"] = pd.to_numeric(
        ultimos_30.get("severidade", pd.Series(index=ultimos_30.index, dtype=float)), errors="coerce"
    ).groupby(ultimos_30["cliente_id"]).mean()
    return base


def _indicadores_suporte(chamados: pd.DataFrame, corte: pd.Timestamp) -> pd.DataFrame:
    chamados = chamados.loc[chamados["abertura"].le(corte)].copy()
    chamados["aberto"] = chamados["fechamento"].isna() | chamados["fechamento"].gt(corte)
    fim_observado = chamados["fechamento"].where(~chamados["aberto"], corte)
    chamados["violou_sla"] = (
        fim_observado.gt(chamados["prazo_sla"]).astype("boolean").where(chamados["prazo_sla"].notna())
    )
    por_cliente = chamados.groupby("cliente_id")
    indicadores = por_cliente.agg(
        chamados_abertos=("aberto", "sum"),
        chamados_semelhantes=("repetido", "sum"),
    )
    indicadores["violacoes_sla"] = por_cliente["violou_sla"].sum(min_count=1)
    # A violação torna-se observável ao ultrapassar o prazo, mesmo em chamado ainda aberto.
    recente = chamados["prazo_sla"].gt(corte - pd.Timedelta(days=30))
    violacoes = chamados["violou_sla"] & recente
    indicadores["violacoes_sla_30d"] = violacoes.where(chamados["prazo_sla"].notna()).groupby(
        chamados["cliente_id"]
    ).sum(min_count=1)
    return indicadores


def _titulos_conhecidos(titulos: pd.DataFrame, corte: pd.Timestamp) -> pd.DataFrame:
    disponiveis = _fim_do_dia(titulos["emissao"]).le(corte) & _fim_do_dia(titulos["registro"]).le(corte)
    return titulos.loc[disponiveis]


def _indicadores_omie(titulos: pd.DataFrame, corte: pd.Timestamp) -> pd.DataFrame:
    titulos = titulos.dropna(subset=["vencimento"])
    dias = (corte.normalize() - titulos["vencimento"].dt.normalize()).dt.days
    vencido = dias.gt(0) & ~_fim_do_dia(titulos["pagamento"]).le(corte)
    return (
        titulos.assign(saldo_vencido=titulos["valor"].where(vencido, 0),
                       dias_atraso_max=dias.where(vencido, 0))
        .groupby("cliente_id")
        .agg(saldo_vencido=("saldo_vencido", lambda valores: valores.sum(skipna=False)),
             dias_atraso_max=("dias_atraso_max", "max"))
    )


def _indicadores_faturamento(faturamento: pd.DataFrame, titulos: pd.DataFrame,
                             corte: pd.Timestamp) -> pd.DataFrame:
    chave_fiscal = ["cliente_id", "numero_fiscal"]
    documentos_conhecidos = titulos[chave_fiscal].dropna().drop_duplicates()
    mensal = faturamento["periodicidade"].str.strip().str.casefold().eq("mensal")
    elegiveis = faturamento.loc[mensal & faturamento["competencia"].le(corte)]
    com_chave = elegiveis.dropna(subset=chave_fiscal)
    notas = com_chave.merge(
        documentos_conhecidos, on=chave_fiscal, how="left", validate="one_to_one", indicator=True,
    )
    conhecido = notas["_merge"].eq("both")
    logger.info("faturamento → títulos conhecidos no corte: %d notas sem correspondência",
                len(elegiveis) - int(conhecido.sum()))
    notas = notas.loc[conhecido].copy()
    notas["mes"] = notas["competencia"].dt.to_period("M")
    por_mes = notas.groupby(["cliente_id", "mes"])
    totais = por_mes["valor"].sum(min_count=1).unstack("mes")
    # Só há contagem de pontos por nota. Múltiplas notas podem compartilhar pontos.
    pontos = por_mes["pontos_faturados"].first().where(por_mes.size().eq(1)).unstack("mes")
    mes_corte = corte.to_period("M")
    atual = mes_corte if corte >= mes_corte.end_time else mes_corte - 1
    anterior = atual - 1
    indicadores = pd.DataFrame(index=totais.index)
    indicadores["receita_recorrente_atual"] = totais.reindex(columns=[atual])[atual]
    indicadores["receita_recorrente_anterior"] = totais.reindex(columns=[anterior])[anterior]
    receita_anterior = indicadores["receita_recorrente_anterior"]
    indicadores["variacao_receita_rs"] = indicadores["receita_recorrente_atual"] - receita_anterior
    indicadores["variacao_receita_pct"] = (
        100 * indicadores["variacao_receita_rs"] / receita_anterior.where(receita_anterior.ne(0))
    )
    contagens = pontos.reindex(columns=[anterior, atual])
    indicadores["pontos_faturados_perdidos"] = (contagens[anterior] - contagens[atual]).clip(lower=0)

    ultima_competencia = notas.groupby("cliente_id")["mes"].transform("max")
    vigencia = notas.loc[notas["mes"].eq(ultima_competencia)].groupby("cliente_id")["vigencia_fim"].min()
    indicadores["dias_ate_fim_vigencia"] = (vigencia - corte.normalize()).dt.days
    return indicadores


def _alvos_pos_corte(cancelamentos: pd.DataFrame, corte: pd.Timestamp) -> pd.DataFrame:
    total = cancelamentos["tipo"].eq("Contrato completo")
    parcial = cancelamentos["tipo"].eq("Ponto(s) específico(s)")
    posteriores = cancelamentos.loc[cancelamentos["data_efetiva"].gt(corte) & (total | parcial)]
    return (
        posteriores.assign(alvo_cancelamento_total=total, alvo_cancelamento_parcial=parcial)
        .groupby("cliente_id")
        .agg(alvo_cancelamento_total=("alvo_cancelamento_total", "any"),
             alvo_cancelamento_parcial=("alvo_cancelamento_parcial", "any"),
             alvo_qtd_cancelamentos=("data_efetiva", "size"),
             alvo_valor_mensal_impactado=("valor_mensal", lambda valores: valores.sum(skipna=False)))
    )


def consolidar_clientes(dados: Mapping[str, pd.DataFrame], data_corte: pd.Timestamp | str) -> pd.DataFrame:
    """Retorna uma linha por empresa, com indicadores e colunas de validação `alvo_*`.

    Receita usa o faturamento mensal de notas conhecidas nos dois meses
    calendários fechados anteriores. Os alvos cobrem o pós-corte disponível
    na extração. Valor zero sem evento significa ausência de evento observado.
    """
    corte = pd.Timestamp(data_corte)
    if pd.isna(corte):
        raise ValueError("data_corte deve ser um timestamp válido")
    if corte.tzinfo is not None:
        corte = corte.tz_convert(FUSO).tz_localize(None)

    empresas = dados["empresas"].set_index("cliente_id", verify_integrity=True)
    if empresas.index.hasnans:
        raise ValueError("empresas contém cliente_id nulo")
    cadastro_disponivel = empresas["criado_em"].le(corte)
    pontos = dados["pontos"].loc[dados["pontos"]["criado_em"].le(corte)]
    eventos = dados["eventos"].loc[dados["eventos"]["ponto_id"].isin(pontos["ponto_id"])]
    titulos = _titulos_conhecidos(dados["titulos"], corte)

    final = pd.DataFrame({"data_corte": corte}, index=empresas.index)
    for indicadores in (
        _indicadores_pontos(pontos, corte),
        _indicadores_zabbix(eventos, corte),
        _indicadores_suporte(dados["chamados"], corte),
        _indicadores_faturamento(dados["faturamento"], titulos, corte),
        _indicadores_omie(titulos, corte),
    ):
        final = final.join(indicadores, how="left", validate="one_to_one")
    final["quedas_por_ponto_ativo_30d"] = final["quedas_30d"] / final["pontos_ativos"].where(final["pontos_ativos"].gt(0))
    final.loc[~cadastro_disponivel, final.columns.difference(["data_corte"])] = pd.NA

    alvos = _alvos_pos_corte(dados["cancelamentos"], corte)
    alvos = alvos.reindex(final.index, fill_value=0).astype({
        "alvo_cancelamento_total": "bool", "alvo_cancelamento_parcial": "bool",
    })
    return final.join(alvos, how="left", validate="one_to_one").reset_index()
