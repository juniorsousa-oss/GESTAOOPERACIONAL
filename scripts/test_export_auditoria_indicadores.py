"""Auditoria oficiais: exporta evidência imutável e não repete apuração."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
import sys
from unittest import TestCase, main, mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from openpyxl import load_workbook

import indicadores_export_auditoria as audit

DATE = "2026-11-30"
OBS = {"status_competencia": "FECHADO", "periodo_inicio": "2026-11-01", "periodo_fim": DATE,
       "logic_version": "1", "receipt_token": "frozen-token", "snapshot_id": "snapshot-one"}
OTIF = {"indicador": audit.OTIF, "competencia": DATE, "valor": 76.14, "meta": 51.60, "observacao": OBS}
SNAP = {"id": "snapshot-one", "indicador": audit.OTIF, "competencia": DATE, "valor": "76.14",
        "meta": "51.60", "versao": 1, "estado": "FECHADO",
        "periodo_inicio": OBS["periodo_inicio"], "periodo_fim": DATE, "logic_version": "1",
        "resumo": {"receipt_token": "frozen-token", "ontime_almox_pct": 96.44, "infull_almox_pct": 78.95,
                   "otif_almox_pct": 76.13763, "almox_base_ontime_qtd": 22422.03, "almox_ontime_qtd": 21624.03,
                   "projetos_infull_almox": 95, "projetos_completos_almox": 75}}
DETAILS = {
    "projetos": [{"Projeto": "00012345", "Data CM": "2026-11-10", "Funcionário": "SECRET NAME"}],
    "solicitacoes": [{"Projeto": "00012345", "Código": "00010327", "Data Solicitação": "2026-11-06",
                      "Ação MRP": "=HYPERLINK(\"bad\")", "Cliente": "SECRET PERSON"}],
}
STOCK = {"indicador": audit.ESTOQUE, "competencia": DATE, "valor": 98.21, "meta": 97,
         "observacao": {"origem": "fechamento_mensal_setta", "status_competencia": "FECHADO",
                        "periodo_inicio": "2026-11-01", "periodo_fim": DATE}}
MOV = "2026-11-30|S2|020|00010327|X123"
ACCURACY = {"status": "FECHADO", "armazem": "S2", "acuracia": 98.209777, "itens_conferidos": 4357,
            "ajustes_confirmados": 78, "itens_sem_ajuste": 4279, "base_s2_validada": True}

class _Query:
    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    def __getattr__(self, name):
        if name not in ("table", "select", "eq", "order", "limit", "execute"):
            raise AssertionError(f"Operação inesperada: {name}")
        def invoke(*args, **kwargs):
            self.calls.append((name, args, kwargs))
            return SimpleNamespace(data=self.replies.pop(0)) if name == "execute" else self
        return invoke


class AuditExportTests(TestCase):
    def test_otif_excel_verified_projection_and_no_name(self):
        client = _Query([[SNAP], [DETAILS]])
        data = audit.audit_excel(client, audit.OTIF, OTIF)
        self.assertEqual(len([x for x in client.calls if x[0] == "execute"]), 2)
        self.assertTrue(any(x[0] == "eq" and x[1] == ("id", "snapshot-one") for x in client.calls))
        with BytesIO(data) as output:
            book = load_workbook(output)
            self.addCleanup(book.close)
            self.assertEqual(book.sheetnames, ["Resumo", "Projetos", "Solicitações", "Rastreabilidade"])
            self.assertAlmostEqual(book["Resumo"]["B5"].value, 0.7614)
            self.assertEqual(book["Resumo"]["B5"].number_format, "0.00%")
            self.assertEqual(book["Solicitações"]["A1"].fill.fgColor.rgb[-6:], "333333")
            self.assertEqual(book["Solicitações"]["A2"].fill.fgColor.rgb[-6:], "FFBB00")
            self.assertEqual(book["Projetos"].freeze_panes, "B5")
            self.assertEqual(book["Projetos"]["A5"].value, "00012345")
            cells = [c for row in book["Solicitações"].iter_rows() for c in row]
            self.assertTrue(any(c.value == "00010327" for c in cells))
            self.assertTrue(any(str(c.value).startswith("=HYPERLINK") and c.data_type == "s" for c in cells))
            self.assertFalse(any("SECRET" in str(c.value) for c in cells))

    def test_otif_missing_partial_or_mismatched_rejected(self):
        with self.assertRaisesRegex(ValueError, "oficial fechada"):
            audit.audit_excel(_Query([]), audit.OTIF, {**OTIF, "observacao": {"status_competencia": "PARCIAL"}})
        for bad in ([{**SNAP,"estado":"PARCIAL"}], [{**SNAP, "id": "other"}], [SNAP, SNAP]):
            with self.assertRaisesRegex(ValueError, "snapshot único"):
                audit.audit_excel(_Query([bad]), audit.OTIF, OTIF)

    def test_stock_excel_registro_documento_and_tes(self):
        keys = [MOV.replace("|X123", f"|TESTE-{i:03d}") for i in range(78)]
        digest = sha256("\n".join(sorted(keys)).encode()).hexdigest()
        verified = {**ACCURACY, "ajustes_sha256": digest}
        with mock.patch.object(audit.acuracia, "carregar_acuracia_fechamento",
                               return_value=({"2026-11":verified},{"2026-11":keys})):
            out = audit.audit_excel(object(), audit.ESTOQUE, STOCK)
            with BytesIO(out) as content:
                book = load_workbook(content)
                self.addCleanup(book.close)
                self.assertAlmostEqual(book["Resumo"]["B5"].value, .98209777)
                self.assertEqual(book["Resumo"]["B7"].value, 4357)
                self.assertEqual(book["Resumo"]["B8"].value, 78)
                self.assertEqual(book["Ajustes por TES"]["A5"].value, "020")
                self.assertEqual(book["Ajustes por TES"]["B5"].value, 78)
                self.assertEqual(book["Movimentos confirmados"]["E5"].value, "TESTE-000")
                trace = list(book["Rastreabilidade"].values)
                self.assertTrue(any("Analítico" in str(row[1]) for row in trace))
        with mock.patch.object(audit.acuracia, "carregar_acuracia_fechamento",
                               return_value=({"2026-11":verified},{"2026-11":keys[:-1]})):
            with self.assertRaisesRegex(ValueError, "registro confirmado"):
                audit.audit_excel(object(), audit.ESTOQUE, STOCK)

    def test_no_eager_audit_reads_in_render(self):
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_string("""
from indicadores_export_auditoria import render_audit, OTIF
row = {"indicador":OTIF,"competencia":"2026-11-30","valor":76.14,
       "observacao":{"status_competencia":"FECHADO"}}
