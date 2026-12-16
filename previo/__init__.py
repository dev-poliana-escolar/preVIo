import os
from pathlib import Path

from flask import Flask, jsonify, request
from werkzeug.exceptions import BadRequest

from motor.ai_mensagem import gerar_mensagem
from motor.preve_risco import PASTA_DADOS

from .dados import BaseClientes
from .rotas import api, painel


def criar_app(gerador_mensagem=None):
    raiz = Path(__file__).resolve().parent.parent
    app = Flask(
        __name__,
        template_folder=raiz / "templates",
        static_folder=raiz / "static",
    )
    app.config.from_mapping(
        PREVIO_DADOS=Path(os.getenv("PREVIO_DADOS") or PASTA_DADOS),
        DATA_CORTE=os.getenv("DATA_CORTE") or "2026-03-02 12:00:00",
        CORS_ALLOW_ORIGIN=os.getenv("CORS_ALLOW_ORIGIN", "*"),
    )
    app.extensions["previo"] = BaseClientes(app.config["PREVIO_DADOS"], app.config["DATA_CORTE"])
    app.extensions["previo_gerador_mensagem"] = gerador_mensagem or gerar_mensagem

    @app.after_request
    def adicionar_cors(resposta):
        if request.path.startswith("/api/"):
            resposta.headers.setdefault("Access-Control-Allow-Origin", app.config["CORS_ALLOW_ORIGIN"])
            resposta.headers.setdefault("Access-Control-Allow-Headers", "Content-Type")
            resposta.headers.setdefault("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        return resposta

    @app.errorhandler(BadRequest)
    def erro_requisicao(erro):
        return jsonify(erro=erro.description), erro.code

    app.register_blueprint(painel)
    app.register_blueprint(api)
    return app
