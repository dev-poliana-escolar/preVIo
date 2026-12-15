"""
conectores/fontes.py
====================
Camada de DADOS do preVio.

Objetivo: o resto do sistema (motor de risco, dashboard) NUNCA lê planilha nem
chama API diretamente. Ele pede dados a uma "Fonte" e recebe DataFrames já
limpos e com nomes de colunas padronizados.

    Hoje:   FonteArquivos  -> lê os .xlsx fictícios do desafio
    Futuro: FonteAPI       -> chama Bitrix24 / Omie / Zabbix via REST

Como as duas têm a MESMA interface (classe base `Fonte`), trocar uma pela outra
não exige mexer no motor. Isso atende a restrição do desafio:
"prever integração futura com Bitrix24, Omie e Zabbix via API".

Padronização feita aqui (e só aqui):
  * datas de 3 formatos diferentes  -> datetime sem fuso, horário de Natal
  * nomes de colunas em português   -> snake_case curto
  * ligação Omie <-> Bitrix         -> via CNPJ (o Omie não tem o ID do Bitrix)
  * eventos do Zabbix               -> 1 linha por PROBLEMA, com duração calculada
"""
from __future__ import annotations

from abc import ABC, abstractmethod
import logging
from pathlib import Path

import pandas as pd

FUSO = "America/Fortaleza"
logger = logging.getLogger(__name__)


def _chave_texto(s: pd.Series) -> pd.Series:
    # Planilhas podem entregar identificadores inteiros como floats.
    return s.astype("string").str.strip().str.replace(r"^([0-9]+)\.0+$", r"\1", regex=True)


def _cnpj(s: pd.Series) -> pd.Series:
    return _chave_texto(s).str.replace(r"[^0-9]", "", regex=True).replace("", pd.NA)


def _etiqueta(s: pd.Series) -> pd.Series:
    return _chave_texto(s).str.replace(r"\s+", " ", regex=True).str.upper().replace("", pd.NA)

# Funções de conversão de data (cada sistema usa um formato diferente)
def data_bitrix(s: pd.Series) -> pd.Series:
    """'2026-08-15T14:30:00-03:00' -> datetime local, sem fuso."""
    return (
        pd.to_datetime(s, utc=True, errors="coerce")
        .dt.tz_convert(FUSO)
        .dt.tz_localize(None)
    )

def data_omie(s: pd.Series) -> pd.Series:
    """'15/08/2026' -> datetime."""
    return pd.to_datetime(s, format="%d/%m/%Y", errors="coerce")

def data_zabbix(s: pd.Series) -> pd.Series:
    """Unix timestamp em segundos (UTC) -> datetime local, sem fuso."""
    return (
        pd.to_datetime(s, unit="s", utc=True)
        .dt.tz_convert(FUSO)
        .dt.tz_localize(None)
    )

# Interface comum
class Fonte(ABC):
    """Contrato que toda fonte de dados precisa cumprir."""

    @abstractmethod
    def empresas(self) -> pd.DataFrame: ...
    @abstractmethod
    def pontos(self) -> pd.DataFrame: ...
    @abstractmethod
    def chamados(self) -> pd.DataFrame: ...
    @abstractmethod
    def cancelamentos(self) -> pd.DataFrame: ...
    @abstractmethod
    def faturamento(self) -> pd.DataFrame: ...
    @abstractmethod
    def titulos(self) -> pd.DataFrame: ...
    @abstractmethod
    def eventos(self) -> pd.DataFrame: ...

    def carregar_tudo(self) -> dict[str, pd.DataFrame]:
        """Atalho: devolve todas as tabelas num dicionário."""
        return {
            "empresas": self.empresas(),
            "pontos": self.pontos(),
            "chamados": self.chamados(),
            "cancelamentos": self.cancelamentos(),
            "faturamento": self.faturamento(),
            "titulos": self.titulos(),
            "eventos": self.eventos(),
        }


