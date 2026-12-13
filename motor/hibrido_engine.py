"""Score tabular e triagem de retenção. Execute este módulo para treinar o pipeline."""
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import perf_counter

import joblib
import pandas as pd
from typesafe_sdk import Choice, RetryPolicy, TypeSafeClient, TypeSafeError

from conectores.fontes import FonteArquivos
from motor.diagnostico_sinal import preparar_particoes, pipeline_tabular, regressao_logistica

RAIZ = Path(__file__).resolve().parents[1]
AMOSTRA = RAIZ / "docs/benchmarks/baseline/amostra.json"
MODELO = RAIZ / "modelos/hibrido_logistica.joblib"
SEM_SINAIS = "Sem sinais críticos de risco no corte"
ACAO_ROTINA = "Manter acompanhamento de rotina (sem intervenção urgente)."

ROTULOS = {
    "chamados_abertos": "Chamados em aberto",
    "chamados_semelhantes": "Chamados repetidos até o corte",
    "violacoes_sla": "Violações de SLA até o corte",
    "variacao_receita_rs": "Variação mensal da receita (R$)",
    "variacao_receita_pct": "Variação mensal da receita (%)",
    "pontos_ativos_perdidos_30d": "Pontos desativados em 30 dias",
    "pontos_faturados_perdidos": "Redução mensal de pontos faturados",
    "dias_ate_fim_vigencia": "Dias até o fim da vigência",
    "saldo_vencido": "Saldo vencido no Omie (R$)",
    "dias_atraso_max": "Maior atraso no Omie (dias)",
}
for dias in (7, 30):
    ROTULOS.update({
        f"quedas_{dias}d": f"Quedas nos últimos {dias} dias",
        f"minutos_queda_{dias}d": f"Minutos de indisponibilidade em {dias} dias",
        f"pontos_afetados_{dias}d": f"Pontos afetados por quedas em {dias} dias",
    })

RESUMO = {"quedas_30d": "quedas_30d", "minutos_queda_30d": "minutos_queda_30d",
          "violacoes_sla_30d": "violacoes_sla_30d", "chamados_semelhantes": "chamados_repetidos",
          "dias_atraso_max": "dias_atraso_maximo", "saldo_vencido": "saldo_vencido"}
PROPOSTAS = {
    "Suporte": "Oferecer uma revisão técnica do serviço e combinar o retorno com o cliente.",
    "Comercial": "Confirmar as necessidades do cliente e alinhar os próximos passos do contrato.",
    "Financeiro": "Oferecer uma conferência do faturamento e esclarecer dúvidas sobre valores e prazos.",
}
ACOES = {
    "Suporte": "Conferir incidentes e chamados antes de propor uma revisão técnica.",
    "Comercial": "Revisar vigência e escopo do contrato antes de sugerir acompanhamento.",
    "Financeiro": "Conferir títulos e faturamento no Omie antes de propor contato.",
}
PERGUNTA = {"abordagem": Choice(instructions="Select the retention approach supported by the observed reasons.",
    criteria={"Suporte": "Review service quality, incidents or support tickets.",
              "Comercial": "Review contract scope, renewal or account needs.",
              "Financeiro": "Review billing, overdue amounts or payment timing."})}


def treinar(caminho=MODELO):
    amostra = json.loads(AMOSTRA.read_text())
    treino, _, colunas, _ = preparar_particoes(amostra, FonteArquivos(RAIZ / "dados"))
    pipeline = pipeline_tabular(regressao_logistica()).fit(treino[colunas], treino.alvo)
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=caminho.parent, delete=False) as arquivo:
        temporario = Path(arquivo.name)
    try:
        joblib.dump(pipeline, temporario, compress=3)
        temporario.replace(caminho)
    finally:
        temporario.unlink(missing_ok=True)
    return pipeline


def cliente_laya():
    return TypeSafeClient(base_url=os.getenv("TYPESAFE_BASE_URL", "http://127.0.0.1:11434"),
                          api_key=os.getenv("TYPESAFE_API_KEY", "ollama"), model="laya:latest",
                          timeout=30, retry=RetryPolicy(max_retries=0))


def numero(valor):
    if pd.isna(valor):
        return None
    valor = float(valor)
    return int(valor) if valor.is_integer() else round(valor, 4)