render_audit(OTIF, [row])
""").run()
        self.assertFalse(at.exception)
        self.assertEqual(len(at.get("download_button")), 0)
        self.assertEqual(len(at.button), 1)

    def test_buttons_generate_only_when_requested(self):
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_string("""
from unittest.mock import patch
from indicadores_export_auditoria import ESTOQUE, render_audit
import indicadores_dashboard as dash
row = {"indicador":ESTOQUE,"competencia":"2026-11-30","valor":98.21,
       "observacao":{"origem":"fechamento_mensal_setta","status_competencia":"FECHADO"}}
with patch("supabase_client.get_client", return_value=object()), \
        patch("indicadores_export_auditoria.audit_excel", return_value=b"workbook"), \
        patch.object(dash,"_pdf_indicadores_cache", return_value=b"zip"), \
        patch.object(dash,"render_alimentacao_acuracia"):
    dash.render_indicadores([row])
""").run()
        self.assertFalse(at.exception)
        self.assertEqual(len(at.get("download_button")), 0)
        at.button(key="preparar_indicadores_imagens").click().run()
        self.assertFalse(at.exception)
        self.assertEqual([x.proto.label for x in at.get("download_button")], ["EXPORTAR IMAGENS"])
        at.button(key="setta_auditoria_gerar_acuracia").click().run()
        self.assertFalse(at.exception)
        self.assertEqual(set(x.proto.label for x in at.get("download_button")),
                         {"EXPORTAR IMAGENS", "Baixar auditoria Excel"})


if __name__ == "__main__":
    main()
