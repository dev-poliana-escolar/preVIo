from collections import Counter

from flask import Blueprint, abort, current_app, jsonify, redirect, render_template, request, url_for
from werkzeug.exceptions import BadRequest, Conflict, NotFound

from motor.ai_mensagem import OLLAMA_MODELO
from motor.hibrido_engine import avaliar_cliente

from .dados import filtrar_clientes, validar_cliente
from .mensagens import avaliar_rascunho, enriquecer_cliente, gerar_rascunho

painel = Blueprint("painel", __name__)
api = Blueprint("api", __name__, url_prefix="/api")


def base_clientes():
    return current_app.extensions["previo"]


def clientes_filtrados():
    base = base_clientes()
    with base.lock:
        carga = base.cache
        revisoes = dict(base.revisoes)
    clientes = (enriquecer_cliente(cliente, revisoes) for cliente in carga["clientes"])
    return carga, filtrar_clientes(clientes, request.args)


def consultar_cliente(cliente_id):
    base = base_clientes()
    with base.lock:
        cliente = base.cache["por_id"].get(cliente_id)
        if cliente is None:
            return None
        return enriquecer_cliente(cliente, base.revisoes)


def status_carga(carga):
    return {
        "status": "ok",
        "modelo_carregado": base_clientes().pipeline is not None,
        "total_clientes": carga["total"],
        "clientes_ativos_avaliados": carga["total"],
        "clientes_inativos_descartados": carga["total_inativos_filtrados"],
        "data_corte": carga["corte"],
        "modo_acao": "regras",
        "ia_mensagem_modelo": OLLAMA_MODELO,
    }


def responder_carga(carga):
    if request.form.get("voltar") == "1":
        return redirect(url_for("painel.index"), code=303)
    return jsonify(status_carga(carga))


@api.errorhandler(NotFound)
@api.errorhandler(Conflict)
def erro_api(erro):
    return jsonify(erro=erro.description), erro.code


@painel.get("/health")
def health():
    return jsonify(status_carga(base_clientes().cache))


@painel.get("/")
def index():
    carga, clientes = clientes_filtrados()
    contexto = {
        **carga,
        "clientes": clientes,
        "contagem": Counter(cliente["faixa_risco"] for cliente in clientes),
        "areas": Counter(cliente["area_responsavel"] for cliente in clientes),
    }
    return render_template("dashboard.html", **contexto)


@painel.get("/cliente/<int:cliente_id>")
def detalhe(cliente_id):
    cliente = consultar_cliente(cliente_id)
    if cliente is None:
        abort(404)
    return render_template("cliente.html", c=cliente)


@api.get("/clientes")
def api_clientes():
    _, clientes = clientes_filtrados()
    return jsonify(clientes)


@api.get("/clientes/<int:cliente_id>")
def api_cliente(cliente_id):
    cliente = consultar_cliente(cliente_id)
    if cliente is None:
        raise NotFound("Cliente não encontrado")
    return jsonify(cliente)


@api.post("/clientes/<int:cliente_id>/mensagem")
def api_gerar_mensagem(cliente_id):
    resultado = gerar_rascunho(
        base_clientes(),
        current_app.extensions["previo_gerador_mensagem"],
        cliente_id,
        reutilizar=request.args.get("reutilizar") == "1",
        regenerar=request.args.get("regenerar"),
    )
    return jsonify(resultado)


@api.post("/clientes/<int:cliente_id>/avaliar-mensagem")
def api_avaliar_mensagem(cliente_id):
    return jsonify(avaliar_rascunho(base_clientes(), cliente_id, request.get_json(silent=True)))


@api.post("/avaliar")
def avaliar():
    if "modo_acao" in request.args:
        raise BadRequest("A avaliação usa triagem por regras e não aceita modo_acao.")
    corpo = request.get_json()
    lote = isinstance(corpo, list)
    itens = corpo if lote else [corpo]
    if not itens:
        raise BadRequest("Informe ao menos um cliente.")
    base = base_clientes()
    entradas = [validar_cliente(item, base.campos) for item in itens]
    resultados = [avaliar_cliente(linha, empresa, base.pipeline) for linha, empresa in entradas]
    return jsonify(resultados if lote else resultados[0])


@api.post("/recarregar")
def recarregar():
    corpo = request.get_json() if request.is_json else request.form
    if not isinstance(corpo, dict):
        raise BadRequest("Informe um objeto com data_corte.")
    return responder_carga(base_clientes().recarregar(corpo))


@api.post("/upload")
def upload():
    carga = base_clientes().importar_planilhas(
        request.files.getlist("arquivos"),
        request.form.get("data_corte"),
        current_app.logger,
    )
    return responder_carga(carga)
