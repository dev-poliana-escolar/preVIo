import unittest
from threading import Event
from time import monotonic, sleep
from unittest.mock import patch

from app import criar_app
from motor.ai_mensagem import gerar_mensagem, montar_contexto


def _cliente_exemplo(faixa="alto", segmento="B2B"):
    diretriz = (
        None
        if faixa == "baixo"
        else "Oferecer uma conferência do faturamento e esclarecer dúvidas sobre valores e prazos."
    )
    return {
        "cliente_id": 1982,
        "nome_cliente": "Empresa Exemplo Ltda",
        "segmento": segmento,
        "area_atuacao": "Tecnologia",
        "score_risco": 74.5 if faixa == "alto" else 12.0,
        "faixa_risco": faixa,
        "motivos": ["Maior atraso no Omie (dias): 18", "Quedas nos últimos 30 dias: 4"],
        "indicadores_resumo": {
            "quedas_30d": 4,
            "minutos_queda_30d": 120,
            "violacoes_sla_30d": 1,
            "chamados_repetidos": 0,
            "dias_atraso_maximo": 18,
            "saldo_vencido": 4500.0,
        },
        "area_responsavel": "Financeiro" if faixa != "baixo" else "Monitoramento",
        "acao_sugerida": "Conferir títulos e faturamento no Omie antes de propor contato.",
        "diretriz_proposta": diretriz,
        "origem": "logistica+regras",
        "latencia_ms": 4.5,
    }


class AiMensagemTests(unittest.TestCase):
    def test_montar_contexto_traduz_contrato_ia1_sem_vazar_score(self):
        ctx = montar_contexto(_cliente_exemplo(segmento="B2G"))
        self.assertEqual(ctx["destinatario"], "gestor do contrato")
        self.assertEqual(ctx["equipe"], "Financeiro")
        self.assertNotIn("score_risco", ctx)
        self.assertTrue(len(ctx["assuntos"]) >= 2)

    def test_gerar_mensagem_rejeita_faixa_baixo(self):
        with self.assertRaises(ValueError):
            gerar_mensagem(_cliente_exemplo(faixa="baixo"))

    def test_gerar_mensagem_usa_ia_quando_resposta_valida(self):
        texto_valido = (
            "Olá, responsável pela conta de Empresa Exemplo Ltda! "
            "Notamos alguns pontos recentes no atendimento e faturamento e gostaríamos de "
            "agendar uma conversa rápida para alinhar tudo com transparência e cuidado. "
            "Atenciosamente, Equipe Financeiro - Grupo Interjato"
        )
        res = gerar_mensagem(_cliente_exemplo(), executor=lambda _prompt: texto_valido)
        self.assertEqual(res["origem"], "ia")
        self.assertEqual(res["mensagem"], texto_valido)

    def test_gerar_mensagem_aciona_fallback_se_contiver_palavra_proibida(self):
        texto_invalido = (
            "Olá! Notamos um alto risco de cancelamento e churn no seu score atual, "
            "por isso precisamos conversar com urgência sobre o contrato."
        )
        res = gerar_mensagem(_cliente_exemplo(), executor=lambda _prompt: texto_invalido)
        self.assertEqual(res["origem"], "modelo_pronto")
        self.assertTrue(res["mensagem"].startswith("Olá,"))

    def test_gerar_mensagem_aciona_fallback_se_ollama_falhar(self):
        def falha(_prompt):
            raise TimeoutError("Ollama timeout")

        res = gerar_mensagem(_cliente_exemplo(), executor=falha)
        self.assertEqual(res["origem"], "modelo_pronto")
        self.assertEqual(res["modelo"], "fallback_deterministico")


