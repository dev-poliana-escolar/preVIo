"""Contrato v2 do Laya para indicadores de churn por cliente."""
import os
from time import perf_counter

import pandas as pd
from typesafe_sdk import Choice, TypeSafeClient

CONTRATO = "churn-v2"
MODELO = "laya-interjato-v3:latest"
OPCOES = ("baixo", "medio", "alto", "dados_insuficientes")
CAMPOS = {
    "early_churn": {
        "outages_per_active_point_30d": "quedas_por_ponto_ativo_30d",
        "outage_rate_change_7d_vs_prior_23d": "tendencia_quedas_7d_vs_23d",
        "sla_breaches_30d": "violacoes_sla_30d",
        "mean_opening_severity_30d": "severidade_media_zabbix_30d",
        "days_since_activation": "dias_desde_ativacao",
        "active_points": "pontos_ativos",
        "outages_7d": "quedas_7d",
        "outages_30d": "quedas_30d",
        "outage_minutes_7d": "minutos_queda_7d",
        "outage_minutes_30d": "minutos_queda_30d",
        "affected_points_7d": "pontos_afetados_7d",
        "affected_points_30d": "pontos_afetados_30d",
        "open_tickets": "chamados_abertos",
        "similar_tickets": "chamados_semelhantes",
        "sla_breaches": "violacoes_sla",
    },
    "revenue_churn": {
        "current_monthly_revenue_brl": "receita_recorrente_atual",
        "previous_monthly_revenue_brl": "receita_recorrente_anterior",
        "revenue_change_brl": "variacao_receita_rs",
        "revenue_change_pct": "variacao_receita_pct",
        "active_points_lost_30d": "pontos_ativos_perdidos_30d",
        "billed_points_lost": "pontos_faturados_perdidos",
        "days_until_contract_end": "dias_ate_fim_vigencia",
        "overdue_balance_brl": "saldo_vencido",
        "max_overdue_days": "dias_atraso_max",
    },
}
QUESTIONS = {
    "early_churn_risk": Choice(
        instructions="Predict effective deactivation within the first 90 days of activation. Unknown/missing differs from zero.",
        criteria={
            "baixo": "No early deactivation, including clients already past 90 days.",
            "medio": "Partial point deactivation within the first 90 days.",
            "alto": "Full contract deactivation within the first 90 days.",
            "dados_insuficientes": "Activation age unavailable.",
        },
    ),
    "revenue_churn_risk": Choice(
        instructions="Predict recurring revenue lost in the next 177 days. Consider service disruptions and arrears.",
        criteria={
            "baixo": "No recurring revenue loss.",
            "medio": "Positive loss below 20 percent of current recurring revenue.",
            "alto": "Positive loss of at least 20 percent of current recurring revenue.",
            "dados_insuficientes": "A loss cannot be quantified relative to current recurring revenue.",
        },
    ),
}


def criar_cliente(base_url: str | None = None) -> TypeSafeClient:
    return TypeSafeClient(
        base_url=base_url or os.environ.get("TYPESAFE_BASE_URL", "http://localhost:11434"),
        api_key=os.environ.get("TYPESAFE_API_KEY", "ollama"),
        model=MODELO,
        timeout=120,
    )


def montar_state(linha) -> dict:
    state = {}
    for grupo, campos in CAMPOS.items():
        state[grupo] = {}
        for nome, coluna in campos.items():
            valor = linha[coluna]
            state[grupo][nome] = "unknown/missing" if pd.isna(valor) else round(float(valor), 2)
    return state


def avaliar_cliente(linha, cliente: TypeSafeClient) -> dict:
    """Classifica as duas dimensões em uma chamada. Falhas do SDK são propagadas."""
    state = montar_state(linha)
    inicio = perf_counter()
    resposta = cliente.system_one(state=state, questions=QUESTIONS)
    latencia = (perf_counter() - inicio) * 1000
    riscos = {}
    probabilidades = {}
    scores = []
    motivos = {}
    for pergunta, resposta_choice in resposta.choices.items():
        if pergunta not in QUESTIONS:
            continue
        escolha = resposta_choice.choice
        probs = resposta_choice.probabilities
        if escolha not in OPCOES or set(probs) != set(OPCOES):
            raise ValueError(f"Resposta incompatível com o contrato em {pergunta}")
        riscos[pergunta] = escolha
        probabilidades[pergunta] = probs
        grupo = pergunta.removesuffix("_risk")
        motivos[pergunta] = {
            "criterio_da_classe": QUESTIONS[pergunta].criteria[escolha],
            "indicadores": {coluna: state[grupo][campo] for campo, coluna in CAMPOS[grupo].items()},
        }
        if escolha != "dados_insuficientes":
            scores.append(50 * probs["medio"] + 100 * probs["alto"])
    if riscos.keys() != QUESTIONS.keys():
        raise ValueError("Resposta incompleta do Laya")

    acoes = []
    for pergunta, acao in (
        ("early_churn_risk", "Revisar incidentes e chamados com Suporte"),
        ("revenue_churn_risk", "Revisar faturamento, vigência e cobranças com Financeiro"),
    ):
        if riscos[pergunta] in ("medio", "alto"):
            acoes.append(acao)
    if "dados_insuficientes" in riscos.values():
        acoes.append("Verificar a cobertura dos dados para as dimensões sem avaliação")
    return {
        "cliente_id": int(linha["cliente_id"]),
        **riscos,
        "probabilidades": probabilidades,
        "score_risco": round(max(scores, default=0.0), 2),
        "motivos": motivos,
        "acao_sugerida": ". ".join(acoes) if acoes else "Manter acompanhamento de rotina",
        "origem": MODELO,
        "latencia_ms": round(latencia, 2),
    }
