from uuid import uuid4

import pandas as pd
from werkzeug.exceptions import BadRequest, Conflict, NotFound

from conectores.fontes import FUSO


def estado_inicial_revisao(cliente):
    return {
        "status_avaliacao": "rotina" if cliente["diretriz_proposta"] is None else "pendente",
        "mensagem_rascunho": None,
        "mensagem_final": None,
        "origem_mensagem": None,
        "modelo_mensagem": None,
        "aviso_mensagem": None,
        "observacao_revisor": None,
        "avaliado_em": None,
    }


def enriquecer_cliente(cliente, revisoes):
    estado = revisoes.get(cliente["cliente_id"]) or estado_inicial_revisao(cliente)
    return {**cliente, "status_avaliacao": estado["status_avaliacao"], "revisao_mensagem": dict(estado)}


def montar_payload_integracao(cliente, texto_aprovado, aprovado_em):
    return {
        "destino": "bitrix24_comunicacao",
        "cliente_id": cliente["cliente_id"],
        "nome_cliente": cliente["nome_cliente"],
        "segmento": cliente["segmento"],
        "area_responsavel": cliente["area_responsavel"],
        "score_risco": cliente["score_risco"],
        "faixa_risco": cliente["faixa_risco"],
        "motivos": cliente["motivos"],
        "diretriz_proposta": cliente["diretriz_proposta"],
        "mensagem_aprovada": texto_aprovado,
        "aprovado_em": aprovado_em,
    }


def gerar_rascunho(base, gerar, cliente_id, *, reutilizar, regenerar):
    with base.lock:
        cliente = base.cache["por_id"].get(cliente_id)
        anterior = base.revisoes.get(cliente_id)
        if regenerar is not None:
            if (not anterior or anterior["status_avaliacao"] != "rejeitado"
                    or anterior.get("rascunho_id") != regenerar):
                raise Conflict("A rejeição não está mais vigente. Recarregue a mensagem.")
        elif reutilizar and anterior:
            return anterior
    if cliente is None:
        raise NotFound("Cliente não encontrado")
    if cliente["diretriz_proposta"] is None:
        raise BadRequest("Cliente de risco baixo segue para Monitoramento e não gera mensagem ativa.")
    resultado = gerar(cliente)
    with base.lock:
        if base.cache["por_id"].get(cliente_id) is not cliente:
            raise Conflict("Os dados mudaram. Atualize a página.")
        if regenerar is not None and base.revisoes.get(cliente_id) is not anterior:
            raise Conflict("A revisão mudou. Recarregue a mensagem.")
        if regenerar is not None or not reutilizar or cliente_id not in base.revisoes:
            base.revisoes[cliente_id] = {
                "rascunho_id": uuid4().hex,
                "status_avaliacao": "rascunho",
                "mensagem_rascunho": resultado["mensagem"],
                "mensagem_final": None,
                "origem_mensagem": resultado["origem"],
                "modelo_mensagem": resultado["modelo"],
                "aviso_mensagem": resultado["aviso"],
                "observacao_revisor": None,
                "avaliado_em": None,
            }
        if reutilizar or regenerar is not None:
            return base.revisoes[cliente_id]
    return {
        "cliente_id": cliente["cliente_id"],
        "nome_cliente": cliente["nome_cliente"],
        "segmento": cliente["segmento"],
        "area_responsavel": cliente["area_responsavel"],
        "diretriz_proposta": cliente["diretriz_proposta"],
        "mensagem": resultado["mensagem"],
        "origem": resultado["origem"],
        "modelo": resultado["modelo"],
        "aviso": resultado["aviso"],
        "status_avaliacao": "rascunho",
    }


def avaliar_rascunho(base, cliente_id, corpo):
    with base.lock:
        cliente = base.cache["por_id"].get(cliente_id)
    if cliente is None:
        raise NotFound("Cliente não encontrado")
    if cliente["diretriz_proposta"] is None:
        raise BadRequest("Cliente de risco baixo não possui fluxo de aprovação de mensagem.")
    if not isinstance(corpo, dict):
        raise BadRequest("Envie um JSON válido.")
    acao = corpo.get("acao")
    if acao not in ("aprovar", "rejeitar"):
        raise BadRequest("Use acao igual a 'aprovar' ou 'rejeitar'.")
    observacao = corpo.get("observacao")
    if observacao is not None and not isinstance(observacao, str):
        raise BadRequest("observacao deve ser texto.")
    texto_informado = corpo.get("texto_final")
    if texto_informado is not None and not isinstance(texto_informado, str):
        raise BadRequest("texto_final deve ser texto.")

    agora = pd.Timestamp.now(tz=FUSO).tz_localize(None).isoformat(timespec="seconds")
    with base.lock:
        if base.cache["por_id"].get(cliente_id) is not cliente:
            raise Conflict("Os dados mudaram. Atualize a página.")
        anterior = base.revisoes.get(cliente_id) or estado_inicial_revisao(cliente)
        if "rascunho_id" in corpo and (
            anterior["status_avaliacao"] != "rascunho"
            or corpo["rascunho_id"] != anterior.get("rascunho_id")
        ):
            raise Conflict("A revisão mudou. Recarregue a mensagem antes de continuar.")
        if acao == "aprovar":
            texto_final = (texto_informado if texto_informado is not None else anterior["mensagem_rascunho"]) or ""
            texto_final = texto_final.strip()
            if not texto_final:
                raise BadRequest("Informe texto_final ou gere um rascunho antes de aprovar.")
            novo_status = "aprovado"
        else:
            texto_final = None
            novo_status = "rejeitado"

        estado = {
            **anterior,
            "rascunho_id": anterior.get("rascunho_id") or uuid4().hex,
            "status_avaliacao": novo_status,
            "mensagem_final": texto_final,
            "observacao_revisor": (observacao or "").strip() or None,
            "avaliado_em": agora,
        }
        base.revisoes[cliente_id] = estado

    payload_integracao = montar_payload_integracao(cliente, texto_final, agora) if novo_status == "aprovado" else None
    return {
        "cliente_id": cliente_id,
        **estado,
        "payload_integracao": payload_integracao,
    }
