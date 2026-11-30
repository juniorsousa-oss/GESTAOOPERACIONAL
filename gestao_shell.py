"""Estrutura visual do MRP aplicada à Gestão sem controlar autenticação ou dados."""
from base64 import b64encode
from functools import lru_cache
from html import escape
from pathlib import Path

_ROOT = Path(__file__).resolve().parent


@lru_cache(maxsize=1)
def _assets():
    def encode(name):
        return b64encode((_ROOT / "login_assets" / name).read_bytes()).decode("ascii")
    return encode("setta-logo-oficial.svg"), encode("outfit-latin.woff2")


def render_workspace(st, *, title, subtitle, period):
    logo, _ = _assets()
    image = f'<img src="data:image/svg+xml;base64,{logo}" alt="SETTA">'
    st.markdown(
        '<header class="gestao-workspace-head" aria-label="Gestão Operacional SETTA">'
        f'<div class="gestao-workspace-brand">{image}</div>'
        '<div class="gestao-workspace-copy"><div class="gestao-breadcrumb">GESTÃO OPERACIONAL / SETTA</div>'
        f'<h1>{escape(str(title))}</h1><p>{escape(str(subtitle))}</p></div>'
        f'<div class="gestao-workspace-period"><span>COMPETÊNCIA</span><strong>{escape(str(period))}</strong></div>'
        '</header>', unsafe_allow_html=True,
    )


def render_team_summary(st, values):
    items = ''.join(
        f'<article class="gestao-number"><span>{escape(label)}</span><strong>{int(value)}</strong></article>'
        for label, value in values
    )
    st.markdown(
        '<section class="gestao-section-band"><small>01 / ALMOXARIFADO</small>'
        '<h2>VISÃO DAS EQUIPES</h2></section>'
        f'<div class="gestao-numbers" aria-label="Resumo das equipes">{items}</div>',
        unsafe_allow_html=True,
    )


def render_workspace_style(st):
    _, outfit = _assets()
    css = (_ROOT / "gestao_shell.css").read_text(encoding="utf-8")
    st.markdown(
        '<style>@font-face{font-family:Outfit;src:url(data:font/woff2;base64,' + outfit
        + ') format("woff2");font-weight:100 900;font-display:swap}' + css + '</style>',
        unsafe_allow_html=True,
    )
