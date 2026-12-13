import unittest
from unittest.mock import call, patch

import pandas as pd

from conectores.fontes import FonteArquivos
from motor import back_pontucao_churn
from motor import pontuacao_churn as churn
from motor import comportamento_cancelados


class FakeFonte:
    def __init__(self, empresas=None, pontos=None, chamados=None,
                 cancelamentos=None, faturamento=None, titulos=None,
                 eventos=None):
        self._empresas = empresas
        self._pontos = pontos
        self._chamados = chamados
        self._cancelamentos = cancelamentos
        self._faturamento = faturamento
        self._titulos = titulos
        self._eventos = eventos

    def empresas(self):
        return self._empresas

    def pontos(self):
        return self._pontos

    def chamados(self):
        return self._chamados

    def cancelamentos(self):
        return self._cancelamentos

    def faturamento(self):
        return self._faturamento

    def titulos(self):
        return self._titulos

    def eventos(self):
        return self._eventos


class ComportamentoTests(unittest.TestCase):
    def test_real_cancelados_filtram_todas_as_fontes(self):
        fonte = FonteArquivos("dados", usar_cache=True)

        cancelados = comportamento_cancelados.clientes_cancelados(fonte)
        ids_cancelados = set(cancelados["cliente_id"])

        self.assertEqual(len(cancelados), 80)
        self.assertTrue(cancelados["status_contrato"].str.strip().str.casefold().eq("cancelada").all())

        for df in (
            comportamento_cancelados.pontos_cancelados(fonte),
            comportamento_cancelados.cancelamentos_clientes(fonte),
            comportamento_cancelados.chamados_clientes(fonte),
            comportamento_cancelados.eventos_clientes(fonte),
        ):
            self.assertTrue(df["cliente_id"].isin(ids_cancelados).all())

        faturamento, titulos = comportamento_cancelados.financeiro_clientes(fonte)
        self.assertTrue(faturamento["cliente_id"].isin(ids_cancelados).all())
        self.assertTrue(titulos["cliente_id"].isin(ids_cancelados).all())

    def test_status_cancelada_e_compativel_com_variacoes(self):
        empresas = pd.DataFrame({
            "cliente_id": [1, 2, 3, 4],
            "nome": ["D", "C", "B", "A"],
            "status_contrato": [" Cancelada ", "cancelada", "Ativa", None],
        })

        cancelados = comportamento_cancelados.clientes_cancelados(FakeFonte(empresas=empresas))

        self.assertEqual(set(cancelados["cliente_id"]), {1, 2})


