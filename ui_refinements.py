"""Acabamento independente do Gestão Operacional, sem alterar lógica de dados."""
from __future__ import annotations


SETTA_YELLOW = "#ffbb00"
SETTA_CHARCOAL = "#333333"
SETTA_TABLE_HEADER = "#424242"


def brand_palette(light: bool = False) -> dict[str, str]:
    if light:
        return dict(ink="#333333", muted="#525252", page="#f0f0f0", panel="#ffffff",
                    sidebar="#ffffff", line="#e1e1e1", hover="#f8f0da", chart="#ffffff",
                    contrast="#333333", good="#23653a", bad="#981e28")
    return dict(ink="#fafafa", muted="#c9c9c9", page="#1e1e1e", panel="#2b2b2b",
                sidebar="#242424", line="#4f4f4f", hover="#332d20", chart="#2b2b2b",
                contrast="#fafafa", good="#59de88", bad="#ff7779")


def apply_ui_refinements(st, *, primary: str = SETTA_YELLOW, light: bool = False) -> None:
    colors = brand_palette(light)
    variables = ";".join(f"--setta-{key}:{value}" for key, value in colors.items())
    variables += f";--setta-brand:{SETTA_YELLOW};--setta-charcoal:{SETTA_CHARCOAL};--setta-head:{SETTA_TABLE_HEADER}"
    # A configuração existente de tema e cor continua funcionando; a marca
    # institucional permanece nas faixas e nos elementos de identificação.
    st.markdown(
        """
<style data-gestao-internal-style>
/* SETTA | faixa grafite, identificação amarela e superfícies neutras */
:root { __VARIABLES__; }
:root { --setta-font: Calibri, "Segoe UI", Arial, sans-serif; }
html, body, [data-testid="stApp"] { font-family: var(--setta-font); }
[data-testid="stApp"] { background:var(--setta-page) !important; color:var(--setta-ink) !important; }
header[data-testid="stHeader"], [data-testid="stToolbar"] {
    background:var(--setta-charcoal) !important;
    border-bottom-color:var(--setta-charcoal) !important;
}
section[data-testid="stSidebar"] {
    background:var(--setta-sidebar) !important; border-color:var(--setta-line) !important;
}
[data-testid="stSidebar"] .stButton > button[kind="primary"] {
    background:var(--setta-hover) !important; border-left-color:var(--setta-brand) !important;
    color:var(--setta-contrast) !important;
}
.sidebar-logo-section { border-bottom:2px solid var(--setta-brand) !important; }
.hero {
    color:#fff; background:var(--setta-charcoal) !important; border:0 !important;
    border-bottom:5px solid var(--setta-brand) !important;
    border-radius:13px !important;
}
.hero h1, .hero p { color:#fff !important; }
.hero .period {
    color:#333 !important; background:var(--setta-brand) !important;
    border-color:var(--setta-brand) !important; white-space:nowrap;
}
.section { color:var(--setta-ink) !important; border-left:3px solid var(--setta-brand); padding-left:10px; }
.panel, .notice, [data-testid="stMetric"], .ge-kpi, .ge-overview-panel, .ge-team-card,
.ge-person-card, .org-wrap, .org-node, .meta-card, .ge-click-card {
    background:var(--setta-panel) !important; border-color:var(--setta-line) !important;
}
.ge-kpi .value, .ge-panel-title, .ge-team-title, .ge-mini .name, .ge-colab-name,
.meta-name { color:var(--setta-ink) !important; }
.ge-kpi .label, .ge-kpi .sub, .ge-tabs-note, .ge-colab-meta, .ge-colab-team,
.ge-mini .sub { color:var(--setta-muted) !important; }
.ge-mini { border-bottom-color:var(--setta-line) !important; }
.ge-bar, .meta-progress { background:var(--setta-line) !important; }
.ge-mini .rank, .ge-bar span { background:var(--setta-brand) !important; color:#333; }
.ge-colab-card.selected, .ge-colab-photo-wrap, .org-node.root { border-color:var(--setta-brand) !important; }
[data-testid="stTabs"] button[aria-selected="true"] {
    color:var(--setta-ink) !important; box-shadow:inset 0 -3px 0 var(--setta-brand);
}
.stApp [data-testid="stLinkButton"] a { color:var(--setta-ink); border-color:var(--setta-line); }
html, body, [data-testid="stApp"] { -webkit-font-smoothing: antialiased; }
.main .block-container, [data-testid="stMainBlockContainer"] {
    max-width: 1680px !important;
    padding-left: clamp(16px, 2.6vw, 42px) !important;
    padding-right: clamp(16px, 2.6vw, 42px) !important;
    padding-bottom: 64px !important;
}
.hero {
    min-height: 104px !important;
    padding: 20px 24px !important;
    margin: 12px 0 22px !important;
    box-shadow: 0 8px 25px rgba(0,0,0,.08);
}
.hero h1 {
    font-size: clamp(24px, 1.95vw, 32px) !important;
    line-height: 1.16 !important;
    letter-spacing: -.3px !important;
    overflow-wrap: anywhere;
}
.hero p { font-size: 14px !important; line-height: 1.55 !important; }
.hero .period { padding: 11px 16px !important; font-size: 12px !important; letter-spacing: .25px; }
.section { font-size: 15px !important; margin-top: 22px !important; margin-bottom: 12px !important; }
.panel { border-radius: 14px !important; margin-top: 16px !important; padding: 18px !important; }
.sidebar-logo-section { margin-bottom: 15px !important; }
.sidebar-footer { font-size: 11px !important; line-height: 1.65 !important; }
[data-testid="stSidebar"] .stButton > button {
    min-height: 45px !important;
    height: 45px !important;
    font-size: 13px !important;
    border-radius: 10px !important;
    transition: background .15s ease, border-color .15s ease !important;
}
[data-testid="stSidebar"] .stButton > button:not([kind="primary"]):hover {
    background: var(--setta-hover) !important;
    border-color: var(--setta-line) !important;
}
[data-testid="stButton"] button,
[data-testid="stFormSubmitButton"] button,
[data-testid="stDownloadButton"] button {
    min-height: 39px;
    font-size: 12px;
    font-weight: 750;
    border-radius: 10px;
    transition: filter .16s ease, border-color .16s ease, background .16s ease;
}
[data-testid="stButton"] button:hover,
[data-testid="stFormSubmitButton"] button:hover,
[data-testid="stDownloadButton"] button:hover { filter: brightness(1.05); }
button:focus-visible, input:focus-visible, select:focus-visible,
[role="button"]:focus-visible {
    outline: 2px solid __PRIMARY__ !important;
    outline-offset: 2px;
}
[data-testid="stExpander"] summary {
    font-size: 13px !important;
    font-weight: 700 !important;
    color: var(--setta-ink) !important;
}
[data-testid="stExpander"] details {
    border-color: var(--setta-line) !important;
    border-radius: 11px !important;
}
[data-testid="stDataFrame"], [data-testid="stDataEditor"] {
    border-radius: 12px !important;
    overflow: hidden;
}
.stCaption, [data-testid="stCaptionContainer"] {
    font-size: 12px !important;
    color: var(--setta-muted) !important;
}
@media (max-width: 900px) {
    .hero { gap: 12px !important; padding: 18px !important; }
}
@media (max-width: 640px) {
    .hero { flex-wrap: wrap !important; align-items: flex-start !important; }
    .hero h1 { font-size: 23px !important; }
    .hero .period { padding: 8px 12px !important; }
    .sidebar-logo-section { margin-top: 0 !important; }
}
@media (prefers-reduced-motion: reduce) {
    [data-testid="stButton"] button, [data-testid="stSidebar"] button { transition: none !important; }
}
</style>
        """.replace("__PRIMARY__", primary)
          .replace("__VARIABLES__", variables),
        unsafe_allow_html=True,
    )
