#motor/pontuacao_churn.py
import pandas as pd
import numpy as np

from conectores.fontes import Fonte
import pandas as pd



def definir_periodos(data_referencia):
    data_referencia = pd.to_datetime(data_referencia, errors="coerce")

    if pd.isna(data_referencia):
        raise ValueError("Data de referência inválida.")

    inicio_recente = data_referencia - pd.Timedelta(days=90)
    inicio_anterior = inicio_recente - pd.Timedelta(days=90)

    return inicio_anterior, inicio_recente, data_referencia


def filtrar_cliente(dados, cliente_id):
    if "cliente_id" not in dados.columns:
        raise KeyError("A coluna cliente_id não existe na fonte.")

    return dados[dados["cliente_id"] == cliente_id].copy()


def filtrar_periodo(dados, coluna_data, inicio, fim):
    if coluna_data not in dados.columns:
        raise KeyError(f"A coluna {coluna_data} não existe na fonte.")

    return dados[
        (dados[coluna_data] >= inicio) &
        (dados[coluna_data] <= fim)
    ].copy()

def metricas_chamados(fonte: Fonte, cliente_id, data_referencia):
    chamados = filtrar_cliente(fonte.chamados(), cliente_id)

    inicio_anterior, inicio_recente, data_referencia = definir_periodos(
        data_referencia
    )

    recentes = filtrar_periodo(
        chamados, "abertura", inicio_recente, data_referencia
    )

    anteriores = chamados[
        (chamados["abertura"] >= inicio_anterior) &
        (chamados["abertura"] < inicio_recente)
    ]

    total_recentes = len(recentes)
    total_anteriores = len(anteriores)

    # não inventa percentual quando a base é zero.
    variacao = (
        (total_recentes - total_anteriores) / total_anteriores
        if total_anteriores > 0 else None
    )

    return {
        "chamados_recentes": total_recentes,
        "chamados_anteriores": total_anteriores,
        "variacao_chamados": variacao,
        "chamados_repetidos": int(recentes["repetido"].sum())
    }


def metricas_eventos(fonte: Fonte, cliente_id, data_referencia):
    eventos = filtrar_cliente(fonte.eventos(), cliente_id)

    inicio_anterior, inicio_recente, data_referencia = definir_periodos(
        data_referencia
    )

    recentes = filtrar_periodo(
        eventos, "inicio", inicio_recente, data_referencia
    )

    anteriores = eventos[
        (eventos["inicio"] >= inicio_anterior) &
        (eventos["inicio"] < inicio_recente)
    ]

    def resumir_eventos(dados, tipo):
        selecionados = dados[
            dados["tipo"].str.contains(tipo, case=False, na=False)
        ]

        return {
            "quantidade": len(selecionados),
            "duracao_min": selecionados["duracao_min"].sum(),
            "nao_resolvidos": int(selecionados["fim"].isna().sum())
        }

    indis_recente = resumir_eventos(recentes, "indisponibilidade")
    indis_anterior = resumir_eventos(anteriores, "indisponibilidade")

    lat_recente = resumir_eventos(recentes, "latência|latencia")
    lat_anterior = resumir_eventos(anteriores, "latência|latencia")

    osc_recente = resumir_eventos(recentes, "oscilação|oscilacao")
    osc_anterior = resumir_eventos(anteriores, "oscilação|oscilacao")

    return {
        "indisponibilidade_recente": indis_recente["quantidade"],
        "indisponibilidade_anterior": indis_anterior["quantidade"],
        "duracao_indisponibilidade_min": indis_recente["duracao_min"],
        "indisponibilidade_nao_resolvida": indis_recente["nao_resolvidos"],

        "latencia_recente": lat_recente["quantidade"],
        "latencia_anterior": lat_anterior["quantidade"],
        "duracao_latencia_min": lat_recente["duracao_min"],

        "oscilacao_recente": osc_recente["quantidade"],
        "oscilacao_anterior": osc_anterior["quantidade"],
        "duracao_oscilacao_min": osc_recente["duracao_min"]
    }