class BackPontuacaoChurnTests(unittest.TestCase):
    def test_usa_data_da_solicitacao_completa_para_cada_cliente(self):
        empresas = pd.DataFrame({
            "cliente_id": [1, 2, 3],
            "nome": ["Beta", "Zeta", "Alfa"],
            "status_contrato": ["Cancelada", "Ativa", " CANCELADA "],
        })
        cancelamentos = pd.DataFrame({
            "cliente_id": [1, 1, 2, 3],
            "tipo": [
                "Ponto(s) específico(s)",
                "Contrato completo",
                "Contrato completo",
                "Contrato completo",
            ],
            "data": pd.to_datetime([
                "2025-01-01",
                "2025-02-01",
                "2025-04-01",
                "2025-03-01",
            ]),
        })
        fonte = FakeFonte(empresas=empresas, cancelamentos=cancelamentos)
        data_cliente_1 = pd.Timestamp("2025-02-01")
        data_cliente_3 = pd.Timestamp("2025-03-01")

        with patch(
            "motor.back_pontucao_churn.pontuacao_churn.gerar_indicadores",
            side_effect=lambda **kwargs: {
                "titulos_atrasados": kwargs["cliente_id"]
            },
        ) as gerar_indicadores:
            resultado = back_pontucao_churn.gerar_indicadores_cancelados(fonte)

        self.assertEqual(resultado["cliente_id"].tolist(), [3, 1])
        self.assertEqual(
            resultado["data_referencia"].tolist(),
            [data_cliente_3, data_cliente_1],
        )
        self.assertEqual(resultado["titulos_atrasados"].tolist(), [3, 1])
        self.assertEqual(
            gerar_indicadores.call_args_list,
            [
                call(
                    fonte=fonte,
                    cliente_id=3,
                    data_referencia=data_cliente_3,
                ),
                call(
                    fonte=fonte,
                    cliente_id=1,
                    data_referencia=data_cliente_1,
                ),
            ],
        )

    def test_ignora_cancelamento_de_ponto_sem_pedido_de_contrato_completo(self):
        empresas = pd.DataFrame({
            "cliente_id": [1],
            "nome": ["Cancelada"],
            "status_contrato": ["Cancelada"],
        })
        cancelamentos = pd.DataFrame({
            "cliente_id": [1],
            "tipo": ["Ponto(s) específico(s)"],
            "data": pd.to_datetime(["2025-05-31"]),
        })
        fonte = FakeFonte(empresas=empresas, cancelamentos=cancelamentos)

        with patch(
            "motor.back_pontucao_churn.pontuacao_churn.gerar_indicadores"
        ) as gerar_indicadores:
            resultado = back_pontucao_churn.gerar_indicadores_cancelados(fonte)

        self.assertTrue(resultado.empty)
        self.assertEqual(
            resultado.columns.tolist(), ["cliente_id", "data_referencia"]
        )
        gerar_indicadores.assert_not_called()

    def test_data_referencia_corresponde_a_solicitacao_real_de_cancelamento(self):
        fonte = FonteArquivos("dados", usar_cache=True)
        solicitacoes = comportamento_cancelados.cancelamentos_clientes(fonte)
        solicitacoes = solicitacoes[
            solicitacoes["tipo"].eq("Contrato completo")
        ]
        datas_esperadas = solicitacoes.set_index("cliente_id")["data"]

        with patch(
            "motor.back_pontucao_churn.pontuacao_churn.gerar_indicadores",
            return_value={"teste": True},
        ) as gerar_indicadores:
            resultado = back_pontucao_churn.gerar_indicadores_cancelados(fonte)

        datas_obtidas = resultado.set_index("cliente_id")["data_referencia"]
        self.assertEqual(datas_obtidas.to_dict(), datas_esperadas.to_dict())
        self.assertEqual(len(resultado), len(datas_esperadas))
        self.assertEqual(gerar_indicadores.call_count, len(datas_esperadas))


