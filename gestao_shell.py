"""Shell da Gestão Operacional no padrão do MRP SETTA homologado em 69e8491."""
from base64 import b64encode
from functools import lru_cache
from html import escape
from pathlib import Path
import re

_ROOT = Path(__file__).resolve().parent
_ROUTES = {
    "equipes": ("Operações", "groups"),
    "indicadores": ("Acompanhamento", "monitoring"),
    "historico": ("Acompanhamento", "history"),
    "configuracoes": ("Administração", "settings"),
}
_ROUTE_IDS = {page: index for index, page in enumerate(_ROUTES)}
_LOGO_DATA = re.compile(r"data:image/(?:png|jpeg|jpg|webp|gif);base64,[A-Za-z0-9+/=]+")


@lru_cache(maxsize=1)
def _official_logo():
    logo = b64encode((_ROOT / "login_assets" / "setta-logo-oficial.svg").read_bytes()).decode("ascii")
    return f"data:image/svg+xml;base64,{logo}"


def _select_page(st, page, allowed):
    if page in allowed:
        st.session_state.pagina = page


def render_sidebar_navigation(st, *, pages, labels):
    allowed = tuple(pages)
    active = st.session_state.pagina
    previous = None
    with st.container(key="gestao_sidebar_nav"):
        for page, (group, icon) in _ROUTES.items():
            if page not in allowed:
                continue
            if group != previous:
                extra = " sidebar-section-label--following" if previous else ""
                st.html(f'<div class="sidebar-section-label{extra}">{group}</div>')
                previous = group
            st.button(
                str(labels[page]), key=f"gestao_nav_btn_{_ROUTE_IDS[page]}", icon=f":material/{icon}:",
                type="primary" if page == active else "secondary", width="stretch",
                on_click=_select_page, args=(st, page, allowed),
            )


def render_workspace(st, *, title, subtitle, period, page="equipes", account=None, logo=None):
    group = _ROUTES[page][0]
    src = logo if logo and _LOGO_DATA.fullmatch(logo) else _official_logo()
    account = account or {}
    profile = str(account.get("perfil") or "").replace("_", " ").title()
    name = " · ".join(filter(None, (str(account.get("nome") or ""), profile)))
    stamps = f"Competência {period}"
    st.html(
        f'<header class="gestao-v2-header" data-gestao-route="{_ROUTE_IDS[page]}" '
        'aria-label="Gestão Operacional SETTA">'
        '<div class="gestao-v2-top">'
        '<button class="gestao-v2-menu-toggle" type="button" aria-label="Abrir menu lateral" '
        'aria-expanded="false"><i class="gestao-v2-menu-icon" aria-hidden="true"></i></button>'
        f'<span class="gestao-v2-mark"><img src="{escape(src, quote=True)}" alt="SETTA"></span>'
        '<b class="gestao-v2-brand">GESTÃO</b><span class="gestao-v2-name">Gestão Operacional</span>'
        f'<span class="gestao-v2-stamps">{escape(stamps)}</span>'
        f'<span class="gestao-v2-account">{escape(name)}</span></div>'
        '<div class="gestao-v2-intro">'
        f'<div class="gestao-v2-crumb">{group} / {escape(str(title))}</div>'
        f'<h1>{escape(str(title))}</h1><p>{escape(str(subtitle))}</p>'
        f'<span class="gestao-v2-mobile-date">{escape(stamps)}</span></div>'
        '<div class="gestao-tab-loader" role="status" aria-live="polite">Carregando aba…</div></header>'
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


@lru_cache(maxsize=1)
def _assets():
    css, js = ((_ROOT / f"gestao_shell.{ext}").read_text(encoding="utf-8") for ext in ("css", "js"))
    font = b64encode((_ROOT / "login_assets" / "outfit-latin.woff2").read_bytes()).decode("ascii")
    return css, js, font


def render_workspace_style(st):
    css, js, font = _assets()
    st.html(
        '<style>@font-face{font-family:Outfit;src:url(data:font/woff2;base64,'
        + font + ') format("woff2");font-style:normal;font-weight:100 900;font-display:swap}'
        + css + '</style>'
    )
    st.html(
        f"<span hidden data-gestao-shell-bootstrap></span><script>{js}</script>",
        unsafe_allow_javascript=True,
    )