def sinal_de_risco(coluna, valor):
    if coluna not in ROTULOS or pd.isna(valor):
        return False
    if coluna == "dias_ate_fim_vigencia":
        return 0 <= valor <= 30
    if coluna in ("variacao_receita_rs", "variacao_receita_pct"):
        return valor < 0
    return valor > 0


def fatores(pipeline, entrada):
    # Somar ao atributo original a contribuição da sua flag de ausência.
    z = pipeline[:-1].transform(entrada)[0]
    termos = z * pipeline[-1].coef_[0]
    nomes = list(pipeline.feature_names_in_)
    pesos = termos[:len(nomes)].copy()
    pesos[pipeline[0].indicator_.features_] += termos[len(nomes):]
    observados = entrada.iloc[0]
    elegiveis = [nomes[i] for i in pesos.argsort(kind="stable")[::-1]
                 if pesos[i] > 0 and sinal_de_risco(nomes[i], observados[nomes[i]])]
    return elegiveis[:3] if len(elegiveis) >= 2 else []


def area_por_regras(top, linha):
    for coluna in top:
        valor = numero(linha[coluna])
        if valor is None:
            continue
        if coluna in ("dias_atraso_max", "saldo_vencido") and valor > 0:
            return "Financeiro"
        if coluna.startswith(("quedas_", "minutos_queda_", "chamados_", "violacoes_", "pontos_afetados_")) and valor > 0:
            return "Suporte"
        if coluna.startswith(("receita_", "variacao_", "dias_ate_", "pontos_")):
            return "Comercial"
    return "Comercial"


def avaliar_cliente(linha, empresa, pipeline, modo_acao="regras", cliente=None):
    """Recebe indicadores consolidados no corte e um cadastro de empresas() com o mesmo ID."""
    inicio = perf_counter()
    if modo_acao not in ("regras", "laya"):
        raise ValueError("modo_acao deve ser regras ou laya")
    if int(linha["cliente_id"]) != int(empresa["cliente_id"]) or empresa["segmento"] not in ("B2B", "B2G"):
        raise ValueError("Cadastro incompatível com o cliente ou segmento inválido")
    entrada = pd.DataFrame([{c: linha[c] for c in pipeline.feature_names_in_}], dtype=float)
    score = float(pipeline.predict_proba(entrada)[0, 1]) * 100
    faixa = "alto" if score >= 50 else "medio" if score >= 30 else "baixo"
    top = fatores(pipeline, entrada) if faixa != "baixo" else []
    resumo = {alias: numero(linha[col]) for col, alias in RESUMO.items()}
    motivos = []
    for col in top:
        valor = numero(linha[col])
        resumo[RESUMO.get(col, col)] = valor
        texto = str(valor).replace(".", ",")
        motivos.append(f"{ROTULOS[col]}: {texto}")
    area = area_por_regras(top, linha)
    origem = "logistica+regras"
    if not motivos:
        motivos = [SEM_SINAIS]
    if faixa == "baixo":
        area = "Monitoramento"
        origem = "logistica+monitoramento"
    elif modo_acao == "laya":
        state = {"score_risco": score, "motivos": motivos, "segmento": empresa["segmento"]}
        try:
            if cliente is None:
                with cliente_laya() as local:
                    resposta = local.system_one(state=state, questions=PERGUNTA)
            else:
                resposta = cliente.system_one(state=state, questions=PERGUNTA)
            area = resposta.choices["abordagem"].choice
            if area not in PROPOSTAS:
                raise ValueError("Abordagem fora do catálogo")
            origem = "logistica+laya:latest"
        except (TypeSafeError, KeyError, ValueError):
            area = area_por_regras(top, linha)
            origem = "logistica+regras_fallback"
    contato = "o gestor do contrato público" if empresa["segmento"] == "B2G" else "o responsável pela conta"
    return {"cliente_id": int(linha["cliente_id"]), "nome_cliente": empresa["nome"],
            "segmento": empresa["segmento"], "area_atuacao": empresa["area"],
            "score_risco": score, "faixa_risco": faixa,
            "motivos": motivos, "indicadores_resumo": resumo, "area_responsavel": area,
            "acao_sugerida": ACAO_ROTINA if faixa == "baixo" else f"{ACOES[area]} Validar a abordagem com {contato}.",
            "diretriz_proposta": PROPOSTAS.get(area), "origem": origem,
            "latencia_ms": round((perf_counter() - inicio) * 1000, 3)}


if __name__ == "__main__":
    treinar()
    print(MODELO)