class PontuacaoChurnTests(unittest.TestCase):
    def test_gerar_indicadores_com_clientes_reais_cancelados(self):
        fonte = FonteArquivos("dados", usar_cache=True)
        referencia = pd.Timestamp("2025-12-31")
        inicio_recente = referencia - pd.Timedelta(days=90)
        inicio_anterior = inicio_recente - pd.Timedelta(days=90)
        clientes = {
            1245: {
                "chamados_recentes": 8,
                "indisponibilidade_recente": 6,
                "latencia_recente": 5,
                "oscilacao_recente": 3,
                "titulos_atrasados": 0,
                "pontos_anteriores": 3,
                "pontos_recentes": 3,
            },
            1473: {
                "chamados_recentes": 3,
                "indisponibilidade_recente": 9,
                "latencia_recente": 4,
                "oscilacao_recente": 5,
                "titulos_atrasados": 3,
                "pontos_anteriores": 10,
                "pontos_recentes": 10,
            },
        }

        empresas = fonte.empresas()
        cancelados = set(
            empresas.loc[
                empresas["status_contrato"].str.casefold().eq("cancelada"),
                "cliente_id",
            ]
        )
        self.assertTrue(set(clientes).issubset(cancelados))

        chamados = fonte.chamados()
        eventos = fonte.eventos()
        pontos = fonte.pontos()
        titulos = fonte.titulos()
        tipos_evento = {
            "indisponibilidade_recente": "Indisponibilidade",
            "latencia_recente": "Latência",
            "oscilacao_recente": "Oscilação",
        }

        for cliente_id, esperado in clientes.items():
            with self.subTest(cliente_id=cliente_id):
                indicadores = churn.gerar_indicadores(
                    fonte, cliente_id, referencia
                )
                self.assertEqual(set(indicadores), {
                    "chamados_recentes",
                    "chamados_anteriores",
                    "variacao_chamados",
                    "chamados_repetidos",
                    "indisponibilidade_recente",
                    "indisponibilidade_anterior",
                    "duracao_indisponibilidade_min",
                    "indisponibilidade_nao_resolvida",
                    "latencia_recente",
                    "latencia_anterior",
                    "duracao_latencia_min",
                    "oscilacao_recente",
                    "oscilacao_anterior",
                    "duracao_oscilacao_min",
                    "tempo_medio_resolucao_horas",
                    "chamados_abertos",
                    "chamados_fora_sla",
                    "titulos_atrasados",
                    "valor_titulos_atrasados",
                    "pontos_anteriores",
                    "pontos_recentes",
                    "variacao_pontos",
                })

                chamados_cliente = chamados[
                    chamados["cliente_id"].eq(cliente_id)
                ]
                eventos_cliente = eventos[
                    eventos["cliente_id"].eq(cliente_id)
                ]
                pontos_cliente = pontos[
                    pontos["cliente_id"].eq(cliente_id)
                ]
                titulos_cliente = titulos[
                    titulos["cliente_id"].eq(cliente_id)
                ]

                chamados_recentes = chamados_cliente[
                    chamados_cliente["abertura"].between(
                        inicio_recente, referencia
                    )
                ]
                eventos_recentes = eventos_cliente[
                    eventos_cliente["inicio"].between(
                        inicio_recente, referencia
                    )
                ]
                eventos_anteriores = eventos_cliente[
                    eventos_cliente["inicio"].between(
                        inicio_anterior, inicio_recente, inclusive="left"
                    )
                ]
                titulos_na_janela = titulos_cliente[
                    titulos_cliente["vencimento"].between(
                        inicio_recente, referencia
                    )
                ]
                atrasados = titulos_na_janela[
                    (titulos_na_janela["vencimento"] < referencia)
                    & (
                        titulos_na_janela["pagamento"].isna()
                        | (titulos_na_janela["pagamento"] > referencia)
                        | (
                            (titulos_na_janela["pagamento"] <= referencia)
                            & (
                                titulos_na_janela["pagamento"]
                                > titulos_na_janela["vencimento"]
                            )
                        )
                    )
                ]

                self.assertEqual(indicadores["chamados_recentes"], len(chamados_recentes))
                self.assertEqual(len(chamados_recentes), esperado["chamados_recentes"])
                for chave, trecho_tipo in tipos_evento.items():
                    quantidade_recente = eventos_recentes["tipo"].str.contains(
                        trecho_tipo, case=False, na=False
                    ).sum()
                    self.assertEqual(indicadores[chave], quantidade_recente)
                    self.assertEqual(indicadores[chave], esperado[chave])

                self.assertEqual(
                    indicadores["titulos_atrasados"], len(atrasados)
                )
                self.assertEqual(
                    indicadores["titulos_atrasados"],
                    esperado["titulos_atrasados"],
                )
                if cliente_id == 1473:
                    self.assertAlmostEqual(
                        indicadores["valor_titulos_atrasados"],
                        atrasados["valor"].sum(),
                    )
                    self.assertAlmostEqual(
                        indicadores["valor_titulos_atrasados"], 71169.67
                    )

                pontos_anteriores = pontos_cliente[
                    (pontos_cliente["inicio"] <= inicio_recente)
                    & (
                        pontos_cliente["fim"].isna()
                        | (pontos_cliente["fim"] > inicio_recente)
                    )
                ]
                pontos_recentes = pontos_cliente[
                    (pontos_cliente["inicio"] <= referencia)
                    & (
                        pontos_cliente["fim"].isna()
                        | (pontos_cliente["fim"] > referencia)
                    )
                ]
                self.assertEqual(
                    indicadores["pontos_anteriores"], len(pontos_anteriores)
                )
                self.assertEqual(
                    indicadores["pontos_recentes"], len(pontos_recentes)
                )
                self.assertEqual(
                    indicadores["pontos_anteriores"],
                    esperado["pontos_anteriores"],
                )
                self.assertEqual(
                    indicadores["pontos_recentes"],
                    esperado["pontos_recentes"],
                )

    def test_eventos_usam_os_tipos_reais_do_zabbix(self):
        fonte = FonteArquivos("dados", usar_cache=True)
        tipos = set(fonte.eventos()["tipo"].dropna().unique())

        self.assertEqual(tipos, {
            "Indisponibilidade do ponto",
            "Latência alta acima de 100ms",
            "Perda de pacotes acima de 5%",
            "Oscilação de link (flapping)",
        })

        eventos = pd.DataFrame({
            "cliente_id": [1] * 6,
            "tipo": [
                "Indisponibilidade do ponto",
                "Indisponibilidade do ponto",
                "Latência alta acima de 100ms",
                "Oscilação de link (flapping)",
                "Perda de pacotes acima de 5%",
                "Outra coisa",
            ],
            "inicio": pd.to_datetime([
                "2026-05-01", "2026-02-01", "2026-05-02",
                "2026-05-03", "2026-05-04", "2026-05-05",
            ]),
            "fim": [pd.NaT, pd.Timestamp("2026-02-01 01:00"), pd.Timestamp("2026-05-02 01:00"),
                    pd.Timestamp("2026-05-03 01:00"), pd.Timestamp("2026-05-04 01:00"),
                    pd.Timestamp("2026-05-05 01:00")],
            "duracao_min": [60, 60, 60, 60, 60, 60],
        })

        metricas = churn.metricas_eventos(
            FakeFonte(eventos=eventos),
            cliente_id=1,
            data_referencia="2026-05-31",
        )

        self.assertEqual(metricas["indisponibilidade_recente"], 1)
        self.assertEqual(metricas["indisponibilidade_anterior"], 1)
        self.assertEqual(metricas["indisponibilidade_nao_resolvida"], 1)
        self.assertEqual(metricas["latencia_recente"], 1)
        self.assertEqual(metricas["oscilacao_recente"], 1)

    def test_pontos_reconstroi_estoque_pelas_datas_e_nao_por_ativo_flag(self):
        ref = pd.Timestamp("2026-05-31")
        inicio_recente = ref - pd.Timedelta(days=90)
        pontos = pd.DataFrame({
            "cliente_id": [1] * 5,
            "ponto_id": [10, 11, 12, 13, 14],
            "ativo_flag": [False, True, True, False, True],
            "inicio": [
                pd.Timestamp("2026-01-01"),
                inicio_recente - pd.Timedelta(days=1),
                inicio_recente,
                pd.Timestamp("2026-06-01"),
                ref,
            ],
            "fim": [
                inicio_recente,
                pd.NaT,
                ref,
                pd.NaT,
                pd.NaT,
            ],
        })

        metricas = churn.metricas_pontos(
            FakeFonte(pontos=pontos),
            cliente_id=1,
            data_referencia=ref,
        )

        # No marco de inicio_recente, os pontos 10, 11 e 12 estavam no estoque
        # (fim igual ao marco não conta). Na referencia, contam 11 e 14.
        self.assertEqual(metricas["pontos_anteriores"], 2)
        self.assertEqual(metricas["pontos_recentes"], 2)
        self.assertEqual(metricas["variacao_pontos"], 0)

    def test_financeiro_respeita_90_dias_e_situacao_na_data_referencia(self):
        ref = pd.Timestamp("2026-05-31")
        titulos = pd.DataFrame({
            "cliente_id": [1] * 6,
            "titulo_id": range(6),
            "vencimento": pd.to_datetime([
                "2026-02-28",
                "2026-03-02",
                "2026-04-01",
                "2026-05-31",
                "2026-04-10",
                "2026-06-01",
            ]),
            "pagamento": pd.to_datetime([
                None,
                "2026-03-01",
                "2026-04-05",
                None,
                "2026-06-10",
                "2026-06-02",
            ]),
            "valor": [100.0, 200.0, 300.0, 400.0, 500.0, 600.0],
        })

        metricas = churn.metricas_financeiras(
            FakeFonte(titulos=titulos),
            cliente_id=1,
            data_referencia=ref,
        )

        # Feb/28 está fora da janela de 90 dias.
        # Mar/2 pago em dia não é atrasado.
        # Apr/1 pago após vencer e Apr/10 vencido não pago até a referência são atrasados.
        # O título com vencimento igual à referência ainda não está vencido.
        self.assertEqual(metricas["titulos_atrasados"], 2)
        self.assertEqual(metricas["valor_titulos_atrasados"], 800.0)


if __name__ == "__main__":
    unittest.main()
