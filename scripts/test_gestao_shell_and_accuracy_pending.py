"""Modelo do MRP e ausência de percentual não confirmado no gráfico."""
from datetime import date
from pathlib import Path
from unittest import TestCase, main
from unittest.mock import patch
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gestao_shell import render_workspace, render_team_summary
from indicadores_dashboard import _chart, _chart_axis, _pending_accuracy_months, _prepare_rows
from indicadores_acuracia import linhas_previa_acuracia


class _Streamlit:
    session_state = {"config": {"tema": "Padrão SETTA"}}

    def __init__(self):
        self.markup = ""

    def markdown(self, markup, unsafe_allow_html=False):
        self.markup += markup

    def html(self, markup, **kwargs):
        self.markup += markup

    def plotly_chart(self, fig, **kwargs):
        self.fig = fig


class ShellAndAccuracy(TestCase):
    def test_workspace_markup_and_team_totals(self):
        st = _Streamlit()
        render_workspace(st, title="Gestão <Equipes>", subtitle="Área de gestão", period="NOVEMBRO/26")
        self.assertIn('class="gestao-v2-header"', st.markup)
        self.assertIn('alt="SETTA"', st.markup)
        self.assertIn('Gestão &lt;Equipes&gt;', st.markup)
        self.assertIn('Competência NOVEMBRO/26', st.markup)
        render_team_summary(st, [("Equipes ativas", 7), ("Sem equipe", 0)])
        self.assertIn("VISÃO DAS EQUIPES", st.markup)
        self.assertIn("<strong>0</strong>", st.markup)

    def test_november_has_tick_but_no_bar_or_fake_target(self):
        st = _Streamlit()
        rows = [{"competencia": "2026-10-31", "valor": 97.16, "meta": 96.50}]
        pending = _pending_accuracy_months(rows, date(2026, 11, 30))
        self.assertEqual(pending, ["2026-11"])
        self.assertEqual(_chart_axis(rows, pending)[0], [0])
        with patch("indicadores_dashboard.st", st):
            _chart(rows, "ACURÁCIA DE ESTOQUE", "acuracia", pending)
        self.assertEqual(tuple(st.fig.data[0].y), (97.16,))
        self.assertEqual(tuple(st.fig.data[1].y), (96.5,))
        self.assertIn("NOV/2026 · PENDENTE", st.fig.layout.xaxis.ticktext)
        self.assertEqual(st.fig.layout.annotations[0].text, "Pendente")

    def test_missing_and_official_are_exclusive(self):
        rows = [{"competencia":"2026-11-30", "valor":98.0}]
        self.assertEqual(_pending_accuracy_months(rows, date(2026,11,30)), [])
        self.assertEqual(_pending_accuracy_months([], date(2026,12,1)), ["2026-11","2026-12"])
        self.assertEqual(_chart_axis([], ["2026-11"]), ([], ["NOV/2026 · PENDENTE"], [0]))


    def test_approved_preview_and_official_are_kept_separate(self):
        st = _Streamlit()
        october = {"competencia": "2026-10-31", "valor": 97.16, "meta": 96.50}
        record = {"armazem": "S2", "criterio": "kardex_subgrupo_ajuste_de_estoque",
                  "codigos_saldo_positivo": 4356, "movimentos_ajuste": 77, "data_corte": "2026-11-26"}
        [partial] = linhas_previa_acuracia([october], {"2026-11": record}, now=date(2026, 11, 30))
        self.assertEqual(partial["valor"], 98.23)
        self.assertEqual(partial["competencia"], "2026-11-26")
        with patch("indicadores_dashboard.st", st):
            _chart(_prepare_rows([october, partial], "month"), "ACURÁCIA DE ESTOQUE", "acuracia")
        self.assertEqual(tuple(st.fig.data[0].y), (97.16, 98.23))
        self.assertEqual(tuple(st.fig.data[1].y), (96.5, 97.0))
        self.assertEqual(tuple(st.fig.data[0].marker.color), ("#ffbb00", "#537898"))
        self.assertIn("NOV/2026 · PARCIAL", st.fig.layout.xaxis.ticktext)
        official = {"competencia": "2026-11-30", "valor": 98.30}
        self.assertEqual(linhas_previa_acuracia([official], {"2026-11": record}, now=date(2026, 11, 30)), [])
        self.assertEqual(linhas_previa_acuracia([], {"2026-11": {**record,"armazem":"E2"}}, now=date(2026, 11, 30)), [])
        self.assertEqual(linhas_previa_acuracia([], {"2026-11": record}, now=date(2026, 11, 25)), [])

    def test_indicator_navigation_and_no_action_side_effects(self):
        from streamlit.testing.v1 import AppTest
        app = AppTest.from_string("""
import streamlit as st
from datetime import date
from unittest.mock import patch
from gestao_shell import render_workspace
import indicadores_dashboard as dash
render_workspace(st, title="Indicadores", subtitle="Gestão", period="NOVEMBRO/26")
records = [
    {"competencia":"2026-10-31","indicador":"ACURÁCIA DE ESTOQUE","valor":97.16,"meta":96.50},
    {"competencia":"2026-11-30","indicador":"ENTREGAS NO PRAZO","valor":43.39,"meta":51.60},
]
pending = dash._pending_accuracy_months(records[:1], date(2026, 11, 30))
with patch.object(dash,"render_alimentacao_entregas_v2"), patch.object(dash,"render_historico_otif"), patch.object(dash,"_pdf_indicadores_cache",return_value=b"zip"), patch.object(dash,"_pending_accuracy_months",return_value=pending):
    dash.render_indicadores(records)
""").run()
        self.assertFalse(app.exception)
        self.assertTrue(any("NOV/2026" in el.value for el in app.markdown))
        self.assertFalse(any("43,39%" in el.value for el in app.markdown))
        app.radio(key="gestao_indicador_aba").set_value("ENTREGAS NO PRAZO").run()
        self.assertFalse(app.exception)
        self.assertTrue(any("43,39%" in el.value for el in app.markdown))
        self.assertFalse(any("aguardando a acurácia" in el.value for el in app.markdown))


    def test_preview_details_after_monthly_consolidation(self):
        from streamlit.testing.v1 import AppTest
        app = AppTest.from_string("""
from datetime import date
from unittest.mock import patch
import indicadores_dashboard as dash
october = {"competencia":"2026-10-31","valor":97.16,"meta":96.50}
preview = {"armazem":"S2","criterio":"kardex_subgrupo_ajuste_de_estoque",
           "codigos_saldo_positivo":4356,"movimentos_ajuste":77,"data_corte":"2026-11-26",
           "tes":{"020":64,"520":13},"fonte":"Fechamento Mensal SETTA"}
rows = dash.linhas_previa_acuracia([october], {"2026-11":preview}, now=date(2026,11,30))
with patch.object(dash,"linhas_previa_acuracia",return_value=rows):
    dash._render_indicator("ACURÁCIA DE ESTOQUE",[october],1)
""").run()
        self.assertFalse(app.exception)
        details = [el.value for el in app.text]
        self.assertIn("Códigos com saldo positivo: 4.356", details)
        self.assertIn("Movimentos de ajuste na prévia: 77", details)
        self.assertNotIn("S2", " ".join(details + [el.value for el in app.markdown]))


    def test_marca_oficial_no_cabecalho_e_na_imagem(self):
        from base64 import b64decode
        from io import BytesIO
        from PIL import Image, ImageChops
        from gestao_shell import official_logo_src
        from indicadores_pdf import _draw_logo, gerar_imagem_indicador

        logo_prefix, encoded = official_logo_src().split(",", 1)
        assets = Path(__file__).resolve().parents[1] / "login_assets"
        self.assertEqual(logo_prefix, "data:image/svg+xml;base64")
        self.assertEqual(b64decode(encoded), (assets / "setta-logo-oficial.svg").read_bytes())
        with Image.open(assets / "setta-logo-oficial.png") as logo:
            self.assertEqual(logo.mode, "RGBA")
            self.assertAlmostEqual(logo.width / logo.height, 1816.04 / 638.72, delta=0.01)
            self.assertIsNotNone(logo.getbbox())

        art = gerar_imagem_indicador("ACURÁCIA DE ESTOQUE", [], 1)
        base = Image.new("RGB", (380, 150), "white")
        self.assertTrue(_draw_logo(base, box=(0, 0, 380, 150)))
        self.assertIsNotNone(ImageChops.difference(base, Image.new("RGB", base.size, "white")).getbbox())
        # A produção também deve desenhar o logotipo na caixa institucional, não
        # apenas no caminho isolado do teste.
        self.assertTrue(any(r < 100 and g < 100 and b < 100
                            for r, g, b in art.convert("RGB").crop((2790, 128, 3400, 246)).getdata()))

    def test_legacy_download_is_repaired_on_reload(self):
        import importlib
        import streamlit as st
        from zipfile import ZipFile
        from io import BytesIO
        import indicadores_pdf as pdf

        def _patched_download_button(*args, **kwargs):
            raise RecursionError("legacy wrapper")

        _patched_download_button.__module__ = pdf.__name__
        with patch.object(st, "download_button", _patched_download_button):
            importlib.reload(pdf)
            self.assertEqual(st.download_button.__name__, "download_button")
            self.assertNotEqual(st.download_button.__module__, pdf.__name__)
            data = pdf.gerar_pdf_indicadores([
                {"competencia": "2026-10-31", "indicador": "ACURÁCIA DE ESTOQUE", "valor": 97.16, "meta": 96.50},
            ])
            with ZipFile(BytesIO(data)) as bundle:
                images = bundle.namelist()
                self.assertTrue(any(name.endswith(".png") for name in images))


if __name__ == "__main__":
    main()
