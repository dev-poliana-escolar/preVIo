import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from motor import preve_risco


class FonteEmpresasFake:
    def __init__(self, empresas):
        self._empresas = empresas
        self._vazio = pd.DataFrame(columns=["cliente_id"])

    def empresas(self):
        return self._empresas

    def pontos(self):
        return self._vazio

    def chamados(self):
        return self._vazio

    def cancelamentos(self):
        return self._vazio

    def faturamento(self):
        return self._vazio

    def titulos(self):
        return self._vazio

    def eventos(self):
        return self._vazio


class PrevisaoRiscoTests(unittest.TestCase):
    def test_prever_ativos_calcula_risco_e_indica_motivo(self):
        treino = pd.DataFrame(
            0.0,
            index=range(21),
            columns=preve_risco.FEATURES,
        )
        treino["chamados_repetidos"] = np.arange(21)
        treino["cancelou"] = (treino["chamados_repetidos"] >= 10).astype(int)
        modelo = preve_risco.treinar(treino)

        empresas = pd.DataFrame({
            "cliente_id": [1, 2, 3, 4, 5, 6],
            "nome": [
                "Cliente A", "Cliente B", "Cliente C",
                "Cliente D", "Cliente E", "Cliente Cancelado",
            ],
            "status_contrato": [
                "Ativa", "Ativa", "Ativa", "Ativa", "Ativa", "Cancelada",
            ],
            "segmento": ["B2B"] * 6,
            "municipio": ["Natal"] * 6,
        })
        indicadores = {}
        for cliente_id, chamados_repetidos in enumerate(
            [0, 5, 10, 15, 20], start=1
        ):
            indicadores[cliente_id] = {
                **{feature: 0.0 for feature in preve_risco.FEATURES},
                "chamados_repetidos": chamados_repetidos,
            }

        with patch(
            "motor.preve_risco.indicadores_cliente",
            side_effect=lambda _fonte, cliente_id, _data_ref, _empresa:
                indicadores[cliente_id],
        ):
            resultado = preve_risco.prever_ativos(
                FonteEmpresasFake(empresas),
                modelo,
                "2026-06-30",
            )

        self.assertEqual(resultado["cliente_id"].tolist(), [5, 4, 3, 2, 1])
        self.assertNotIn(6, resultado["cliente_id"].tolist())
        self.assertTrue(resultado["probabilidade"].between(0, 1).all())
        self.assertTrue(
            resultado["probabilidade"].is_monotonic_decreasing
        )
        self.assertEqual(resultado.iloc[0]["faixa"], "Alto")

        motivos = resultado.iloc[0]["motivos"]
        self.assertIn(
            "Problemas recorrentes",
            [motivo["fator"] for motivo in motivos],
        )
        self.assertTrue(all(motivo["peso"] > 0 for motivo in motivos))


if __name__ == "__main__":
    unittest.main()
