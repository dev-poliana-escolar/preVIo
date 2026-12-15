"""Adaptador (ACL) e gerador de mensagens da IA 2 (Ollama/Qwen) sobre a saída da IA 1.

Regras de desenho:
  * Acionamento sob demanda: nunca é chamada na carga inicial do lote.
  * Anti-Corruption Layer (ACL): traduz o contrato de `avaliar_cliente()` sem acoplar
    regras de negócio do motor tabular ao prompt da LLM.
  * Human-in-the-loop: o texto retorna como rascunho para revisão humana (`AVALIAR`)
    antes de qualquer envio ao cliente.
  * Graceful degradation: se o Ollama estiver indisponível, exceder o timeout ou falhar
    na validação de termos proibidos, retorna um modelo determinístico com aviso de origem.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request

_BASE_OLLAMA = os.getenv("TYPESAFE_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_URL = os.getenv("OLLAMA_URL", f"{_BASE_OLLAMA}/api/generate")
OLLAMA_MODELO = os.getenv("OLLAMA_MODELO", "qwen2.5:1.5b")
OLLAMA_TIMEOUT = int(os.getenv("OLLAMA_TIMEOUT", "90"))

# Mapeamento dos indicadores da IA 1 para linguagem empática voltada ao cliente.
FRASES_INDICADORES = (
    ("quedas_30d", "gt0", "instabilidades e quedas recentes no serviço"),
    ("quedas_7d", "gt0", "instabilidades recentes no serviço"),
    ("minutos_queda_30d", "gt0", "períodos de indisponibilidade na operação"),
    ("minutos_queda_7d", "gt0", "períodos de indisponibilidade nos últimos dias"),
    ("violacoes_sla_30d", "gt0", "atendimentos que levaram mais tempo do que o combinado"),
    ("violacoes_sla", "gt0", "atendimentos que levaram mais tempo do que o combinado"),
    ("chamados_repetidos", "gt0", "a necessidade de reabrir chamados de suporte recentes"),
    ("chamados_abertos", "gt0", "solicitações de suporte em andamento"),
    ("pontos_afetados_30d", "gt0", "oscilações em pontos atendidos"),
    ("dias_atraso_maximo", "gt0", "pendências financeiras em aberto"),
    ("saldo_vencido", "gt0", "pendências financeiras em aberto"),
    ("dias_ate_fim_vigencia", "vigencia", "a renovação do contrato que se aproxima"),
    ("pontos_ativos_perdidos_30d", "gt0", "mudanças recentes nos pontos atendidos"),
    ("pontos_faturados_perdidos", "gt0", "ajustes recentes no escopo faturado"),
    ("variacao_receita_rs", "lt0", "adequações recentes no contrato"),
    ("variacao_receita_pct", "lt0", "adequações recentes no contrato"),
)

# Palavras internas proibidas na comunicação enviada ao cliente.
PROIBIDAS = re.compile(r"cancel|risco|índice|indice|score|churn|probabilidade", re.I)


def _sinal_ativo(valor, regra: str) -> bool:
    if valor is None or isinstance(valor, bool):
        return False
    if regra == "gt0":
        return valor > 0
    if regra == "lt0":
        return valor < 0
    if regra == "vigencia":
        return 0 <= valor <= 30
    return False


def montar_contexto(cliente: dict) -> dict:
    """Traduz o payload da IA 1 (`avaliar_cliente`) para o contexto seguro da IA 2."""
    indicadores = cliente.get("indicadores_resumo") or {}
    assuntos = []
    vistos = set()
    for chave, regra, frase in FRASES_INDICADORES:
        if _sinal_ativo(indicadores.get(chave), regra) and frase not in vistos:
            vistos.add(frase)
            assuntos.append(frase)
        if len(assuntos) == 3:
            break

    segmento = cliente.get("segmento", "B2B")
    destinatario = "gestor do contrato" if segmento == "B2G" else "responsável pela conta"
    return {
        "cliente_id": cliente.get("cliente_id"),
        "cliente": cliente["nome_cliente"],
        "segmento": segmento,
        "destinatario": destinatario,
        "equipe": cliente.get("area_responsavel") or "Atendimento",
        "diretriz": cliente.get("diretriz_proposta") or "",
        "assuntos": assuntos,
    }


def _prompt(ctx: dict) -> str:
    assuntos = "; ".join(ctx["assuntos"]) or "o acompanhamento da sua conta"
    diretriz = f"Objetivo da abordagem: {ctx['diretriz']}\n" if ctx["diretriz"] else ""
    return (
        "Você é um profissional de relacionamento da Interjato, empresa de tecnologia de Natal/RN.\n"
        f"Escreva UMA mensagem curta (até 110 palavras), em português do Brasil, para o {ctx['destinatario']} "
        f"do cliente '{ctx['cliente']}' (segmento {ctx['segmento']}).\n"
        f"Assuntos a abordar com cuidado: {assuntos}.\n"
        f"{diretriz}"
        "Regras: tom empático e profissional; reconheça eventuais transtornos sem culpar o cliente; "
        "ofereça uma conversa para alinhar a situação e apresentar encaminhamentos; "
        "NÃO invente prazos, descontos, valores ou promessas; "
        "NÃO use as palavras cancelamento, risco, score, churn, probabilidade ou índice; "
        f"assine como 'Equipe {ctx['equipe']} - Grupo Interjato'.\n"
        "Escreva só a mensagem, começando por 'Olá'."
    )


def _modelo_pronto(ctx: dict) -> str:
    """Fallback determinístico para garantir disponibilidade mesmo com Ollama offline."""
    assuntos = ctx["assuntos"]
    if assuntos:
        if len(assuntos) == 1:
            trecho = assuntos[0]
        else:
            trecho = ", ".join(assuntos[:-1]) + " e " + assuntos[-1]
        corpo = (
            f"Acompanhando a conta de vocês, identificamos {trecho}. "
            "Sabemos que situações assim impactam a rotina da operação e queremos atuar de forma preventiva."
        )
    else:
        corpo = "Passando para acompanhar como está a experiência de vocês com os nossos serviços."

    complemento = f" Nossa proposta é {ctx['diretriz'][0].lower()}{ctx['diretriz'][1:]}" if ctx["diretriz"] else ""
    return (
        f"Olá, {ctx['destinatario']} de {ctx['cliente']}!\n\n{corpo}{complemento}\n\n"
        "Podemos agendar uma breve conversa para alinhar esses pontos e garantir o melhor atendimento? "
        "Qual o melhor dia e horário para falarmos?\n\n"
        f"Atenciosamente,\nEquipe {ctx['equipe']} - Grupo Interjato"
    )


def _chamar_ollama(prompt: str) -> str:
    corpo = json.dumps({
        "model": OLLAMA_MODELO,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.4, "num_predict": 260},
    }).encode("utf-8")
    req = urllib.request.Request(OLLAMA_URL, data=corpo, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=OLLAMA_TIMEOUT) as resposta:
        dados = json.loads(resposta.read().decode("utf-8"))
        return dados["response"].strip()


def _aceitavel(texto: str) -> bool:
    palavras = len(texto.split())
    return 20 <= palavras <= 220 and texto.lower().startswith("olá") and not PROIBIDAS.search(texto)


def gerar_mensagem(cliente: dict, executor=None) -> dict:
    """Gera rascunho de mensagem para um cliente avaliado pela IA 1.

    Retorna {'mensagem': str, 'origem': 'ia'|'modelo_pronto', 'aviso': str, 'modelo': str}.
    """
    if cliente.get("diretriz_proposta") is None:
        raise ValueError("Clientes de risco baixo seguem para Monitoramento e não geram mensagem ativa.")

    ctx = montar_contexto(cliente)
    chamar = executor or _chamar_ollama
    try:
        texto = chamar(_prompt(ctx))
        if _aceitavel(texto):
            return {
                "mensagem": texto,
                "origem": "ia",
                "modelo": OLLAMA_MODELO,
                "aviso": f"Rascunho gerado por IA local ({OLLAMA_MODELO}). Revisão humana obrigatória antes do envio.",
            }
        motivo = "a resposta da IA não passou na validação de conteúdo"
    except Exception as exc:
        motivo = f"IA indisponível ({type(exc).__name__})"

    return {
        "mensagem": _modelo_pronto(ctx),
        "origem": "modelo_pronto",
        "modelo": "fallback_deterministico",
        "aviso": f"Modelo de texto padrão usado: {motivo}. Revisão humana obrigatória antes do envio.",
    }