class IntegracaoApiTests(unittest.TestCase):
    def test_geracao_em_segundo_plano_durante_navegacao(self):
        cliente = _cliente_exemplo()
        cid = cliente["cliente_id"]
        base = f"/api/clientes/{cid}"
        url = base + "/mensagem?assincrono=1"
        liberar = Event()
        chamadas = []

        def gerar(alvo):
            chamadas.append(alvo["cliente_id"])
            if not liberar.wait(5):
                raise TimeoutError()
            return dict(mensagem="Texto pronto", aviso="Teste", modelo="mock", origem="ia")

        cache = dict(clientes=[cliente], por_id={cid: cliente}, setores=[], total=1)
        with patch("app.carregar", return_value=cache):
            navegador = criar_app(gerar).test_client()
        self.assertEqual(navegador.get(f"/cliente/{cid}").status_code, 200)
        self.assertEqual(chamadas, [])
        try:
            self.assertEqual(navegador.post(url).status_code, 202)
            self.assertIn(b"Gerando mensagem", navegador.get("/").data)
            self.assertIn(b'data-estado="gerando"', navegador.get(f"/cliente/{cid}").data)
            self.assertEqual(navegador.post(url).status_code, 202)
            self.assertEqual(navegador.post(base + "/avaliar-mensagem",
                                           json={"acao": "rejeitar"}).status_code, 409)
        finally:
            liberar.set()
        limite = monotonic() + 3
        while monotonic() < limite:
            estado = navegador.get(base).get_json()["revisao_mensagem"]
            if estado["status_avaliacao"] != "gerando":
                break
            sleep(.01)
        self.assertEqual(estado["mensagem_rascunho"], "Texto pronto")
        self.assertIn(b"Ver mensagem", navegador.get(f"/cliente/{cid}").data)
        self.assertEqual(navegador.post(url).get_json(), estado)
        self.assertEqual(chamadas, [cid])

    @classmethod
    def setUpClass(cls):
        def gerador_mock(cliente):
            return {
                "mensagem": f"Olá, equipe {cliente['nome_cliente']}! Queremos alinhar o atendimento da sua conta.",
                "origem": "ia",
                "modelo": "qwen2.5:1.5b",
                "aviso": "Rascunho gerado em teste.",
            }

        cls.app = criar_app(gerador_mensagem=gerador_mock)
        cls.client = cls.app.test_client()

    def test_modal_preserva_revisao_e_recusa_decisao_desatualizada(self):
        alvo = self.client.get("/api/clientes?somente_qwen=1").get_json()[0]
        cliente_id = alvo["cliente_id"]
        pagina = self.client.get(f"/cliente/{cliente_id}")
        self.assertIn(b'id="abrir-revisao"', pagina.data)
        url = f"/api/clientes/{cliente_id}"
        self.client.post(url + "/mensagem")

        def abrir():
            return self.client.post(url + "/mensagem?reutilizar=1").get_json()

        rascunho = abrir()
        self.assertEqual(abrir(), rascunho)
        corpo = {"acao": "aprovar", "rascunho_id": rascunho["rascunho_id"],
                 "texto_final": "Texto revisado"}
        resposta = self.client.post(url + "/avaliar-mensagem", json=corpo)
        self.assertEqual(resposta.status_code, 200)
        corpo["acao"] = "rejeitar"
        self.assertEqual(self.client.post(url + "/avaliar-mensagem", json=corpo).status_code, 409)
        self.assertEqual(abrir()["mensagem_final"], "Texto revisado")

    def test_regenerar_mensagem_rejeitada(self):
        alvo = self.client.get("/api/clientes?somente_qwen=1").get_json()[0]
        url = f"/api/clientes/{alvo['cliente_id']}"
        self.client.post(url + "/mensagem")
        abrir = url + "/mensagem?reutilizar=1"
        rascunho = self.client.post(abrir).get_json()
        renovar = abrir + "&regenerar=" + rascunho["rascunho_id"]
        self.assertEqual(self.client.post(renovar).status_code, 409)
        self.client.post(url + "/avaliar-mensagem", json={
            "acao": "rejeitar", "rascunho_id": rascunho["rascunho_id"], "observacao": "Rever"
        })
        self.assertEqual(self.client.post(abrir).get_json()["status_avaliacao"], "rejeitado")
        novo = self.client.post(renovar).get_json()
        self.assertEqual(novo["status_avaliacao"], "rascunho")
        self.assertNotEqual(novo["rascunho_id"], rascunho["rascunho_id"])
        self.assertIsNone(novo["observacao_revisor"])
        self.assertEqual(self.client.post(renovar).status_code, 409)
        self.assertEqual(self.client.post(abrir).get_json(), novo)

    def test_fluxo_completo_gerar_e_aprovar(self):
        lista = self.client.get("/api/clientes?somente_qwen=1").get_json()
        self.assertTrue(len(lista) > 0)
        alvo = lista[0]
        cid = alvo["cliente_id"]
        self.assertEqual(alvo["status_avaliacao"], "pendente")

        resp_msg = self.client.post(f"/api/clientes/{cid}/mensagem")
        self.assertEqual(resp_msg.status_code, 200)
        self.assertEqual(resp_msg.headers.get("Access-Control-Allow-Origin"), "*")
        dados_msg = resp_msg.get_json()
        self.assertEqual(dados_msg["status_avaliacao"], "rascunho")

        resp_apr = self.client.post(
            f"/api/clientes/{cid}/avaliar-mensagem",
            json={"acao": "aprovar", "texto_final": "Olá! Mensagem ajustada pelo analista.", "observacao": "OK"},
        )
        self.assertEqual(resp_apr.status_code, 200)
        dados_apr = resp_apr.get_json()
        self.assertEqual(dados_apr["status_avaliacao"], "aprovado")
        self.assertEqual(dados_apr["payload_integracao"]["destino"], "bitrix24_comunicacao")
        self.assertEqual(dados_apr["payload_integracao"]["mensagem_aprovada"], "Olá! Mensagem ajustada pelo analista.")

        detalhe = self.client.get(f"/api/clientes/{cid}").get_json()
        self.assertEqual(detalhe["status_avaliacao"], "aprovado")
        self.assertEqual(detalhe["revisao_mensagem"]["mensagem_final"], "Olá! Mensagem ajustada pelo analista.")

    def test_bloqueia_geracao_para_faixa_baixo_e_id_inexistente(self):
        baixos = self.client.get("/api/clientes?faixa=baixo").get_json()
        if baixos:
            resp = self.client.post(f"/api/clientes/{baixos[0]['cliente_id']}/mensagem")
            self.assertEqual(resp.status_code, 400)
        resp_404 = self.client.post("/api/clientes/99999999/mensagem")
        self.assertEqual(resp_404.status_code, 404)


if __name__ == "__main__":
    unittest.main()
