import os
import shutil
from datetime import datetime
from pathlib import Path
from sys import float_info
from tempfile import TemporaryDirectory
from threading import Lock
from time import perf_counter

import joblib
import pandas as pd
from werkzeug.exceptions import BadRequest

from conectores.fontes import FUSO, FonteArquivos
from motor.features import consolidar_clientes
from motor.hibrido_engine import MODELO, RESUMO, avaliar_cliente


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


def carregar(pasta, escolha, pipeline, *, usar_cache=False):
    inicio = perf_counter()
    dados = FonteArquivos(pasta, usar_cache=usar_cache).carregar_tudo()
    corte = resolver_corte(escolha, dados)
    cadastro = dados["empresas"].set_index("cliente_id", drop=False)
    base = consolidar_clientes(dados, corte)
    linhas = base[base.cliente_id.isin(cadastro.index[cadastro.criado_em.le(corte)])]
    ativos = linhas["pontos_ativos"].fillna(0).gt(0)
    total_inativos_filtrados = int((~ativos).sum())
    linhas = linhas.loc[ativos]
    clientes = [avaliar_cliente(linha, cadastro.loc[linha["cliente_id"]], pipeline)
                for linha in linhas.to_dict("records")]
    clientes.sort(key=lambda c: c["score_risco"], reverse=True)
    print(f"Carga: {len(clientes)} clientes ativos, {total_inativos_filtrados} inativos descartados "
          f"em {perf_counter() - inicio:.2f} s", flush=True)
    return {
        "corte": str(corte),
        "clientes": clientes,
        "total": len(clientes),
        "total_inativos_filtrados": total_inativos_filtrados,
        "por_id": {cliente["cliente_id"]: cliente for cliente in clientes},
        "setores": sorted({
            cliente["area_atuacao"] for cliente in clientes
            if isinstance(cliente["area_atuacao"], str)
        }),
    }


def filtrar_clientes(clientes, args):
    try:
        minimo = float(args.get("score_min") or 0)
        maximo = float(args.get("score_max") or 100)
        if not 0 <= minimo <= maximo <= 100:
            raise ValueError
    except ValueError:
        raise BadRequest("Intervalo de score inválido. Use valores de 0 a 100.") from None
    busca = args.get("busca", args.get("q", "")).strip().casefold()
    campos = {
        "faixa": "faixa_risco",
        "area": "area_responsavel",
        "segmento": "segmento",
        "area_atuacao": "area_atuacao",
        "status_avaliacao": "status_avaliacao",
    }
    filtros = {campo: args[parametro] for parametro, campo in campos.items() if args.get(parametro)}
    somente_qwen = args.get("somente_qwen") == "1"
    somente_com_sinal = args.get("somente_com_sinal") == "1"
    sinais = ("quedas_30d", "dias_atraso_maximo", "violacoes_sla_30d")
    return [
        cliente for cliente in clientes
        if minimo <= cliente["score_risco"] <= maximo
        and all(cliente[campo] == valor for campo, valor in filtros.items())
        and (not somente_qwen or cliente["diretriz_proposta"] is not None)
        and (not somente_com_sinal or any(
            (cliente["indicadores_resumo"][sinal] or 0) > 0 for sinal in sinais
        ))
        and (busca in cliente["nome_cliente"].casefold() or busca == str(cliente["cliente_id"]))
    ]


def validar_cliente(item, campos):
    if not isinstance(item, dict) or type(item.get("cliente_id")) is not int:
        raise BadRequest("Cada cliente precisa de cliente_id inteiro.")
    if item.get("segmento") not in ("B2B", "B2G"):
        raise BadRequest("Use segmento B2B ou B2G.")
    for campo in ("nome_cliente", "area_atuacao"):
        if not isinstance(item.get(campo), str) or not item[campo].strip():
            raise BadRequest(f"Informe {campo}.")
    extras = item.keys() - campos - {"cliente_id", "nome_cliente", "segmento", "area_atuacao"}
    if extras:
        raise BadRequest("Campos desconhecidos: " + ", ".join(sorted(extras)))
    linha = {campo: item.get(campo) for campo in campos}
    for campo, valor in linha.items():
        if valor is not None and (type(valor) not in (float, int) or not -float_info.max <= valor <= float_info.max):
            raise BadRequest(f"{campo} deve ser número finito ou null.")
    linha["cliente_id"] = item["cliente_id"]
    empresa = dict(cliente_id=item["cliente_id"], nome=item["nome_cliente"],
                   segmento=item["segmento"], area=item["area_atuacao"])
    return linha, empresa


class BaseClientes:
    """Mantém o modelo, a carga de planilhas e as revisões da aplicação."""

    def __init__(self, pasta_dados, escolha):
        self.pasta_dados = pasta_dados
        self.escolha = escolha
        self.pipeline = joblib.load(MODELO)
        self.campos = set(self.pipeline.feature_names_in_) | RESUMO.keys()
        self.cache = carregar(pasta_dados, escolha, self.pipeline, usar_cache=True)
        self.revisoes = {}
        self.lock = Lock()

    def _substituir_carga(self, cache, corte):
        self.cache = cache
        self.escolha = corte
        self.revisoes.clear()

    def recarregar(self, campos):
        with self.lock:
            corte = campos.get("data_corte", self.escolha)
            novo = carregar(self.pasta_dados, corte, self.pipeline)
            self._substituir_carga(novo, corte)
        return novo

    def importar_planilhas(self, arquivos, corte, logger):
        nomes = [f.filename for f in arquivos]
        if not nomes or set(nomes) - PLANILHAS or len(nomes) != len(set(nomes)):
            raise BadRequest("Envie planilhas .xlsx esperadas, com nomes distintos, no campo arquivos.")
        with self.lock, TemporaryDirectory(dir=self.pasta_dados) as tmp:
            pasta = Path(tmp)
            for nome in PLANILHAS - set(nomes):
                shutil.copyfile(self.pasta_dados / nome, pasta / nome)
            for arquivo in arquivos:
                arquivo.save(pasta / arquivo.filename)
            corte = corte if corte is not None else self.escolha
            try:
                novo = carregar(pasta, corte, self.pipeline)
            except BadRequest:
                raise
            except Exception:
                logger.exception("Falha ao avaliar as planilhas enviadas")
                raise BadRequest("Verifique o conteúdo e as colunas das planilhas.") from None
            self._publicar_planilhas(pasta, nomes)
            self._substituir_carga(novo, corte)
        return novo

    def _publicar_planilhas(self, pasta, nomes):
        publicados = []
        try:
            for nome in nomes:
                origem = pasta / nome
                destino = self.pasta_dados / nome
                if destino.exists():
                    os.link(destino, pasta / (nome + ".bak"))
                    shutil.copymode(destino, origem)
                    if hasattr(os, "geteuid") and os.geteuid() == 0:
                        dono = destino.stat()
                        os.chown(origem, dono.st_uid, dono.st_gid)
                origem.replace(destino)
                publicados.append(destino)
        except OSError:
            for destino in publicados:
                backup = pasta / (destino.name + ".bak")
                if backup.exists():
                    backup.replace(destino)
                else:
                    destino.unlink()
            raise
