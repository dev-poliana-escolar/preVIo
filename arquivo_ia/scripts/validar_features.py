"""Verifica a consolidação com as planilhas reais: python -m arquivo_ia.scripts.validar_features."""
import logging

import pandas as pd
from pandas.testing import assert_frame_equal

from conectores.fontes import FonteArquivos
from motor.features import consolidar_clientes
from motor.preve_risco import PASTA_DADOS, preparar_base_clientes


CORTE = pd.Timestamp("2026-03-02 12:00:00")
CHAVE_FISCAL = ["cliente_id", "numero_fiscal"]


def _sem_futuro(dados: dict[str, pd.DataFrame], corte: pd.Timestamp) -> dict[str, pd.DataFrame]:
    """Simula o extrato disponível no corte, mantendo o universo de IDs."""
    visivel = {nome: tabela.copy() for nome, tabela in dados.items()}
    for tabela, campo in (
        ("pontos", "criado_em"), ("eventos", "inicio"), ("chamados", "abertura"),
    ):
        visivel[tabela] = visivel[tabela].loc[visivel[tabela][campo].le(corte)].copy()
    for tabela, campo in (
        ("empresas", "criado_em"), ("pontos", "inicio"), ("pontos", "fim"),
        ("eventos", "fim"), ("chamados", "fechamento"),
    ):
        visivel[tabela][campo] = visivel[tabela][campo].where(visivel[tabela][campo].le(corte))
    # Campos de estado do extrato completo são indisponíveis no histórico.
    for tabela, coluna in (
        ("empresas", "status_contrato"), ("pontos", "ativo_flag"), ("eventos", "duracao_min"),
    ):
        visivel[tabela] = visivel[tabela].drop(columns=coluna)

    # O corte deste teste é intradiário. Datas Omie do próprio dia ainda
    # não são conhecidas, pois a planilha não fornece a hora.
    dia = corte.normalize()
    titulos = visivel["titulos"]
    titulos = titulos.loc[titulos["emissao"].lt(dia) & titulos["registro"].lt(dia)].copy()
    titulos["pagamento"] = titulos["pagamento"].where(titulos["pagamento"].lt(dia))
    visivel["titulos"] = titulos
    chaves = pd.MultiIndex.from_frame(titulos[CHAVE_FISCAL].dropna())
    notas = visivel["faturamento"]
    visivel["faturamento"] = notas.loc[
        pd.MultiIndex.from_frame(notas[CHAVE_FISCAL]).isin(chaves) & notas["competencia"].le(corte)
    ]
    visivel["cancelamentos"] = visivel["cancelamentos"].iloc[0:0]
    return visivel


def _validar_limites() -> None:
    """Exercita limites de data com resultados conhecidos por construção."""
    corte = pd.Timestamp("2026-03-02 12:00:00")

    def tabela(colunas, linhas, datas=()):
        df = pd.DataFrame(linhas, columns=colunas.split())
        for coluna in datas:
            df[coluna] = pd.to_datetime(df[coluna], format="mixed")
        return df

    dados = {
        "empresas": tabela("cliente_id criado_em", [(1, "2026-01-01"), (2, "2026-01-01")], ["criado_em"]),
        "pontos": tabela("cliente_id ponto_id criado_em inicio fim", [
            (1, 101, "2026-01-01", "2026-01-01", "2026-03-03"),
            (1, 102, "2026-01-02", "2026-01-02", corte),
        ], ["criado_em", "inicio", "fim"]),
        "eventos": tabela("cliente_id ponto_id inicio fim", [
            (1, 101, "2026-02-22 12:00", "2026-02-24 12:00"),
            (1, 101, "2026-03-02 10:00", "2026-03-02 13:00"),
            (1, 101, "2026-03-02 11:30", None),
            (1, 102, corte, None),
            (1, 101, "2026-03-02 12:00:01", None),
        ], ["inicio", "fim"]),
        "chamados": tabela("cliente_id abertura fechamento prazo_sla repetido", [
            (1, corte, "2026-03-03", corte, False),
            (1, "2026-03-01", "2026-03-03", "2026-03-02 08:00", True),
            (1, "2026-03-03", None, "2026-03-04", True),
        ], ["abertura", "fechamento", "prazo_sla"]),
        "titulos": tabela("cliente_id numero_fiscal emissao registro vencimento pagamento valor", [
            (1, "1", "2026-01-01", "2026-01-01", "2026-01-10", "2026-01-09", 100),
            (1, "2", "2026-02-01", "2026-02-01", "2026-02-20", "2026-03-02", 80),
            (1, "3", "2026-02-01", "2026-03-02", "2026-02-20", None, 999),
        ], ["emissao", "registro", "vencimento", "pagamento"]),
        "faturamento": tabela("cliente_id numero_fiscal competencia vigencia_fim valor pontos_faturados periodicidade", [
            (1, "1", "2026-01-01", "2026-04-01", 100, 4, "Mensal"),
            (1, "2", "2026-02-01", "2026-04-01", 80, 3, "Mensal"),
            (1, "3", "2026-02-01", "2027-01-01", 999, 7, "Mensal"),
        ], ["competencia", "vigencia_fim"]),
        "cancelamentos": tabela("cliente_id tipo data_efetiva valor_mensal", [
            (1, "Contrato completo", corte, 900),
            (1, "Ponto(s) específico(s)", "2026-03-03", 20),
            (1, "Contrato completo", None, 500),
        ], ["data_efetiva"]),
    }
    dados["eventos"]["severidade"] = [2, 3, 4, 5, 5]
    resultado = consolidar_clientes(dados, corte).set_index("cliente_id")
    esperado = {
        "dias_desde_ativacao": 60, "pontos_ativos": 1, "pontos_ativos_perdidos_30d": 1,
        "quedas_por_ponto_ativo_30d": 4, "tendencia_quedas_7d_vs_23d": 3 / 7 - 1 / 23,
        "violacoes_sla_30d": 1, "severidade_media_zabbix_30d": 3.5,
        "quedas_7d": 4, "quedas_30d": 4, "minutos_queda_7d": 1590,
        "minutos_queda_30d": 3030, "pontos_afetados_7d": 2,
        "chamados_abertos": 2, "chamados_semelhantes": 1, "violacoes_sla": 1,
        "receita_recorrente_atual": 80, "receita_recorrente_anterior": 100,
        "variacao_receita_rs": -20, "variacao_receita_pct": -20,
        "pontos_faturados_perdidos": 1, "dias_ate_fim_vigencia": 30,
        "saldo_vencido": 80, "dias_atraso_max": 10,
        "alvo_cancelamento_total": False, "alvo_cancelamento_parcial": True,
        "alvo_qtd_cancelamentos": 1, "alvo_valor_mensal_impactado": 20,
    }
    for coluna, valor in esperado.items():
        obtido = resultado.at[1, coluna]
        assert obtido == valor, f"{coluna}: esperado {valor}, obtido {obtido}"
    assert resultado.loc[2, [coluna for coluna in esperado if not coluna.startswith("alvo_")]].isna().all()


