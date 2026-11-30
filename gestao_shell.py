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


def brand_image():
    logo, _ = _assets()
    return f'<img src="data:image/svg+xml;base64,{logo}" alt="SETTA">'


def _select_page(st, page, allowed):
    if page in allowed:
        st.session_state.pagina = page


def render_navigation(st, *, pages, labels, placement):
    """Both surfaces dispatch to the same route ID; never render unauthorized routes."""
    allowed = tuple(pages)
    active = st.session_state.pagina
    for page in allowed:
        st.button(
            str(labels[page]).upper(),
            key=f"gestao_{placement}_nav_{page}",
            type="primary" if page == active else "secondary",
            on_click=_select_page, args=(st, page, allowed), width="stretch",
        )


def render_sidebar_navigation(st, *, pages, labels):
    st.markdown('<div class="gestao-sidebar-label">NAVEGAÇÃO</div>', unsafe_allow_html=True)
    render_navigation(st, pages=pages, labels=labels, placement="side")


def render_workspace(st, *, title, subtitle, period, pages=(), labels=None):
    st.markdown(
        '<header class="gestao-workspace-head" aria-label="Gestão Operacional SETTA">'
        f'<div class="gestao-workspace-brand">{brand_image()}</div>'
        '</header>', unsafe_allow_html=True,
    )
    if pages:
        with st.container(key="gestao_top_navigation", horizontal=True, gap="xxsmall"):
            render_navigation(st, pages=pages, labels=labels, placement="top")
    st.markdown(
        '<div class="gestao-workspace-intro">'
        f'<div class="gestao-workspace-copy"><h1>{escape(str(title))}</h1>'
        f'<p>{escape(str(subtitle))}</p></div>'
        f'<div class="gestao-workspace-period"><span>COMPETÊNCIA</span><strong>{escape(str(period))}</strong></div>'
        '</div>', unsafe_allow_html=True,
    )


# Follows MRP's native collapse control instead of manipulating the sidebar geometry.
_CLOSE_ON_NAVIGATION = """<script>
(() => {
  if (window.__gestaoCloseOnNavigation) return;
  window.__gestaoCloseOnNavigation = true;
  document.addEventListener("click", (event) => {
    if (!(event.target instanceof Element)) return;
    if (!event.target.closest('[class*="st-key-gestao_side_nav_"] button')) return;
    queueMicrotask(() => {
      const btn = document.querySelector(
        '[data-testid="stSidebar"] button[data-testid="stSidebarCollapseButton"],' +
        '[data-testid="stSidebar"] [data-testid="stSidebarHeader"] button'
      );
      if (btn && btn.getClientRects().length) btn.click();
    });
  }, true);
})();
</script>"""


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

    st.html(_CLOSE_ON_NAVIGATION, unsafe_allow_javascript=True)