def metricas_resolucao(fonte: Fonte, cliente_id, data_referencia):
    chamados = filtrar_cliente(fonte.chamados(), cliente_id)

    _, inicio_recente, data_referencia = definir_periodos(
        data_referencia
    )

    recentes = filtrar_periodo(
        chamados, "abertura", inicio_recente, data_referencia
    )

    resolvidos = recentes.dropna(subset=["fechamento"]).copy()

    resolvidos["tempo_resolucao_horas"] = (
        resolvidos["fechamento"] - resolvidos["abertura"]
    ).dt.total_seconds() / 3600

    # Um chamado resolvido depois do prazo ou ainda aberto
    # após o prazo é considerado fora do SLA.
    fora_sla_fechados = (
        resolvidos["prazo_sla"].notna() &
        (resolvidos["fechamento"] > resolvidos["prazo_sla"])
    )

    fora_sla_abertos = (
        recentes["fechamento"].isna() &
        recentes["prazo_sla"].notna() &
        (recentes["prazo_sla"] < data_referencia)
    )

    return {
        "tempo_medio_resolucao_horas":
            resolvidos["tempo_resolucao_horas"].mean(),

        "chamados_abertos": int(recentes["fechamento"].isna().sum()),

        "chamados_fora_sla":
            int(fora_sla_fechados.sum() + fora_sla_abertos.sum())
    }


def metricas_financeiras(fonte: Fonte, cliente_id, data_referencia):
    titulos = filtrar_cliente(fonte.titulos(), cliente_id)

    _, inicio_recente, data_referencia = definir_periodos(
        data_referencia
    )

    recentes = titulos[
        (titulos["vencimento"] >= inicio_recente) &
        (titulos["vencimento"] <= data_referencia)
    ].copy()

    vencidos = recentes["vencimento"] < data_referencia

    nao_pago_na_data = (
        recentes["pagamento"].isna() |
        (recentes["pagamento"] > data_referencia)
    )

    pago_atrasado = (
        recentes["pagamento"].notna() &
        (recentes["pagamento"] <= data_referencia) &
        (recentes["pagamento"] > recentes["vencimento"])
    )

    atrasados = recentes[
        (vencidos & nao_pago_na_data) | pago_atrasado
    ]

    return {
        "titulos_atrasados": len(atrasados),
        "valor_titulos_atrasados": atrasados["valor"].sum()
    }


def metricas_pontos(fonte: Fonte, cliente_id, data_referencia):
    pontos = filtrar_cliente(fonte.pontos(), cliente_id)

    _, inicio_recente, data_referencia = definir_periodos(
        data_referencia
    )

    pontos_anteriores = pontos[
        (pontos["inicio"] <= inicio_recente) &
        (
            pontos["fim"].isna() |
            (pontos["fim"] > inicio_recente)
        )
    ]

    pontos_recentes = pontos[
        (pontos["inicio"] <= data_referencia) &
        (
            pontos["fim"].isna() |
            (pontos["fim"] > data_referencia)
        )
    ]

    total_anterior = len(pontos_anteriores)
    total_recente = len(pontos_recentes)

    return {
        "pontos_anteriores": total_anterior,
        "pontos_recentes": total_recente,
        "variacao_pontos": total_recente - total_anterior
    }


def gerar_indicadores(fonte: Fonte, cliente_id, data_referencia):
    indicadores = {
        **metricas_chamados(fonte, cliente_id, data_referencia),
        **metricas_eventos(fonte, cliente_id, data_referencia),
        **metricas_resolucao(fonte, cliente_id, data_referencia),
        **metricas_financeiras(fonte, cliente_id, data_referencia),
        **metricas_pontos(fonte, cliente_id, data_referencia)
    }

    return indicadores
