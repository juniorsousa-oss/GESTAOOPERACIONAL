"""Contrato sem credenciais do recálculo automático e da escrita condicional."""
import copy
from datetime import date
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from otif_atualizacao import atualizar_parcial, comprovante, gravar_parcial

MRP = "2026-11-30T10:44:01.675+00:00"
TRATADO = "2026-11-30T10:43:35.846+00:00"
HOJE = date(2026, 11, 30)
COMP = "2026-11-30"
BASE = {
    "ready": True,
    "sources": {
        k: {"version": v, "available": True}
        for k, v in {"for022": 46, "cadastros": 38, "relatorio_geral": 79}.items()
    },
    "derived": {
        "relatorio_mrp": {
            "processed_at": MRP, "available": True,
            "source_versions": {"relatorio_geral_tratado": TRATADO, "cadastros": "v38"},
        },
        "relatorio_geral_tratado": {
            "processed_at": TRATADO, "available": True,
            "source_versions": {"for022": 46, "for001": 40, "cadastros": 38, "relatorio_geral": 79},
        },
    },
}


class SyncTest(unittest.TestCase):
    def setUp(self):
        self.state = copy.deepcopy(BASE)
        self.row = {"observacao": '{"status_competencia":"PARCIAL"}', "id": "test"}
        self.calls = []
        self.write_ok = True

    def baixar(self, state):
        self.assertEqual(state, self.state)
        self.calls.append("leitura")
        return dict(relatorio=79, for022=46, cadastro=38, mrp=MRP)

    def calcular(self, rel, for022, cad, mrp, hoje, competencia):
        self.calls.append("calculo")
        self.assertEqual((rel, for022, cad, mrp, hoje, competencia), (79, 46, 38, MRP, HOJE, HOJE))
        return {"competencia": COMP, "status_competencia": "PARCIAL", "otif_almox_pct": 39.85}

    def salvar(self, resultado, esperado):
        self.assertIs(esperado, self.row)
        if self.write_ok:
            self.calls.append("escrita")
            self.row["observacao"] = json.dumps(resultado)
        return self.write_ok

    def sync(self, **kw):
        cfg = dict(ler_status=lambda: self.state, baixar=self.baixar, calcular=self.calcular,
                   ler_registro=lambda _: self.row, salvar=self.salvar, regra="test")
        return atualizar_parcial(kw.pop("hoje", HOJE), COMP, **(cfg | kw))

    def test_versoes_compativeis_e_deduplicacao(self):
        r = self.sync()
        self.assertEqual(r["estado"], "aplicado")
        self.assertEqual(r["recibo"]["versoes_fontes"]["for022"], 46)
        self.assertEqual(r["recibo"]["mrp_publicado_em"], MRP.replace(".675+", ".675000+"))
        self.assertEqual(self.sync()["estado"], "confirmado")
        self.assertEqual(self.calls, ["leitura", "calculo", "escrita"])

    def test_mrp_velho_e_for022_nova_nao_baixa(self):
        self.state["sources"]["for022"]["version"] = 47
        self.assertEqual(self.sync()["estado"], "aguardando_mrp")
        self.assertEqual(self.calls, [])

    def test_mrp_precisa_de_tratado_exato_e_cadastro_atual(self):
        self.state["derived"]["relatorio_mrp"]["source_versions"]["relatorio_geral_tratado"] = "2026-11-30T10:41:01+00:00"
        self.assertIsNone(comprovante(self.state, "test"))
        self.state = copy.deepcopy(BASE)
        self.state["derived"]["relatorio_mrp"]["source_versions"]["cadastros"] = "v37"
        self.assertIsNone(comprovante(self.state, "test"))

    def test_novo_lote_chega_durante_calculo(self):
        novo = copy.deepcopy(BASE)
        novo["sources"]["for022"]["version"] = 47
        estados = iter((self.state, novo))
        self.assertEqual(self.sync(ler_status=lambda: next(estados))["estado"], "aguardando_mrp")
        self.assertEqual(self.calls, ["leitura", "calculo"])

    def test_fechar_mes_nao_e_acao_automatica(self):
        self.row["observacao"] = '{"status_competencia":"FECHADO"}'
        self.assertEqual(self.sync()["estado"], "fechado")
        self.assertEqual(self.sync(hoje=date(2026, 12, 1))["estado"], "sem_dia")
        self.assertEqual(self.calls, [])

    def test_falha_preserva_resultado(self):
        def falhar(_):
            raise RuntimeError("erro de I/O")
        self.assertEqual(self.sync(baixar=falhar)["estado"], "falha")
        self.assertEqual(self.calls, [])
        self.assertEqual(json.loads(self.row["observacao"])["status_competencia"], "PARCIAL")

    def test_calculadora_que_tenta_fechar_nao_grava(self):
        calc = lambda *args: {"competencia": COMP, "status_competencia": "FECHADO"}
        self.assertEqual(self.sync(calcular=calc)["estado"], "falha")
        self.assertEqual(self.calls, ["leitura"])

    def test_mudanca_concorrente_nao_e_sucesso(self):
        self.write_ok = False
        self.assertEqual(self.sync()["estado"], "alteracao_concorrente")
        self.assertEqual(self.calls, ["leitura", "calculo"])

    def test_filtro_da_escrita_compara_recibo_lido(self):
        class Client:
            data = []
            filters = []
            def table(self, nome):
                return self
            def update(self, payload):
                return self
            def eq(self, campo, valor):
                self.filters.append((campo, valor))
                return self
            def execute(self):
                return self
        client = Client()
        parcial = {"observacao": '{"status_competencia":"PARCIAL"}'}
        self.assertFalse(gravar_parcial(client, parcial, {"id": "abc", "atualizado_em": MRP}))
        self.assertEqual(client.filters, [("id", "abc"), ("atualizado_em", MRP)])
        self.assertFalse(gravar_parcial(client, parcial, {"id": "a", "atualizado_em": MRP, "observacao": '{"status_competencia":"FECHADO"}'}))


if __name__ == "__main__":
    unittest.main()
