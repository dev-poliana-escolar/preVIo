import os
import shutil
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from sys import float_info
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from time import perf_counter

import joblib
import pandas as pd
from flask import Flask, abort, jsonify, redirect, render_template, request, url_for
from uuid import uuid4
from werkzeug.exceptions import BadRequest

from conectores.fontes import FUSO, FonteArquivos
from motor.ai_mensagem import OLLAMA_MODELO, gerar_mensagem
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
    status = cadastro["status_contrato"].astype("string").str.strip().str.casefold()
    ativos = linhas["cliente_id"].isin(cadastro.index[status.eq("ativa").fillna(False)])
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
              "segmento": "segmento", "area_atuacao": "area_atuacao",
              "status_avaliacao": "status_avaliacao"}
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


def criar_app(gerador_mensagem=None):
    app = Flask(__name__)
    pipeline = joblib.load(MODELO)
    campos = set(pipeline.feature_names_in_) | RESUMO.keys()
    modo = os.getenv("MODO_ACAO", "regras")
    escolha = os.getenv("DATA_CORTE", "2026-03-02 12:00:00")
    cache = carregar(PASTA_DADOS, escolha, pipeline, modo)
    revisoes = {}
    gerar = gerador_mensagem or gerar_mensagem
    fila = ThreadPoolExecutor(max_workers=2, thread_name_prefix="mensagens")
    lock = Lock()

    @app.after_request
    def adicionar_cors(resposta):
        if request.path.startswith("/api/"):
            resposta.headers.setdefault("Access-Control-Allow-Origin", os.getenv("CORS_ALLOW_ORIGIN", "*"))
            resposta.headers.setdefault("Access-Control-Allow-Headers", "Content-Type")
            resposta.headers.setdefault("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        return resposta

    @app.errorhandler(BadRequest)
    def invalido(erro):
        return jsonify(erro=erro.description), 400

    def status(atual):
        return dict(status="ok", modelo_carregado=pipeline is not None, total_clientes=atual["total"],
                    clientes_ativos_avaliados=atual["total"],
                    clientes_inativos_descartados=atual["total_inativos_filtrados"],
                    data_corte=atual["corte"], modo_acao=modo, ia_mensagem_modelo=OLLAMA_MODELO)

    def lista_enriquecida():
        with lock:
            atual = cache
            copia_revisoes = dict(revisoes)
        return atual, [enriquecer_cliente(c, copia_revisoes) for c in atual["clientes"]]

    @app.get("/health")
    def health():
        return jsonify(status(cache))

    @app.get("/")
    def index():
        atual, lista = lista_enriquecida()
        atual = atual.copy()
        atual["clientes"] = filtrados(lista, request.args)
        atual["contagem"] = Counter(c["faixa_risco"] for c in atual["clientes"])
        atual["areas"] = Counter(c["area_responsavel"] for c in atual["clientes"])
        return render_template("dashboard.html", **atual)

    @app.get("/api/clientes")
    def api_clientes():
        _, lista = lista_enriquecida()
        return jsonify(filtrados(lista, request.args))

    @app.get("/api/clientes/<int:cliente_id>")
    def api_cliente(cliente_id):
        with lock:
            cliente = cache["por_id"].get(cliente_id)
            copia_revisoes = dict(revisoes)
        if cliente is None:
            return jsonify(erro="Cliente não encontrado"), 404
        return jsonify(enriquecer_cliente(cliente, copia_revisoes))

    @app.get("/cliente/<int:cliente_id>")
    def detalhe(cliente_id):
        with lock:
            cliente = cache["por_id"].get(cliente_id)
            copia_revisoes = dict(revisoes)
        if cliente is None:
            abort(404)
        return render_template("cliente.html", c=enriquecer_cliente(cliente, copia_revisoes))

    def concluir_geracao(cliente, tarefa, anterior):
        cliente_id = cliente["cliente_id"]
        with lock:
            if revisoes.get(cliente_id) is not tarefa:
                return None
        try:
            resultado = gerar(cliente)
            estado = {
                **estado_inicial_revisao(cliente),
                "rascunho_id": uuid4().hex,
                "status_avaliacao": "rascunho",
                "mensagem_rascunho": resultado["mensagem"],
                "origem_mensagem": resultado["origem"],
                "modelo_mensagem": resultado["modelo"],
                "aviso_mensagem": resultado["aviso"],
            }
        except Exception:
            app.logger.exception("Erro na geração para cliente %s", cliente_id)
            estado = dict(anterior or estado_inicial_revisao(cliente),
                          erro_geracao="Falha ao gerar a mensagem. Tente novamente.")
        with lock:
            # Uma nova carga invalida inclusive as tarefas ainda em execução.
            if revisoes.get(cliente_id) is not tarefa:
                return None
            revisoes[cliente_id] = estado
            return estado

    @app.post("/api/clientes/<int:cliente_id>/mensagem")
    def api_gerar_mensagem(cliente_id):
        assincrono = request.args.get("assincrono") == "1"
        reutilizar = assincrono or request.args.get("reutilizar") == "1"
        regenerar = request.args.get("regenerar")
        with lock:
            cliente = cache["por_id"].get(cliente_id)
            if cliente is None:
                return jsonify(erro="Cliente não encontrado"), 404
            if cliente["diretriz_proposta"] is None:
                raise BadRequest("Cliente de risco baixo segue para Monitoramento e não gera mensagem ativa.")
            anterior = revisoes.get(cliente_id)
            if anterior and anterior["status_avaliacao"] == "gerando":
                return jsonify(anterior), 202
            if regenerar is not None:
                if (not anterior or anterior["status_avaliacao"] != "rejeitado"
                        or anterior.get("rascunho_id") != regenerar):
                    return jsonify(erro="A rejeição não está mais vigente. Recarregue a mensagem."), 409
            elif reutilizar and anterior and anterior["status_avaliacao"] != "pendente":
                return jsonify(anterior)
            tarefa = dict(estado_inicial_revisao(cliente), status_avaliacao="gerando")
            revisoes[cliente_id] = tarefa
            if assincrono:
                fila.submit(concluir_geracao, cliente, tarefa, anterior)
                return jsonify(tarefa), 202
        estado = concluir_geracao(cliente, tarefa, anterior)
        if estado is None:
            return jsonify(erro="Os dados mudaram. Atualize a página."), 409
        if estado.get("erro_geracao"):
            return jsonify(erro=estado["erro_geracao"]), 502
        if reutilizar or regenerar is not None:
            return jsonify(estado)
        return jsonify({
            "cliente_id": cliente["cliente_id"],
            "nome_cliente": cliente["nome_cliente"],
            "segmento": cliente["segmento"],
            "area_responsavel": cliente["area_responsavel"],
            "diretriz_proposta": cliente["diretriz_proposta"],
            "mensagem": estado["mensagem_rascunho"],
            "origem": estado["origem_mensagem"],
            "modelo": estado["modelo_mensagem"],
            "aviso": estado["aviso_mensagem"],
            "status_avaliacao": "rascunho",
        })

    @app.post("/api/clientes/<int:cliente_id>/avaliar-mensagem")
    def api_avaliar_mensagem(cliente_id):
        with lock:
            cliente = cache["por_id"].get(cliente_id)
        if cliente is None:
            return jsonify(erro="Cliente não encontrado"), 404
        if cliente["diretriz_proposta"] is None:
            raise BadRequest("Cliente de risco baixo não possui fluxo de aprovação de mensagem.")
        corpo = request.get_json(silent=True)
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
        with lock:
            anterior = revisoes.get(cliente_id) or estado_inicial_revisao(cliente)
            if anterior["status_avaliacao"] == "gerando":
                return jsonify(erro="A mensagem ainda está sendo gerada."), 409
            if "rascunho_id" in corpo and (
                anterior["status_avaliacao"] != "rascunho"
                or corpo["rascunho_id"] != anterior.get("rascunho_id")
            ):
                return jsonify(erro="A revisão mudou. Recarregue a mensagem antes de continuar."), 409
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
                "rascunho_id": anterior.get("rascunho_id") or uuid4().hex,
                "status_avaliacao": novo_status,
                "mensagem_rascunho": anterior["mensagem_rascunho"],
                "mensagem_final": texto_final,
                "origem_mensagem": anterior["origem_mensagem"],
                "modelo_mensagem": anterior["modelo_mensagem"],
                "aviso_mensagem": anterior["aviso_mensagem"],
                "observacao_revisor": observacao.strip() if isinstance(observacao, str) and observacao.strip() else None,
                "avaliado_em": agora,
            }
            revisoes[cliente_id] = estado

        payload_integracao = montar_payload_integracao(cliente, texto_final, agora) if novo_status == "aprovado" else None
        return jsonify({
            "cliente_id": cliente_id,
            **estado,
            "payload_integracao": payload_integracao,
        })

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
            revisoes.clear()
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
            revisoes.clear()
        return resposta(novo)

    return app


app = criar_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, threaded=True)
