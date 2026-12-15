import os
import shutil
from collections import Counter
from datetime import datetime
from sys import float_info
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from time import perf_counter

import joblib
import pandas as pd
from flask import Flask, abort, jsonify, redirect, render_template, request, url_for
from werkzeug.exceptions import BadRequest

from conectores.fontes import FUSO, FonteArquivos
from motor.features import consolidar_clientes
from motor.hibrido_engine import MODELO, RESUMO, avaliar_cliente
from motor.preve_risco import PASTA_DADOS

PLANILHAS = {nome + ".xlsx" for nome in (
    "bitrix_empresas", "bitrix_pontos", "bitrix_chamados_suporte", "bitrix_cancelamentos",
    "bitrix_faturamento", "omie_clientes", "omie_contas_receber", "zabbix_eventos",
)}


def resolver_corte(valor, dados):
    if valor == "agora":
        return pd.Timestamp.now(tz=FUSO).tz_localize(None).floor("s")
    if valor == "ultima_data":
        datas = [coluna.max() for tabela in dados.values()
                 for _, coluna in tabela.select_dtypes(include="datetime").items()]
        ultima = max((data for data in datas if pd.notna(data)), default=None)
        if ultima is None:
            raise BadRequest("Nenhuma data encontrada nas planilhas.")
        return ultima
    try:
        return datetime.strptime(valor, "%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        raise BadRequest("Use YYYY-MM-DD HH:MM:SS, agora ou ultima_data.") from None


def carregar(pasta, escolha, pipeline, modo):
    inicio = perf_counter()
    dados = FonteArquivos(pasta, usar_cache=False).carregar_tudo()
    corte = resolver_corte(escolha, dados)
    cadastro = dados["empresas"].set_index("cliente_id", drop=False)
    base = consolidar_clientes(dados, corte)
    linhas = base[base.cliente_id.isin(cadastro.index[cadastro.criado_em.le(corte)])]
    ativos = linhas["pontos_ativos"].fillna(0).gt(0)
    total_inativos_filtrados = int((~ativos).sum())
    linhas = linhas.loc[ativos]
    clientes = [avaliar_cliente(linha, cadastro.loc[linha["cliente_id"]], pipeline, modo)
                for linha in linhas.to_dict("records")]
    clientes.sort(key=lambda c: c["score_risco"], reverse=True)
    print(f"Carga: {len(clientes)} clientes ativos, {total_inativos_filtrados} inativos descartados "
          f"em {perf_counter() - inicio:.2f} s", flush=True)
    return dict(corte=str(corte), clientes=clientes, total=len(clientes), modo=modo,
                total_inativos_filtrados=total_inativos_filtrados,
                por_id={c["cliente_id"]: c for c in clientes},
                setores=sorted({c["area_atuacao"] for c in clientes if isinstance(c["area_atuacao"], str)}),
                contagem=Counter(c["faixa_risco"] for c in clientes))


def filtrados(clientes, args):
    try:
        minimo = float(args.get("score_min") or 0)
        maximo = float(args.get("score_max") or 100)
        if not 0 <= minimo <= maximo <= 100:
            raise ValueError
    except ValueError:
        raise BadRequest("Intervalo de score inválido. Use valores de 0 a 100.") from None
    busca = args.get("busca", args.get("q", "")).strip().casefold()
    campos = {"faixa": "faixa_risco", "area": "area_responsavel",
              "segmento": "segmento", "area_atuacao": "area_atuacao"}
    sinais = ("quedas_30d", "dias_atraso_maximo", "violacoes_sla_30d")
    return [c for c in clientes
            if minimo <= c["score_risco"] <= maximo
            and all(not args.get(k) or args[k] == c[v] for k, v in campos.items())
            and (args.get("somente_qwen") != "1" or c["diretriz_proposta"] is not None)
            and (args.get("somente_com_sinal") != "1" or
                 any((c["indicadores_resumo"][s] or 0) > 0 for s in sinais))
            and (busca in c["nome_cliente"].casefold() or busca == str(c["cliente_id"]))]


def entrada(item, campos):
    if not isinstance(item, dict) or type(item.get("cliente_id")) is not int:
        raise BadRequest("Cada cliente precisa de cliente_id inteiro.")
    if item.get("segmento") not in ("B2B", "B2G"):
        raise BadRequest("Use segmento B2B ou B2G.")
    for k in ("nome_cliente", "area_atuacao"):
        if not isinstance(item.get(k), str) or not item[k].strip():
            raise BadRequest(f"Informe {k}.")
    extras = item.keys() - campos - {"cliente_id", "nome_cliente", "segmento", "area_atuacao", "modo_acao"}
    if extras:
        raise BadRequest("Campos desconhecidos: " + ", ".join(sorted(extras)))
    linha = {k: item.get(k) for k in campos}
    for k, valor in linha.items():
        if valor is not None and (type(valor) not in (float, int) or not -float_info.max <= valor <= float_info.max):
            raise BadRequest(f"{k} deve ser número finito ou null.")
    linha["cliente_id"] = item["cliente_id"]
    empresa = dict(cliente_id=item["cliente_id"], nome=item["nome_cliente"],
                   segmento=item["segmento"], area=item["area_atuacao"])
    return linha, empresa


def criar_app():
    app = Flask(__name__)
    pipeline = joblib.load(MODELO)
    campos = set(pipeline.feature_names_in_) | RESUMO.keys()
    modo = os.getenv("MODO_ACAO", "regras")
    escolha = os.getenv("DATA_CORTE", "2026-03-02 12:00:00")
    cache = carregar(PASTA_DADOS, escolha, pipeline, modo)
    lock = Lock()

    @app.errorhandler(BadRequest)
    def invalido(erro):
        return jsonify(erro=erro.description), 400

    def status(atual):
        return dict(status="ok", modelo_carregado=pipeline is not None, total_clientes=atual["total"],
                    clientes_ativos_avaliados=atual["total"],
                    clientes_inativos_descartados=atual["total_inativos_filtrados"],
                    data_corte=atual["corte"], modo_acao=modo)

    @app.get("/health")
    def health():
        return jsonify(status(cache))

    @app.get("/")
    def index():
        atual = cache.copy()
        atual["clientes"] = filtrados(atual["clientes"], request.args)
        atual["contagem"] = Counter(c["faixa_risco"] for c in atual["clientes"])
        atual["areas"] = Counter(c["area_responsavel"] for c in atual["clientes"])
        return render_template("dashboard.html", **atual)

    @app.get("/api/clientes")
    def api_clientes():
        return jsonify(filtrados(cache["clientes"], request.args))

    @app.get("/api/clientes/<int:cliente_id>")
    def api_cliente(cliente_id):
        cliente = cache["por_id"].get(cliente_id)
        if cliente is None:
            return jsonify(erro="Cliente não encontrado"), 404
        return jsonify(cliente)

    @app.get("/cliente/<int:cliente_id>")
    def detalhe(cliente_id):
        cliente = cache["por_id"].get(cliente_id)
        if cliente is None:
            abort(404)
        return render_template("cliente.html", c=cliente)

    @app.post("/api/avaliar")
    def avaliar():
        corpo = request.get_json()
        lote = isinstance(corpo, list)
        itens = corpo if lote else [corpo]
        if not itens:
            raise BadRequest("Informe ao menos um cliente.")
        entradas = []
        for item in itens:
            linha, empresa = entrada(item, campos)
            acao = item.get("modo_acao", request.args.get("modo_acao", "regras"))
            if acao not in ("regras", "laya"):
                raise BadRequest("Use modo_acao regras ou laya.")
            entradas.append((linha, empresa, acao))
        resultados = [avaliar_cliente(linha, empresa, pipeline, acao) for linha, empresa, acao in entradas]
        return jsonify(resultados if lote else resultados[0])

    def resposta(atual):
        if request.form.get("voltar") == "1":
            return redirect(url_for("index"), code=303)
        return jsonify(status(atual))

    @app.post("/api/recarregar")
    def recarregar():
        nonlocal cache, escolha
        corpo = request.get_json() if request.is_json else request.form
        if not isinstance(corpo, dict):
            raise BadRequest("Informe um objeto com data_corte.")
        with lock:
            corte = corpo.get("data_corte", escolha)
            novo = carregar(PASTA_DADOS, corte, pipeline, modo)
            cache, escolha = novo, corte
        return resposta(novo)

    @app.post("/api/upload")
    def upload():
        nonlocal cache, escolha
        arquivos = request.files.getlist("arquivos")
        nomes = [f.filename for f in arquivos]
        if not nomes or set(nomes) - PLANILHAS or len(nomes) != len(set(nomes)):
            raise BadRequest("Envie planilhas .xlsx esperadas, com nomes distintos, no campo arquivos.")
        with lock, TemporaryDirectory(dir=PASTA_DADOS) as tmp:
            pasta = Path(tmp)
            for nome in PLANILHAS - set(nomes):
                shutil.copyfile(PASTA_DADOS / nome, pasta / nome)
            for arquivo in arquivos:
                arquivo.save(pasta / arquivo.filename)
            corte = request.form.get("data_corte", escolha)
            try:
                novo = carregar(pasta, corte, pipeline, modo)
            except BadRequest:
                raise
            except Exception:
                app.logger.exception("Falha ao avaliar as planilhas enviadas")
                raise BadRequest("Verifique o conteúdo e as colunas das planilhas.") from None
            publicados = []
            try:
                for nome in nomes:
                    destino = PASTA_DADOS / nome
                    if destino.exists():
                        os.link(destino, pasta / (nome + ".bak"))
                        shutil.copymode(destino, pasta / nome)
                        if hasattr(os, "geteuid") and os.geteuid() == 0:
                            dono = destino.stat()
                            os.chown(pasta / nome, dono.st_uid, dono.st_gid)
                    (pasta / nome).replace(destino)
                    publicados.append(nome)
            except OSError:
                for nome in publicados:
                    backup = pasta / (nome + ".bak")
                    if backup.exists():
                        backup.replace(PASTA_DADOS / nome)
                    else:
                        (PASTA_DADOS / nome).unlink()
                raise
            cache, escolha = novo, corte
        return resposta(novo)

    return app


app = criar_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, threaded=True)
