import pandas as pd
import numpy as np
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression

from conectores.fontes import Fonte


# Cada métrica mapeia para (Motivo legível, Ação sugerida)
MAPA_MOTIVOS = {
    "chamados_recentes": (
        "Alto volume de chamados nos últimos 90 dias",
        "Acionar suporte técnico sênior para revisão preventiva"
    ),
    "variacao_chamados": (
        "Aumento brusco na abertura de chamados",
        "Contatar o ponto focal para mapear gargalos operacionais"
    ),
    "chamados_repetidos": (
        "Reincidência de chamados sem solução definitiva",
        "Escalar problema recorrente para engenharia/nível 3"
    ),
    "indisponibilidade_recente": (
        "Quedas frequentes de indisponibilidade",
        "Apresentar plano de estabilização e redundância de link"
    ),
    "duracao_indisponibilidade_min": (
        "Tempo elevado fora do ar",
        "Avaliar compensação em SLA e reunião de alinhamento técnico"
    ),
    "indisponibilidade_nao_resolvida": (
        "Incidente de indisponibilidade ainda em aberto",
        "Prioridade máxima: resolver incidente aberto imediatamente"
    ),
    "latencia_recente": (
        "Picos recorrentes de latência",
        "Realizar diagnóstico de rota e qualidade de banda"
    ),
    "duracao_latencia_min": (
        "Períodos prolongados de lentidão/latência",
        "Otimizar roteamento e revisar capacidade contratada"
    ),
    "oscilacao_recente": (
        "Oscilações constantes na conexão (flapping)",
        "Agendar visita técnica (NOI) para verificar equipamento/sinal"
    ),
    "duracao_oscilacao_min": (
        "Tempo acumulado alto de instabilidade de link",
        "Trocar equipamento local (CPE) e monitorar por 7 dias"
    ),
    "perda_pacotes_recente": (
        "Eventos frequentes de perda de pacotes",
        "Inspecionar enlaces físicos e perda na última milha"
    ),
    "duracao_perda_pacotes_min": (
        "Duração elevada de perda de pacotes na rede",
        "Revisar qualidade do circuito junto à operadora/backbone"
    ),
    "tempo_medio_resolucao_horas": (
        "Demora excessiva para resolver chamados",
        "Revisar fila de atendimento dedicada a este cliente"
    ),
    "chamados_abertos": (
        "Acúmulo de chamados ainda em aberto",
        "Mutirão técnico para encerrar pendências do cliente"
    ),
    "chamados_fora_sla": (
        "Descumprimento recorrente de prazo (SLA)",
        "Reunião de CS para recuperação de confiança e ajuste de SLA"
    ),
    "titulos_atrasados": (
        "Faturas em atraso nos últimos 90 dias",
        "Acionar financeiro/CS para renegociação amigável"
    ),
    "valor_titulos_atrasados": (
        "Valor financeiro elevado em atraso",
        "Oferecer parcelamento ou revisão de plano adequado ao uso"
    ),
    "variacao_pontos": (
        "Redução no número de pontos ativos (downgrade)",
        "Mapear risco de contração e propor plano de retenção"
    ),
    "contrato_vencendo": (
        "Vigência do contrato próxima do vencimento (≤ 60 dias)",
        "Iniciar tratativa comercial antecipada de renovação"
    ),
}

COLUNAS_FEATURES = list(MAPA_MOTIVOS.keys())


