"""Exercise the real authenticated entrypoint without credentials or network."""
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest import TestCase, main
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class DatabaseReadStub:
    """Only selects are expected for this navigation test."""

    def table(self, name):
        return self

    def select(self, *_args, **_kwargs):
        return self

    eq = order = limit = select

    def execute(self):
        return SimpleNamespace(data=[])


class TestNativeNavigation(TestCase):
    def test_sidebar_routes_stay_guarded_and_header_tracks_actual_page(self):
        profile = {"nome": "Teste <SETTA>", "perfil": "CONSULTA"}
        client = DatabaseReadStub()
        with (
            patch("controle_acesso.render_login", return_value=(client, profile)),
            patch("controle_acesso.permissao", side_effect=lambda _p, page, action: action == "ver" and page != "configuracoes"),
            patch("supabase_client.get_client", return_value=client),
            patch("indicadores_dashboard.render_indicadores"),
        ):
            app = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=12)
            app.session_state["pagina"] = "configuracoes"
            app.run()
            self.assertFalse(app.exception)
            self.assertEqual(app.session_state["pagina"], "indicadores")
            names = [btn.label for btn in app.sidebar.button]
            self.assertEqual(names, ["Gestão de Equipes", "Alimentar Indicadores", "Histórico", "Sair"])
            self.assertNotIn("Configurações", [btn.label for btn in app.button])
            self.assertEqual(app.sidebar.button(key="gestao_nav_btn_1").proto.type, "primary")
            self.assertIn("monitoring", app.sidebar.button(key="gestao_nav_btn_1").proto.icon)
            self.assertFalse(app.main.button)
            for element in ('gestao-v2-menu-toggle', 'data-gestao-route="1"', 'Teste &lt;SETTA&gt; · Consulta',
                            'class="gestao-v2-mark"', 'class="gestao-v2-stamps"'):
                self.assertTrue(any(element in node.proto.body for node in app.get("html")), element)
            app.sidebar.button(key="gestao_nav_btn_2").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.session_state["pagina"], "historico")
            self.assertEqual(app.sidebar.button(key="gestao_nav_btn_2").proto.type, "primary")
            self.assertTrue(any('data-gestao-route="2"' in node.proto.body for node in app.get("html")))
            self.assertFalse(any('data-gestao-route="1"' in node.proto.body for node in app.get("html")))


if __name__ == "__main__":
    main()
