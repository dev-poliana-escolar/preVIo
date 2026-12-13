"""Contrato v1 do Laya para indicadores de churn por cliente."""
import os
from time import perf_counter

import pandas as pd
from typesafe_sdk import Choice, TypeSafeClient

CONTRATO = "churn-v1"
MODELO = "laya:latest"
OPCOES = ("baixo", "medio", "alto", "dados_insuficientes")
CAMPOS = {
    "early_churn": {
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
        instructions=(
            "Assess churn in the first 90 days after activation. Apply the first matching "
            "criterion in this order: dados_insuficientes, alto, medio, baixo. Unknown is missing."
        ),
        criteria={
            "baixo": "More than 90 days since activation, or none of the medium or high signals.",
            "medio": "Within 90 days: at least 1 outage in 7 days, 1 open ticket, 1 similar ticket or 1 SLA breach.",
            "alto": "Within 90 days: at least 3 outages or 120 outage minutes in 7 days, 3 open tickets or 2 SLA breaches.",
            "dados_insuficientes": "Activation age is missing, or within 90 days both outage count and open ticket count are missing.",
        },
    ),
    "revenue_churn_risk": Choice(
        instructions=(
            "Assess risk of losing recurring revenue. Apply the first matching criterion in this "
            "order: alto, medio, dados_insuficientes, baixo. Unknown is missing. Negative days "
            "until contract end mean the recorded term has already expired."
        ),
        criteria={
            "baixo": "Revenue change and overdue days are known and no higher risk criterion applies.",
            "medio": "Revenue fell by at least 5 percent, 1 point was lost, term ends in at most 30 days including expired, or arrears are at least 15 days.",
            "alto": "Revenue fell by at least 20 percent, at least 2 billed or active points were lost, or arrears are at least 45 days with positive overdue balance.",
            "dados_insuficientes": "No known high or medium signal and either revenue change percent or overdue days is missing.",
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
        "origem": "laya_base",
        "latencia_ms": round(latencia, 2),
    }