def _construir_base_vetorizada(fonte: Fonte) -> pd.DataFrame:
    """
    Calcula os indicadores de TODOS os clientes (ativos e cancelados) de forma
    100% vetorizada com groupby/merge (~1s para 1.000 empresas e 190k eventos).
    """
    empresas = fonte.empresas()
    cancelamentos = fonte.cancelamentos()
    chamados = fonte.chamados()
    eventos = fonte.eventos()
    titulos = fonte.titulos()
    pontos = fonte.pontos()
    faturamento = fonte.faturamento()

    status_norm = empresas["status_contrato"].astype("string").str.strip().str.casefold()

    ativos = empresas[status_norm.eq("ativa")][["cliente_id", "nome"]].copy()
    cancelados = empresas[status_norm.eq("cancelada")][["cliente_id", "nome"]].copy()

    canc_full = (
        cancelamentos[cancelamentos["tipo"] == "Contrato completo"]
        .sort_values("data")
        .drop_duplicates("cliente_id")
    )
    cancelados = cancelados.merge(
        canc_full[["cliente_id", "data"]], on="cliente_id", how="inner"
    ).rename(columns={"data": "data_referencia"})

    datas_corte = [
        chamados["abertura"].max(),
        eventos["inicio"].max(),
        titulos["vencimento"].max(),
    ]
    datas_validas = [d for d in datas_corte if pd.notna(d)]
    data_hoje = max(datas_validas) if datas_validas else pd.Timestamp.now().normalize()

    ativos["data_referencia"] = data_hoje
    ativos["churn"] = 0
    cancelados["churn"] = 1

    base = pd.concat([cancelados, ativos], ignore_index=True)
    base["inicio_recente"] = base["data_referencia"] - pd.Timedelta(days=90)
    base["inicio_anterior"] = base["inicio_recente"] - pd.Timedelta(days=90)

    # 1. Chamados e SLA
    ch = chamados.merge(
        base[["cliente_id", "inicio_anterior", "inicio_recente", "data_referencia"]],
        on="cliente_id",
        how="inner",
    )
    ch_rec = ch[(ch["abertura"] >= ch["inicio_recente"]) & (ch["abertura"] <= ch["data_referencia"])].copy()
    ch_ant = ch[(ch["abertura"] >= ch["inicio_anterior"]) & (ch["abertura"] < ch["inicio_recente"])]

    ch_rec["tempo_res"] = (ch_rec["fechamento"] - ch_rec["abertura"]).dt.total_seconds() / 3600
    ch_rec["fora_sla"] = (
        (ch_rec["fechamento"].notna() & ch_rec["prazo_sla"].notna() & (ch_rec["fechamento"] > ch_rec["prazo_sla"]))
        | (ch_rec["fechamento"].isna() & ch_rec["prazo_sla"].notna() & (ch_rec["prazo_sla"] < ch_rec["data_referencia"]))
    )

    agg_ch_rec = ch_rec.groupby("cliente_id").agg(
        chamados_recentes=("abertura", "count"),
        chamados_repetidos=("repetido", "sum"),
        tempo_medio_resolucao_horas=("tempo_res", "mean"),
        chamados_abertos=("fechamento", lambda s: s.isna().sum()),
        chamados_fora_sla=("fora_sla", "sum"),
    ).reset_index()

    agg_ch_ant = ch_ant.groupby("cliente_id").size().rename("chamados_anteriores").reset_index()

    # 2. Eventos Zabbix
    ev = eventos.merge(
        base[["cliente_id", "inicio_recente", "data_referencia"]],
        on="cliente_id",
        how="inner",
    )
    ev_rec = ev[(ev["inicio"] >= ev["inicio_recente"]) & (ev["inicio"] <= ev["data_referencia"])].copy()

    def _agg_evento(df_ev: pd.DataFrame, padrao: str, prefixo: str) -> pd.DataFrame:
        sub = df_ev[df_ev["tipo"].str.contains(padrao, case=False, na=False)]
        return sub.groupby("cliente_id").agg(
            **{
                f"{prefixo}_recente": ("inicio", "count"),
                f"duracao_{prefixo}_min": ("duracao_min", "sum"),
                f"{prefixo}_nao_resolvida": ("fim", lambda s: s.isna().sum()),
            }
        ).reset_index()

    agg_indis = _agg_evento(ev_rec, "indisponibilidade", "indisponibilidade")
    agg_lat = _agg_evento(ev_rec, "latência|latencia", "latencia")
    agg_osc = _agg_evento(ev_rec, "oscilação|oscilacao", "oscilacao")
    agg_perda = _agg_evento(ev_rec, "perda de pacotes", "perda_pacotes")

    # 3. Financeiro (Omie)
    ti = titulos.merge(
        base[["cliente_id", "inicio_recente", "data_referencia"]],
        on="cliente_id",
        how="inner",
    )
    ti_rec = ti[(ti["vencimento"] >= ti["inicio_recente"]) & (ti["vencimento"] <= ti["data_referencia"])].copy()
    mask_atraso = (
        ((ti_rec["vencimento"] < ti_rec["data_referencia"]) & (ti_rec["pagamento"].isna() | (ti_rec["pagamento"] > ti_rec["data_referencia"])))
        | (ti_rec["pagamento"].notna() & (ti_rec["pagamento"] <= ti_rec["data_referencia"]) & (ti_rec["pagamento"] > ti_rec["vencimento"]))
    )
    agg_fin = ti_rec[mask_atraso].groupby("cliente_id").agg(
        titulos_atrasados=("valor", "count"),
        valor_titulos_atrasados=("valor", "sum"),
    ).reset_index()

    # 4. Pontos ativos (contração/downgrade)
    pt = pontos.merge(
        base[["cliente_id", "inicio_recente", "data_referencia"]],
        on="cliente_id",
        how="inner",
    )
    pt_ant = (
        pt[(pt["inicio"] <= pt["inicio_recente"]) & (pt["fim"].isna() | (pt["fim"] > pt["inicio_recente"]))]
        .groupby("cliente_id").size().rename("pontos_anteriores").reset_index()
    )
    pt_rec = (
        pt[(pt["inicio"] <= pt["data_referencia"]) & (pt["fim"].isna() | (pt["fim"] > pt["data_referencia"]))]
        .groupby("cliente_id").size().rename("pontos_recentes").reset_index()
    )

    # 5. Vigência do contrato próxima do fim (Bitrix Faturamento)
    fat = faturamento.merge(base[["cliente_id", "data_referencia"]], on="cliente_id", how="inner")
    vig = fat.groupby("cliente_id")["vigencia_fim"].max().reset_index()
    vig = vig.merge(base[["cliente_id", "data_referencia"]], on="cliente_id", how="inner")
    dias_fim = (vig["vigencia_fim"] - vig["data_referencia"]).dt.days
    vig["contrato_vencendo"] = ((dias_fim >= 0) & (dias_fim <= 60)).astype(int)

    # Junta todas as tabelas na base única
    df_full = base.copy()
    for tabela in [
        agg_ch_rec, agg_ch_ant, agg_indis, agg_lat, agg_osc, agg_perda,
        agg_fin, pt_ant, pt_rec, vig[["cliente_id", "contrato_vencendo"]]
    ]:
        df_full = df_full.merge(tabela, on="cliente_id", how="left")

    colunas_zero = [
        "chamados_recentes", "chamados_anteriores", "chamados_repetidos",
        "chamados_abertos", "chamados_fora_sla",
        "indisponibilidade_recente", "duracao_indisponibilidade_min", "indisponibilidade_nao_resolvida",
        "latencia_recente", "duracao_latencia_min",
        "oscilacao_recente", "duracao_oscilacao_min",
        "perda_pacotes_recente", "duracao_perda_pacotes_min",
        "titulos_atrasados", "valor_titulos_atrasados",
        "pontos_anteriores", "pontos_recentes", "contrato_vencendo",
    ]
    for col in colunas_zero:
        if col not in df_full.columns:
            df_full[col] = 0.0
        df_full[col] = df_full[col].fillna(0)

    df_full["variacao_chamados"] = np.where(
        df_full["chamados_anteriores"] > 0,
        (df_full["chamados_recentes"] - df_full["chamados_anteriores"]) / df_full["chamados_anteriores"],
        0.0,
    )
    df_full["variacao_pontos"] = df_full["pontos_recentes"] - df_full["pontos_anteriores"]

    return df_full


