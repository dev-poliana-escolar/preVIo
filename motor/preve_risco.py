"""
Este módulo deve cruzar os dados fornecidos 
para gerar uma análise de risco de perda do cliente chamada 'gerar_analise_risco()'
Ela que será o motor de avaliação e de decisão.
"""
from conectores.fontes import *

# def gerar_analise_risco():
#     df_zabbix = buscar_dados_zabbix()
#     df_bitrix = buscar_dados_bitrix()
#     df_omie = buscar_dados_omie()

#     # Cruza os 3 sistemas pelo cliente_id
#     df = df_zabbix.merge(df_bitrix, on="cliente_id").merge(df_omie, on="cliente_id")

#     resultados = []
#     for _, row in df.iterrows():
#         #calculo simples de exemplo (ajustar quando ver os dados reais)
#         score = min(100, (row["quedas_mes"] * 10) + (row["chamados_abertos"] * 5) + (row["dias_atraso"] * 2))

#         if score >= 70:
#             nivel = "Alto"
#             motivo = f"{row['quedas_mes']} quedas + {row['dias_atraso']} dias de atraso"
#             acao = "Acionar Engenharia N2 urgente e pausar cobrança automática"
#         elif score >= 40:
#             nivel = "Médio"
#             motivo = f"{row['quedas_mes']} quedas e {row['chamados_abertos']} chamados recentes"
#             acao = "Agendar contato preventivo do Suporte"
#         else:
#             nivel = "Baixo"
#             motivo = "Operação estável"
#             acao = "Manter acompanhamento padrão"

#         resultados.append({
#             "empresa": row["empresa"],
#             "score": score,
#             "nivel": nivel,
#             "motivo": motivo,
#             "acao": acao,
#         })

#     # Ordena do maior risco para o menor
#     return sorted(resultados, key=lambda x: x["score"], reverse=True)