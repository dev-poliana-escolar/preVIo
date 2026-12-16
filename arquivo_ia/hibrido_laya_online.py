"""Triagem experimental do híbrido via Laya em um Ollama online."""
import os
from time import perf_counter

from typesafe_sdk import Choice, RetryPolicy, TypeSafeClient, TypeSafeError

from motor.hibrido_engine import PROPOSTAS, avaliar_cliente, encaminhamento

PERGUNTA = {"abordagem": Choice(instructions="Select the retention approach supported by the observed reasons.",
    criteria={"Suporte": "Review service quality, incidents or support tickets.",
              "Comercial": "Review contract scope, renewal or account needs.",
              "Financeiro": "Review billing, overdue amounts or payment timing."})}


def cliente_laya():
    return TypeSafeClient(base_url=os.getenv("TYPESAFE_BASE_URL", "http://127.0.0.1:11434"),
                          api_key=os.getenv("TYPESAFE_API_KEY", "ollama"), model="laya:latest",
                          timeout=30, retry=RetryPolicy(max_retries=0))


def avaliar_cliente_laya(linha, empresa, pipeline, *, cliente=None):
    """Reusa a avaliação oficial e experimenta outra triagem para médio e alto risco."""
    inicio = perf_counter()
    resultado = avaliar_cliente(linha, empresa, pipeline)
    if resultado["faixa_risco"] == "baixo":
        return resultado

    state = {campo: resultado[campo] for campo in ("score_risco", "motivos", "segmento")}
    try:
        if cliente is None:
            with cliente_laya() as local:
                resposta = local.system_one(state=state, questions=PERGUNTA)
        else:
            resposta = cliente.system_one(state=state, questions=PERGUNTA)
        area = resposta.choices["abordagem"].choice
        if area not in PROPOSTAS:
            raise ValueError("Abordagem fora do catálogo")
    except (TypeSafeError, KeyError, ValueError):
        resultado["origem"] = "logistica+regras_fallback"
    else:
        resultado.update(encaminhamento(area, resultado["segmento"]))
        resultado["origem"] = "logistica+laya:latest"

    resultado["latencia_ms"] = round((perf_counter() - inicio) * 1000, 3)
    return resultado
