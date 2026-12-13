import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from conectores.fontes import FonteArquivos
from motor import preve_risco


class PrevisaoRiscoTests(unittest.TestCase):
    def test_classificar_risco_ordena_ativos_pelo_risco(self):
        base = pd.DataFrame(
            0.0,
            index=range(16),
            columns=preve_risco.COLUNAS_FEATURES,
        )
        base["cliente_id"] = list(range(16))
        base["nome"] = [f"Cancelado {i}" for i in range(11)] + [
            "Cliente A", "Cliente B", "Cliente C",
            "Cliente D", "Cliente E",
        ]
        base["churn"] = [1] * 11 + [0] * 5
        base.loc[:10, "chamados_repetidos"] = np.arange(10, 21)
        base.loc[11:, "chamados_repetidos"] = [0, 5, 10, 15, 20]

        with patch(
            "motor.preve_risco._construir_base_vetorizada",
            return_value=base,
        ):
            resultado = preve_risco.classificar_risco(object())

        self.assertEqual(
            [item["empresa"] for item in resultado],
            ["Cliente E", "Cliente D", "Cliente C", "Cliente B", "Cliente A"],
        )
        self.assertTrue(all(0 <= item["score"] <= 100 for item in resultado))
        self.assertTrue(
            all(
                resultado[i]["score"] >= resultado[i + 1]["score"]
                for i in range(len(resultado) - 1)
            )
        )

    def test_resultados_reais_têm_pontuacao_motivos_e_acoes(self):
        fonte = FonteArquivos("dados", usar_cache=True)
        resultado = preve_risco.classificar_risco(fonte)
        base = preve_risco._construir_base_vetorizada(fonte)

        empresas = fonte.empresas()
        status = empresas["status_contrato"].astype("string").str.strip().str.casefold()
        nomes_ativos = set(empresas.loc[status.eq("ativa"), "nome"])

        self.assertEqual(len(resultado), len(nomes_ativos))
        self.assertEqual({item["empresa"] for item in resultado}, nomes_ativos)
        self.assertTrue(
            all(
                0 <= item["score"] <= 100
                and len(item["motivos"]) == len(item["acoes"])
                and bool(item["motivo"])
                and bool(item["acao"])
                for item in resultado
            )
        )

        maior_risco = resultado[0]
        linha = base[
            (base["churn"] == 0)
            & (base["nome"] == maior_risco["empresa"])
        ].iloc[0]

        self.assertEqual(maior_risco["empresa"], "Consórcio Intermunicipal Campo Clara")
        self.assertEqual(maior_risco["score"], 100)
        self.assertEqual(maior_risco["nivel"], "alto")
        self.assertIn("Descumprimento recorrente de prazo (SLA)", maior_risco["motivos"])
        self.assertIn("Aumento brusco na abertura de chamados", maior_risco["motivos"])
        self.assertGreater(linha["chamados_fora_sla"], 0)
        self.assertGreater(linha["variacao_chamados"], 0)
        self.assertGreater(linha["duracao_oscilacao_min"], 0)


if __name__ == "__main__":
    unittest.main()
