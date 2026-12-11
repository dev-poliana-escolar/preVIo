import pandas as pd

"""
Quando os dados ficticios chegarem trocar por: 'pd.read_csv('dados/arquivo.csv')' ou 'pd.read_json()'
"""

def buscar_dados_zabbix():
    # simula quedas e instabilidades
    return pd.DataFrame([
        {"cliente_id": 1, "empresa": "Prefeitura de Natal", "quedas_mes": 6},
        {"cliente_id": 2, "empresa": "Supermercado Nordestão", "quedas_mes": 1},
        {"cliente_id": 3, "empresa": "Tribunal Regional", "quedas_mes": 4},
    ])

def buscar_dados_bitrix():
    # simula chamados de suporte
    return pd.DataFrame([
        {"cliente_id": 1, "chamados_abertos": 5},
        {"cliente_id": 2, "chamados_abertos": 0},
        {"cliente_id": 3, "chamados_abertos": 3},
    ])

def buscar_dados_omie():
    # simula pagamentos e atrasos
    return pd.DataFrame([
        {"cliente_id": 1, "dias_atraso": 15},
        {"cliente_id": 2, "dias_atraso": 0},
        {"cliente_id": 3, "dias_atraso": 0},
    ])