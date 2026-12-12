"""
motor/mensagem.py
=================
Gera a mensagem empática ao cliente (US2 - CA3/CA4/CA5).

Regras de segurança do desenho:
  * NUNCA é chamada automaticamente: só quando o usuário clica no botão.
  * Nada é enviado: o texto volta para uma caixa editável (revisão humana).
  * O LLM só ESCREVE o texto. Quem decide o conteúdo é o motor de regras,
    que entrega um "contexto" estruturado (sem nota/índice de risco).
  * Se o Ollama estiver fora do ar, demorar, ou responder algo inadequado,
    usamos um modelo de texto (template) pronto. O usuário é avisado da origem.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/api/generate")
OLLAMA_MODELO = os.getenv("OLLAMA_MODELO", "qwen2.5:1.5b")
OLLAMA_TIMEOUT = int(os.getenv("OLLAMA_TIMEOUT", "90"))

# Como cada fator é dito AO CLIENTE
FRASE_CLIENTE = {
    "indisp_pt": "instabilidades e quedas no serviço",
    "eventos_pt": "oscilações na qualidade da conexão",
    "sla_pt": "atendimentos que levaram mais tempo do que o combinado",
    "chamados_pt": "a necessidade de abrir vários chamados recentemente",
    "repetidos_pt": "ter precisado reabrir o mesmo problema",
    "atraso": "pendências financeiras em aberto",
    "vigencia": "a renovação do contrato que se aproxima",
    "parcial": "a revisão de alguns pontos do seu contrato",
}
# Palavras que NÃO podem aparecer na mensagem
PROIBIDAS = re.compile(r"cancel|risco|índice|indice|score|churn|probabilidade", re.I)


def montar_contexto(detalhe: dict) -> dict:
    """Extrai do detalhe do cliente só o que a mensagem precisa."""
    rec = detalhe["recomendacao"]
    ids = [e["fator"] for e in detalhe["evidencias"] if e["status"] == "ocorrencia"][:3]
    return {
        "cliente": detalhe["nome"],
        "equipe": rec["equipe"],
        "assuntos": [FRASE_CLIENTE[i] for i in ids if i in FRASE_CLIENTE],
        "fator_principal": ids[0] if ids else None,
    }


def _prompt(ctx: dict) -> str:
    assuntos = "; ".join(ctx["assuntos"]) or "o acompanhamento da sua conta"
    return (
        "Você é um profissional de relacionamento da Interjato, empresa de tecnologia de Natal/RN.\n"
        "Escreva UMA mensagem curta (até 110 palavras), em português do Brasil, para o responsável pelo cliente "
        f"'{ctx['cliente']}'.\n"
        f"Assuntos a abordar com cuidado: {assuntos}.\n"
        "Regras: tom empático e profissional; reconheça o transtorno sem culpar o cliente; "
        "ofereça uma conversa para entender a situação e apresentar um plano; "
        "NÃO invente prazos, descontos, valores ou promessas; "
        "NÃO use as palavras cancelamento, risco ou índice; "
        f"assine como 'Equipe {ctx['equipe']} - Grupo Interjato'.\n"
        "Escreva só a mensagem, começando por 'Olá'."
    )


def _modelo_pronto(ctx: dict) -> str:
    """Fallback determinístico (sempre funciona, mesmo sem IA)."""
    assuntos = ctx["assuntos"]
    if assuntos:
        corpo = ("Acompanhando a sua conta, percebemos " + ", ".join(assuntos[:-1])
                 + (" e " if len(assuntos) > 1 else "") + assuntos[-1] + ". "
                 "Sabemos que isso pode ter causado transtorno à sua operação e queremos ajudar.")
    else:
        corpo = "Passando para saber como está a sua experiência com os nossos serviços."
    return (
        f"Olá, equipe {ctx['cliente']}!\n\n{corpo}\n\n"
        "Gostaríamos de conversar com você para entender como está a situação e apresentar "
        "um plano de ação. Qual o melhor dia e horário para falarmos?\n\n"
        f"Atenciosamente,\nEquipe {ctx['equipe']} - Grupo Interjato"
    )


def _chamar_ollama(prompt: str) -> str:
    corpo = json.dumps({
        "model": OLLAMA_MODELO, "prompt": prompt, "stream": False,
        "options": {"temperature": 0.4, "num_predict": 260},
    }).encode()
    req = urllib.request.Request(OLLAMA_URL, data=corpo, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=OLLAMA_TIMEOUT) as r:
        return json.loads(r.read())["response"].strip()


def _aceitavel(texto: str) -> bool:
    n = len(texto.split())
    return 25 <= n <= 220 and texto.lower().startswith("olá") and not PROIBIDAS.search(texto)


def gerar_mensagem(detalhe: dict) -> dict:
    """Devolve {'mensagem': str, 'origem': 'ia'|'modelo_pronto', 'aviso': str}."""
    ctx = montar_contexto(detalhe)
    try:
        texto = _chamar_ollama(_prompt(ctx))
        if _aceitavel(texto):
            return {"mensagem": texto, "origem": "ia", "aviso": f"Gerada por IA local ({OLLAMA_MODELO})."}
        motivo = "a resposta da IA não passou na validação"
    except Exception as e:  # Ollama desligado, timeout, JSON inesperado...
        motivo = f"IA indisponível ({type(e).__name__})"
    return {"mensagem": _modelo_pronto(ctx), "origem": "modelo_pronto",
            "aviso": f"Modelo de texto padrão usado: {motivo}."}