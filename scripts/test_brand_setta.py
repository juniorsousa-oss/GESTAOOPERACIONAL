"""Identidade SETTA no app; sem depender de sessão, Supabase ou dados reais."""
from pathlib import Path
import sys
import tomllib

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from ui_refinements import SETTA_CHARCOAL, SETTA_YELLOW, apply_ui_refinements, brand_palette


class Capture:
    def markdown(self, css, unsafe_allow_html=False):
        self.css = css
        assert unsafe_allow_html


for light in (True, False):
    sink = Capture()
    apply_ui_refinements(sink, primary="#1683ff", light=light)
    palette = brand_palette(light)
    assert f"--setta-brand:{SETTA_YELLOW}" in sink.css
    assert f"--setta-charcoal:{SETTA_CHARCOAL}" in sink.css
    assert f"--setta-panel:{palette['panel']}" in sink.css
    assert palette["ink"] != palette["panel"]
    assert "outline: 2px solid #1683ff" in sink.css
    assert "var(--setta-brand)" in sink.css and "__VARIABLES__" not in sink.css
    assert "max-width: 640px" in sink.css
    assert "prefers-reduced-motion" in sink.css

base = (BASE / ".streamlit" / "config.toml").read_text()
assert tomllib.loads(base)["theme"]["primaryColor"] == SETTA_YELLOW
assert "color:var(--setta-good)" in (BASE / "indicadores_dashboard.py").read_text()
login = (BASE / "controle_acesso.py").read_text()
assert "background:#ffbb00" in login and "border:1px solid #94a3b8" in login
assert "border-radius:16px !important" in login and "width:min(312px,calc(100vw - 56px))" in login
login_form = (BASE / "login_assets" / "gestao_login_form.html").read_text()
assert 'autocomplete="username"' in login_form and 'autocomplete="current-password"' in login_form
assert (BASE / "login_assets" / "setta-logo-oficial.svg").read_text().lstrip().startswith("<svg")
assert (BASE / "login_assets" / "outfit-latin.woff2").read_bytes()[:4] == b"wOF2"
assert "SIL OPEN FONT LICENSE" in (BASE / "login_assets" / "OFL-Outfit.txt").read_text()
print("GESTAO_SETTA_BRAND_OK")
