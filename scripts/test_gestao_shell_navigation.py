"""The top and lateral navigation use one guarded route in a real Streamlit run."""
from pathlib import Path
from unittest import TestCase, main
import sys

from streamlit.testing.v1 import AppTest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

APP = """
import streamlit as st
from gestao_shell import render_sidebar_navigation, render_workspace, render_workspace_style
pages = ["equipes", "indicadores", "historico"]
labels = {"equipes": "Equipes", "indicadores": "Indicadores", "historico": "Histórico",
          "configuracoes": "Configurações"}
if st.session_state.get("pagina") not in pages:
    st.session_state.pagina = pages[0]
with st.sidebar:
    render_sidebar_navigation(st, pages=pages, labels=labels)
render_workspace_style(st)
render_workspace(st, title=labels[st.session_state.pagina], subtitle="Setta", period="NOV/26",
                 pages=pages, labels=labels)
st.text("route:" + st.session_state.pagina)
"""


class TestNativeNavigation(TestCase):
    def test_shared_route_bidirectionally_and_permission_filter(self):
        app = AppTest.from_string(APP)
        app.session_state.pagina = "configuracoes"
        app.run()
        self.assertFalse(app.exception)
        self.assertEqual(app.text[0].value, "route:equipes")
        self.assertEqual(len(app.sidebar.button), 3)
        self.assertEqual(len(app.main.button), 3)
        self.assertNotIn("CONFIGURAÇÕES", [btn.label for btn in app.button])
        for location in ("top", "side"):
            self.assertEqual(app.button(key=f"gestao_{location}_nav_equipes").proto.type, "primary")
        app.button(key="gestao_top_nav_indicadores").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.text[0].value, "route:indicadores")
        self.assertEqual(app.sidebar.button(key="gestao_side_nav_indicadores").proto.type, "primary")
        app.sidebar.button(key="gestao_side_nav_historico").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.text[0].value, "route:historico")
        self.assertEqual(app.main.button(key="gestao_top_nav_historico").proto.type, "primary")


if __name__ == "__main__":
    main()