# Implementação atual: arquivos .xlsx
class FonteArquivos(Fonte):
    """Lê a pasta `dados/` do pacote do desafio.

    `usar_cache=True` grava um .pkl ao lado de cada .xlsx na primeira leitura
    (o zabbix_eventos.xlsx tem 190 mil linhas e demora para abrir).
    """

    def __init__(self, pasta_dados: str | Path, usar_cache: bool = True):
        self.pasta = Path(pasta_dados)
        self.usar_cache = usar_cache
        self._memo: dict[str, pd.DataFrame] = {}
        self.orfaos: dict[str, int] = {}

    def _registrar_orfaos(self, juncao: str, total: int) -> None:
        self.orfaos[juncao] = total
        logger.log(logging.WARNING if total else logging.INFO, "%s: %d órfãos", juncao, total)

    def _cruzar(self, esquerda: pd.DataFrame, direita: pd.DataFrame,
                *, chave: str, juncao: str) -> pd.DataFrame:
        cruzado = esquerda.merge(
            direita.dropna(subset=[chave]), on=chave, how="left",
            validate="many_to_one", indicator=True,
        )
        encontrou = cruzado["_merge"].eq("both")
        self._registrar_orfaos(juncao, int((~encontrou).sum()))
        return cruzado.loc[encontrou].drop(columns="_merge").reset_index(drop=True)

    # leitura bruta
    def _ler(self, nome: str) -> pd.DataFrame:
        if nome in self._memo:
            return self._memo[nome].copy()
        xlsx = self.pasta / f"{nome}.xlsx"
        pkl = self.pasta / f".cache_{nome}.pkl"
        if self.usar_cache and pkl.exists() and pkl.stat().st_mtime >= xlsx.stat().st_mtime:
            df = pd.read_pickle(pkl)
        else:
            df = pd.read_excel(xlsx)
            if self.usar_cache:
                df.to_pickle(pkl)
        self._memo[nome] = df
        return df.copy()

    # Bitrix24 
    def empresas(self) -> pd.DataFrame:
        b = self._ler("bitrix_empresas")
        return pd.DataFrame({
            "cliente_id": b["ID"],
            "nome": b["Nome da empresa"],
            "cnpj": _cnpj(b["CNPJ"]),
            "segmento": b["Segmento da Empresa"], # B2G / B2B
            "area": b["Área de atuação Empresa"],
            "prioridade_suporte": b["Ordem de Priorização (Suporte)"],
            "status_contrato": b["Status do Contrato"],  # Ativa / Cancelada
            "municipio": b["Município"],
            "criado_em": data_bitrix(b["Criado em"]),
        })

    def pontos(self) -> pd.DataFrame:
        b = self._ler("bitrix_pontos")
        return pd.DataFrame({
            "ponto_id": b["ID"],
            "cliente_id": b["Cliente (ID da empresa)"],
            "nome": b["Nome do Ponto"],
            "etiqueta": _etiqueta(b["Etiqueta"]), # chave com o Zabbix
            "ativo_flag": b["Ponto Ativo"].eq("sim"),
            "inicio": data_bitrix(b["Data Início Contrato"]),
            "fim": data_bitrix(b["Data Fim Contrato"]),
            "criado_em": data_bitrix(b["Criado em"]),
        })

    def chamados(self) -> pd.DataFrame:
        b = self._ler("bitrix_chamados_suporte")
        df = pd.DataFrame({
            "chamado_id": b["ID"],
            "cliente_id": b["Cliente (ID da empresa)"],
            "ponto_id": b["Pontos (ID do ponto)"],
            "problema": b["[Suporte] - Problema"],
            "causa_raiz": b["[Suporte] - Causa Raiz"],
            "escalonamento": b["[Suporte] Escalonamento"],
            "abertura": data_bitrix(b["Data Criação do Ticket"]),
            "fechamento": data_bitrix(b["Data de fechamento"]),
            "prazo_sla": data_bitrix(b["[Suporte] - Prazo (SLA)"]),
            # Título termina com "(Negócio repetido)" quando já havia chamado parecido
            "repetido": b["Título"].str.contains("repetido", na=False),
        })
        return df

    def cancelamentos(self) -> pd.DataFrame:
        b = self._ler("bitrix_cancelamentos")
        return pd.DataFrame({
            "cancelamento_id": b["ID"],
            "cliente_id": b["Cliente (ID da empresa)"],
            "tipo": b["[Cancelamento] - Tipo de cancelamento"],  # Contrato completo / Ponto(s) específico(s)
            "motivo_texto": b["[Cancelamento] - Motivo do cancelamento"],
            # ATENÇÃO: campo [Sugerido] ainda não existe no Bitrix real.
            "categoria": b["[Sugerido] Categoria do motivo"],
            "valor_mensal": b["[Sugerido] Valor mensal impactado"],
            "data": data_bitrix(b["Criado em"]),
            "data_efetiva": data_bitrix(b["[Sugerido] Data efetiva da desativação"]),
            "pontos_ids": _chave_texto(b["[Cancelamento] - Pontos"]).map(
                lambda ids: tuple(int(ponto) for ponto in ids.split(";") if ponto.strip()),
                na_action="ignore",
            ),
        })

    def faturamento(self) -> pd.DataFrame:
        b = self._ler("bitrix_faturamento")
        return pd.DataFrame({
            "cliente_id": b["Cliente (ID da empresa)"],
            "competencia": data_omie(b["Competência a Faturar"]),
            "vigencia_fim": data_omie(b["Vigência Fim"]),
            "valor": b["Valor Bruto da Nota"],
            "pontos_faturados": b["Quantidade de pontos faturados"],
            "numero_fiscal": _chave_texto(b["Número NFCom"]).replace("", pd.NA),
            "periodicidade": b["Periodicidade"],
        })

    # Omie 
    def titulos(self) -> pd.DataFrame:
        """Contas a receber, já com `cliente_id` do Bitrix (ligação por CNPJ)."""
        cr = self._ler("omie_contas_receber")
        oc = self._ler("omie_clientes")[["codigo_cliente_omie", "cnpj_cpf"]].copy()
        oc["cnpj"] = _cnpj(oc.pop("cnpj_cpf"))
        oc["codigo_cliente_omie"] = _chave_texto(oc["codigo_cliente_omie"]).replace("", pd.NA)
        oc["cnpj"] = oc["cnpj"].where(oc["codigo_cliente_omie"].notna())
        cr["codigo_cliente_omie"] = _chave_texto(cr["codigo_cliente_fornecedor"]).replace("", pd.NA)
        emp = self.empresas()[["cliente_id", "cnpj"]].dropna(subset=["cliente_id"])

        ponte = self._cruzar(oc, emp, chave="cnpj", juncao="omie_clientes → empresas")
        df = self._cruzar(
            cr, ponte[["codigo_cliente_omie", "cliente_id"]],
            chave="codigo_cliente_omie", juncao="titulos → ponte Omie/Bitrix",
        )
        return pd.DataFrame({
            "titulo_id": df["codigo_lancamento_omie"],
            "cliente_id": df["cliente_id"],
            "vencimento": data_omie(df["data_vencimento"]),
            "pagamento": data_omie(df["data_pagamento"]),   # vazio = não pago
            "valor": df["valor_documento"],
            "emissao": data_omie(df["data_emissao"]),
            "registro": data_omie(df["data_registro"]),
            "numero_fiscal": _chave_texto(df["numero_documento_fiscal"]).replace("", pd.NA),
        })

    # Zabbix
    def eventos(self) -> pd.DataFrame:
        """Uma linha por PROBLEMA (não por linha do Zabbix).

        No Zabbix cada problema tem 2 linhas: abertura (value=1) e recuperação
        (value=0). A abertura aponta para a recuperação por `r_eventid`.
        Duração = clock da recuperação - clock da abertura.
        Se r_eventid == 0, a extração não registra recuperação (`fim` vazio).
        """
        z = self._ler("zabbix_eventos")
        z["quando"] = data_zabbix(z["clock"])
        aberturas = z[z["value"] == 1].copy()
        recuperacao = z[z["value"] == 0].dropna(subset=["eventid"]).set_index("eventid")["quando"]
        aberturas["fim"] = aberturas["r_eventid"].map(recuperacao)
        referenciadas = aberturas["r_eventid"].notna() & aberturas["r_eventid"].ne(0)
        self._registrar_orfaos("zabbix_aberturas → recuperacoes",
                               int((referenciadas & aberturas["fim"].isna()).sum()))

        aberturas["etiqueta"] = _etiqueta(aberturas["tag_CODIGO_INTEGRACAO_PONTO_ACESSO"])
        pts = self.pontos()[["ponto_id", "cliente_id", "etiqueta"]].dropna(subset=["ponto_id", "cliente_id"])
        aberturas = self._cruzar(
            aberturas, pts, chave="etiqueta", juncao="zabbix_aberturas → pontos",
        )
        out = pd.DataFrame({
            "evento_id": aberturas["eventid"],
            "ponto_id": aberturas["ponto_id"],
            "cliente_id": aberturas["cliente_id"],
            "tipo": aberturas["name"],
            "severidade": aberturas["severity"],   # 2 atenção … 5 desastre
            "inicio": aberturas["quando"],
            "fim": aberturas["fim"],
        })
        out["duracao_min"] = (out["fim"] - out["inicio"]).dt.total_seconds() / 60
        return out



# Esqueleto da integração futura: fora do escopo do desafio
class FonteAPI(Fonte):
    """Mesma interface, mas buscando dados nos sistemas reais.

    Mapa de endpoints:
        Bitrix24 REST  
                    crm.company.list            -> empresas()
                    crm.item.list (SPA Pontos)  -> pontos()
                    crm.item.list (SPA Cancel.) -> cancelamentos()
                    crm.item.list (SPA Fatura.) -> faturamento()
                    tasks/crm (pipeline Suporte)-> chamados()
        Omie           
                    financas/contareceber  ListarContasReceber -> titulos()
                    geral/clientes         ListarClientes      -> (ponte por CNPJ)
        Zabbix JSON-RPC event.get (value 0/1, r_eventid)         -> eventos()
    Credenciais devem vir de variáveis de ambiente (nunca no código).
    """

    def _nao_implementado(self):
        raise NotImplementedError("Integração via API prevista para fase futura.")

    def empresas(self): self._nao_implementado()
    def pontos(self): self._nao_implementado()
    def chamados(self): self._nao_implementado()
    def cancelamentos(self): self._nao_implementado()
    def faturamento(self): self._nao_implementado()
    def titulos(self): self._nao_implementado()
    def eventos(self): self._nao_implementado()