def classificar_risco(fonte: Fonte) -> list[dict]:
    """
    Treina o modelo comparando cancelados (1) vs ativos (0) e retorna a lista
    de clientes ativos ordenada por risco, com múltiplos motivos e ações.
    """
    df_full = _construir_base_vetorizada(fonte)
    df_ativos = df_full[df_full["churn"] == 0].reset_index(drop=True)

    if df_ativos.empty:
        return []

    X_train = df_full[COLUNAS_FEATURES].replace([np.inf, -np.inf], np.nan)
    y_train = df_full["churn"]

    modelo = Pipeline([
        ("imputer", SimpleImputer(strategy="constant", fill_value=0)),
        ("scaler", StandardScaler()),
        ("clf", LogisticRegression(class_weight="balanced", max_iter=500, random_state=42)),
    ])
    modelo.fit(X_train, y_train)

    X_ativos = df_ativos[COLUNAS_FEATURES].replace([np.inf, -np.inf], np.nan)
    X_ativos_imp = modelo.named_steps["imputer"].transform(X_ativos)
    X_ativos_scaled = modelo.named_steps["scaler"].transform(X_ativos_imp)
    coeficientes = modelo.named_steps["clf"].coef_[0]

    probabilidades = modelo.predict_proba(X_ativos)[:, 1]
    contribuicoes = X_ativos_scaled * coeficientes

    # Evita duplicar motivos parecidos (ex: quantidade e duração do mesmo problema)
    grupo_feature = {
        "indisponibilidade_recente": "indisponibilidade",
        "duracao_indisponibilidade_min": "indisponibilidade",
        "latencia_recente": "latencia",
        "duracao_latencia_min": "latencia",
        "oscilacao_recente": "oscilacao",
        "duracao_oscilacao_min": "oscilacao",
        "perda_pacotes_recente": "perda_pacotes",
        "duracao_perda_pacotes_min": "perda_pacotes",
        "titulos_atrasados": "financeiro",
        "valor_titulos_atrasados": "financeiro",
    }

    saida = []
    for idx, row in df_ativos.iterrows():
        score = int(round(probabilidades[idx] * 100))

        if score >= 70:
            nivel = "alto"
        elif score >= 40:
            nivel = "medio"
        else:
            nivel = "baixo"

        contrib_cliente = contribuicoes[idx]
        indices_ordenados = np.argsort(contrib_cliente)[::-1]

        motivos_lista = []
        acoes_lista = []
        grupos_usados = set()

        for i in indices_ordenados:
            # Só considera métricas que realmente puxaram o risco para cima
            if contrib_cliente[i] <= 0.15 or score < 25:
                break

            feat = COLUNAS_FEATURES[i]
            grupo = grupo_feature.get(feat, feat)
            if grupo in grupos_usados:
                continue

            grupos_usados.add(grupo)
            motivo_txt, acao_txt = MAPA_MOTIVOS[feat]
            motivos_lista.append(motivo_txt)
            acoes_lista.append(acao_txt)

            if len(motivos_lista) == 3:  # Até 3 motivos por cliente
                break

        if not motivos_lista:
            motivos_lista = ["Comportamento operacional dentro da normalidade"]
            acoes_lista = ["Manter rotina padrão de Sucesso do Cliente"]

        saida.append({
            "empresa": row["nome"],
            "score": score,
            "nivel": nivel,
            "motivos": motivos_lista,
            "acoes": acoes_lista,
            # Mantém compatibilidade caso algum trecho use texto simples
            "motivo": " • ".join(motivos_lista),
            "acao": " • ".join(acoes_lista),
        })

    saida.sort(key=lambda x: x["score"], reverse=True)
    return saida