def _contar_orfaos(dados: dict[str, pd.DataFrame], fonte: FonteArquivos) -> dict[str, int]:
    orfaos = fonte.orfaos.copy()
    empresas = dados["empresas"]["cliente_id"]
    for tabela in ("pontos", "chamados", "cancelamentos", "faturamento", "titulos", "eventos"):
        orfaos[f"{tabela} → empresas"] = int((~dados[tabela]["cliente_id"].isin(empresas)).sum())

    pontos = pd.MultiIndex.from_frame(dados["pontos"][["cliente_id", "ponto_id"]])
    for tabela, ligacoes in (
        ("chamados", dados["chamados"][["cliente_id", "ponto_id"]]),
        ("cancelamentos", dados["cancelamentos"][["cliente_id", "pontos_ids"]]
         .explode("pontos_ids").rename(columns={"pontos_ids": "ponto_id"})),
    ):
        orfaos[f"{tabela} → pontos da empresa"] = int((~pd.MultiIndex.from_frame(ligacoes).isin(pontos)).sum())

    for esquerda, direita in (("faturamento", "titulos"), ("titulos", "faturamento")):
        chaves = pd.MultiIndex.from_frame(dados[direita][CHAVE_FISCAL].dropna())
        orfaos[f"{esquerda} → {direita} por número fiscal"] = int(
            (~pd.MultiIndex.from_frame(dados[esquerda][CHAVE_FISCAL]).isin(chaves)).sum()
        )
    return orfaos


def main() -> None:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    _validar_limites()
    fonte = FonteArquivos(PASTA_DADOS, usar_cache=False)
    final = preparar_base_clientes(CORTE, fonte)
    dados = fonte.carregar_tudo()
    assert final["cliente_id"].is_unique
    assert final["cliente_id"].tolist() == dados["empresas"]["cliente_id"].tolist()

    features = final.columns[~final.columns.str.startswith("alvo_")]
    extrato = _sem_futuro(dados, CORTE)
    assert len(extrato["eventos"]) < len(dados["eventos"])
    assert len(extrato["titulos"]) < len(dados["titulos"])
    assert_frame_equal(final[features], consolidar_clientes(extrato, CORTE)[features])

    cancelamentos = dados["cancelamentos"]
    posteriores = cancelamentos.loc[cancelamentos["data_efetiva"].gt(CORTE)]
    assert final["alvo_qtd_cancelamentos"].sum() == len(posteriores) > 0
    assert abs(final["alvo_valor_mensal_impactado"].sum() - posteriores["valor_mensal"].sum()) < 0.01
    for coluna, tipo in (("total", "Contrato completo"), ("parcial", "Ponto(s) específico(s)")):
        ids = posteriores.loc[posteriores["tipo"].eq(tipo), "cliente_id"]
        assert set(final.loc[final[f"alvo_cancelamento_{coluna}"], "cliente_id"]) == set(ids)

    indicadores = final[features.drop(["cliente_id", "data_corte"])]
    cobertura = pd.DataFrame({
        "nulos": indicadores.isna().sum(),
        "zeros": indicadores.eq(0).sum(),
        "outros": (indicadores.notna() & indicadores.ne(0)).sum(),
    })
    total = final["alvo_cancelamento_total"]
    parcial = final["alvo_cancelamento_parcial"]
    print(f"Corte: {CORTE} (Fortaleza)")
    print(f"Linhas: {len(final)} | IDs únicos: {final['cliente_id'].nunique()}")
    print("Órfãos por vínculo:")
    for juncao, quantidade in _contar_orfaos(dados, fonte).items():
        print(f"  {juncao}: {quantidade}")
    print(f"Clientes com pelo menos um indicador nulo: {indicadores.isna().any(axis=1).sum()}")
    print(cobertura.to_string())
    print("Alvos pós-corte por cliente:")
    print(f"  Só total: {(total & ~parcial).sum()} | Só parcial: {(parcial & ~total).sum()}")
    print(f"  Ambos: {(total & parcial).sum()} | Sem evento observado: {(~total & ~parcial).sum()}")
    print(f"  Eventos: {len(posteriores)} | Valor mensal somado: R$ {posteriores['valor_mensal'].sum():.2f}")
    print("Validação temporal aprovada: igualdade com o extrato no corte e casos de fronteira.")


if __name__ == "__main__":
    main()
