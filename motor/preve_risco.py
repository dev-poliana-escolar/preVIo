"""Entrada do motor para a base consolidada e o cálculo legado."""
from pathlib import Path

import pandas as pd

from conectores.fontes import FUSO, Fonte, FonteArquivos
from motor.features import consolidar_clientes


PASTA_DADOS = Path(__file__).resolve().parents[1] / "dados"


def preparar_base_clientes(data_corte: pd.Timestamp | str, fonte: Fonte | None = None) -> pd.DataFrame:
    """Carrega a Fonte e consolida os indicadores e alvos por cliente."""
    if fonte is None:
        fonte = FonteArquivos(PASTA_DADOS)
    return consolidar_clientes(fonte.carregar_tudo(), data_corte)


def gerar_analise_risco(data_corte: pd.Timestamp | str | None = None):
    fonte = FonteArquivos(PASTA_DADOS)
    if data_corte is None:
        data_corte = pd.Timestamp.now(tz=FUSO)
    df = preparar_base_clientes(data_corte, fonte).merge(
        fonte.empresas()[["cliente_id", "nome"]], on="cliente_id", how="left", validate="one_to_one",
    )

    resultados = []
    for row in df.itertuples(index=False):
        if any(pd.isna(valor) for valor in (row.quedas_30d, row.chamados_abertos, row.dias_atraso_max)):
            resultados.append({
                "empresa": row.nome, "score": None, "nivel": "Dados insuficientes",
                "motivo": "Histórico operacional ou financeiro ausente",
                "acao": "Verificar cobertura das fontes",
            })
            continue

        score = min(100, int(row.quedas_30d * 10 + row.chamados_abertos * 5 + row.dias_atraso_max * 2))
        if score >= 70:
            nivel = "Alto"
            motivo = f"{int(row.quedas_30d)} quedas + {int(row.dias_atraso_max)} dias de atraso"
            acao = "Acionar Engenharia N2 urgente e pausar cobrança automática"
        elif score >= 40:
            nivel = "Médio"
            motivo = f"{int(row.quedas_30d)} quedas e {int(row.chamados_abertos)} chamados abertos"
            acao = "Agendar contato preventivo do Suporte"
        else:
            nivel = "Baixo"
            motivo = "Operação estável"
            acao = "Manter acompanhamento padrão"

        resultados.append({
            "empresa": row.nome,
            "score": score,
            "nivel": nivel,
            "motivo": motivo,
            "acao": acao,
        })

    return sorted(resultados, key=lambda resultado: resultado["score"] if resultado["score"] is not None else -1,
                  reverse=True)
