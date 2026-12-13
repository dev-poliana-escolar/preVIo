"""Teste mínimo de decisão local via Ollama /v1/systemone."""
import json
import os
from pathlib import Path
from time import perf_counter

from dotenv import load_dotenv
from typesafe_sdk import (
    Choice,
    TypeSafeAPIConnectionError,
    TypeSafeAPIError,
    TypeSafeAPITimeoutError,
    TypeSafeClient,
    TypeSafeNotFoundError,
)

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
base_url = os.environ.get("TYPESAFE_BASE_URL", "").strip()
api_key = os.environ.get("TYPESAFE_API_KEY", "").strip()
model = os.environ.get("TYPESAFE_DEFAULT_MODEL", "").strip()
if not base_url or not api_key or not model:
    raise SystemExit("Configure TYPESAFE_BASE_URL, TYPESAFE_API_KEY e TYPESAFE_DEFAULT_MODEL no .env")

# Caso fictício. Laya é treinado para inglês; as chaves do resultado ficam em português.
state = (
    "Fictional Grupo Interjato customer EVOS: 5 Zabbix outages in the past 7 days; "
    "3 support tickets reopened in Bitrix24; Omie invoice overdue by 12 days."
)
questions = {
    "risco_cancelamento": Choice(
        instructions="Classify the customer's cancellation risk from the available signals.",
        criteria={
            "baixo": "Few or no negative service, support, or payment signals.",
            "medio": "Some negative signals, but no strong combination of recurring issues.",
            "alto": "Repeated outages or support issues together with overdue payment.",
        },
    )
}

start = perf_counter()
try:
    with TypeSafeClient(base_url=base_url, api_key=api_key, model=model, timeout=60) as client:
        result = client.system_one(state=state, questions=questions)
except TypeSafeAPITimeoutError as exc:
    raise SystemExit("Ollama não respondeu em 60 s. Verifique se o serviço e o modelo estão ativos.") from exc
except TypeSafeAPIConnectionError as exc:
    raise SystemExit(f"Não foi possível conectar ao Ollama em {base_url}. Inicie 'ollama serve'.") from exc
except TypeSafeNotFoundError as exc:
    raise SystemExit(f"Modelo '{model}' não encontrado. Execute 'ollama pull {model}'.") from exc
except TypeSafeAPIError as exc:
    raise SystemExit(f"Ollama retornou HTTP {exc.status_code}; confira a versão e o modelo.") from exc
elapsed_ms = (perf_counter() - start) * 1000
print(json.dumps(result.model_dump(mode="json"), ensure_ascii=False, indent=2))
print(f"Tempo de resposta: {elapsed_ms:.1f} ms")
