from __future__ import annotations

from hashlib import sha256
import html
import json
from datetime import datetime
from zoneinfo import ZoneInfo
import pandas as pd
import streamlit as st

from ui_refinements import SETTA_YELLOW, brand_palette
from indicadores_pdf import EXPORT_LAYOUT_VERSION, gerar_pdf_indicadores
from indicadores_regras import consolidar_ultimo_por_mes, meses_disponiveis, preparar_exportacao, rotulo_mes
from indicadores_entregas_v2 import render_alimentacao_entregas_v2
import indicadores_acuracia as _acuracia
from indicadores_acuracia import INICIO as ACURACIA_INICIO, linhas_previa_acuracia, render_alimentacao_acuracia
from indicadores_historico import render_historico_otif
from indicadores_export_auditoria import render_audit


@st.cache_data(ttl=300,show_spinner=False,max_entries=10)
def _pdf_indicadores_cache(payload, layout_version):
    # layout_version faz parte da chave do cache para que alterações no
    # gerador de impressão nunca reutilizem imagens de layouts anteriores.
    _ = layout_version
    return gerar_pdf_indicadores(json.loads(payload))


def _pct(v):
    try:
        return f"{float(v):.2f}%".replace('.', ',')
    except Exception:
        return "—"


def _pct_diff(v):
    try:
        n = float(v)
        return f"{n:+.2f}%".replace('.', ',')
    except Exception:
        return "—"


def _safe(v):
    return html.escape(str(v))


def _month_label(value):
    d = pd.to_datetime(value, errors="coerce")
    if pd.isna(d):
        return _safe(value or "—")
    meses = ["JAN", "FEV", "MAR", "ABR", "MAI", "JUN", "JUL", "AGO", "SET", "OUT", "NOV", "DEZ"]
    return f"{meses[d.month-1]}/{d.year}"


def _row_month_label(row):
    label = _month_label(row.get("competencia"))
    obs = row.get("observacao")
    if isinstance(obs, str) and obs.strip().startswith("{"):
        try:
            obs = json.loads(obs)
        except Exception:
            obs = {}
    if isinstance(obs, dict):
        status = str(obs.get("status_competencia") or "").upper()
        if status == "PARCIAL":
            return f"{label} · PARCIAL"
        if status == "FECHADO":
            return f"{label} · FECHADO"
    return label


def _prepare_rows(rows, view):
    ordered = sorted(rows, key=lambda r: pd.to_datetime(r.get("competencia"), errors="coerce"))
    if view != "month" or not ordered:
        return ordered
    # Fechamento mensal: o resultado do mês é sempre o último lançamento,
    # nunca média das medições realizadas ao longo do mês.
    return consolidar_ultimo_por_mes(ordered)


def _kpis(rows, selected_index=None):
    previa = False
    ordered = rows or []
    if not ordered:
        valor = meta = diff = None
        status = "Sem histórico"
        status_cls = "neutral"
        selected_label = "Nenhum lançamento"
    else:
        idx = selected_index if selected_index is not None and 0 <= selected_index < len(ordered) else len(ordered) - 1
        selected = ordered[idx]
        valor = float(selected.get("valor")) if selected.get("valor") is not None else None
        meta = float(selected.get("meta")) if pd.notna(selected.get("meta")) else None
        diff = valor - meta if valor is not None and meta is not None else None
        status = "Acima da meta" if diff is not None and diff >= 0 else ("Abaixo da meta" if diff is not None else "Sem meta")
        status_cls = "ok" if diff is not None and diff >= 0 else ("bad" if diff is not None else "neutral")
        selected_label = _row_month_label(selected)
        previa = selected.get("_acuracia_previa") is True
        if previa:
            status, status_cls = "Parcial", "neutral"
    meta_ref = "Meta mensal" if previa else ""
    diff_label = "" if previa else "Resultado − meta"
    diff_text = f"{diff:+.2f} p.p.".replace(".", ",", 1) if diff is not None and previa else _pct_diff(diff)
    return f'''<div class="ind-kpis">
      <div class="ind-kpi"><div class="ind-kpi-label">RESULTADO SELECIONADO</div><div class="ind-kpi-value">{_pct(valor)}</div><div class="ind-kpi-sub">{selected_label}</div></div>
      <div class="ind-kpi"><div class="ind-kpi-label">META</div><div class="ind-kpi-value">{_pct(meta) if meta is not None else '—'}</div>{f'<div class="ind-kpi-sub">{meta_ref}</div>' if meta_ref else ""}</div>
      <div class="ind-kpi"><div class="ind-kpi-label">DIFERENÇA</div><div class="ind-kpi-value">{diff_text if diff is not None else '—'}</div>{f'<div class="ind-kpi-sub">{diff_label}</div>' if diff_label else ""}</div>
      <div class="ind-kpi ind-status {status_cls}"><div class="ind-status-arrow">{'↑' if status_cls=='ok' else ('↓' if status_cls=='bad' else '—')}</div><div><div class="ind-kpi-label">STATUS</div><div class="ind-status-text">{status}</div><div class="ind-kpi-sub">{selected_label}</div></div></div>
    </div>'''


def _pending_accuracy_months(rows, now=None):
    if now is None:
        now = datetime.now(ZoneInfo("America/Sao_Paulo"))
    current = pd.Period(now.strftime("%Y-%m"), freq="M")
    first = max(pd.Period(ACURACIA_INICIO, freq="M"), current - 11)
    verified = {str(item.get("competencia") or "")[:7] for item in rows if item.get("valor") is not None}
    return [str(month) for month in pd.period_range(first, current, freq="M")
            if str(month) not in verified]


def _chart_axis(rows, pending):
    items = [(str(row.get("competencia") or "")[:10], _row_month_label(row), i, None)
             for i, row in enumerate(rows)]
    items += [(month + "-01", _month_label(month + "-01"), None, month) for month in pending]
    items.sort(key=lambda item: item[0])
    positions = {index: order for order, (_, _, index, _) in enumerate(items) if index is not None}
    pending_positions = [order for order, (_, _, _, month) in enumerate(items) if month is not None]
    labels = [label + (" · PENDENTE" if month else "") for _, label, _, month in items]
    return [positions[i] for i in range(len(rows))], labels, pending_positions


def _chart(rows, title, chart_key, pending=()):
    if not rows and not pending:
        st.markdown('<div class="ind-empty">Nenhum lançamento histórico.</div>', unsafe_allow_html=True)
        return None

    try:
        import plotly.graph_objects as go
    except Exception:
        st.error("Não foi possível carregar o componente gráfico.")
        return None

    labels = [_row_month_label(r) for r in rows]
    positions, ticks, pending_positions = _chart_axis(rows, pending)
    values = [float(r.get("valor") or 0) for r in rows]
    metas = [float(r["meta"]) if pd.notna(r.get("meta")) else None for r in rows]

    config = st.session_state.get("config") or {}
    palette = brand_palette(config.get("tema") != "Escuro")
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=positions,
        y=values,
        name="Resultado",
        marker=dict(color=["#537898" if row.get("_acuracia_previa") is True else SETTA_YELLOW for row in rows],
                    line=dict(width=0)),
        text=[_pct(v) for v in values],
        textposition="outside",
        textfont=dict(color=palette["ink"], size=12),
        customdata=[[labels[i], _pct(metas[i])] for i in range(len(rows))],
        hovertemplate="%{customdata[0]}<br>Resultado: %{y:.2f}%<br>Meta: %{customdata[1]}<extra>Clique para selecionar</extra>",
        cliponaxis=False,
    ))
    fig.add_trace(go.Scatter(
        x=positions, y=metas, name="Meta", mode="lines+markers",
        line=dict(color=palette["contrast"], width=3), marker=dict(color=palette["contrast"], size=5),
        hovertemplate="%{customdata[0]}<br>Meta: %{y:.2f}%<extra></extra>",
        customdata=[[labels[i]] for i in range(len(rows))],
    ))
    # Altura e eixos dimensionados para leitura confortável em monitores e notebooks.
    chart_height = 332 if len(ticks) <= 12 else 370
    axis_max = max(105.0, max(values + [meta for meta in metas if meta is not None], default=0) * 1.08)
    for x in pending_positions:
        fig.add_vrect(x0=x-.43, x1=x+.43, fillcolor="rgba(255,187,0,.09)",
                      line_width=0, layer="below")
        fig.add_annotation(x=x, y=.50, yref="paper", text="Pendente",
                           showarrow=False, textangle=-90 if len(ticks)>8 else 0,
                           font=dict(color=palette["muted"], size=11))
    fig.update_layout(
        height=chart_height,
        margin=dict(l=42, r=22, t=40, b=52 if len(ticks) <= 12 else 86),
        paper_bgcolor=palette["chart"], plot_bgcolor=palette["chart"],
        font=dict(color=palette["muted"], size=12),
        hoverlabel=dict(bgcolor=palette["panel"], font_color=palette["ink"]),
        bargap=0.30, showlegend=False, clickmode="event+select",
        xaxis=dict(
            tickmode="array", tickvals=list(range(len(ticks))), ticktext=ticks,
            range=[-.55, len(ticks)-.42],
            tickangle=-35 if len(ticks) > 8 else 0,
            showgrid=False, zeroline=False, fixedrange=True,
            tickfont=dict(size=11, color=palette["muted"]), automargin=True,
        ),
        yaxis=dict(
            range=[0, axis_max], tickmode="array", tickvals=[0, 20, 40, 60, 80, 100],
            ticksuffix="%", gridcolor=palette["line"], zeroline=False, fixedrange=True,
            tickfont=dict(size=11, color=palette["muted"]), automargin=True,
        ),
        dragmode=False,
    )
    event = st.plotly_chart(
        fig, use_container_width=True, key=chart_key,
        on_select="rerun", selection_mode="points",
        config={"displayModeBar": False, "responsive": True, "scrollZoom": False, "doubleClick": False},
    )
    if event is not None:
        try:
            points = event.selection.point_indices
            if points:
                return int(points[0])
        except Exception:
            pass
    return None


def _alterar_visao_indicador(state_key: str, selected_key: str, value: str) -> None:
    """Atualiza estado ANTES do rerun natural do botão, sem segundo rerun."""
    st.session_state[state_key] = value
    st.session_state[selected_key] = None


def _render_indicator(name, rows, index, *, erro_acuracia=False, previas=None):
    state_key = f"ind_view_{index}"
    selected_key = f"ind_selected_{index}"
    if state_key not in st.session_state:
        st.session_state[state_key] = "month" if name in ("ENTREGAS NO PRAZO", "ACURÁCIA DE ESTOQUE") else "all"
    if selected_key not in st.session_state:
        st.session_state[selected_key] = None

    view = st.session_state[state_key]
    previews = linhas_previa_acuracia(rows, previas) if name == "ACURÁCIA DE ESTOQUE" else []
    chart_rows = _prepare_rows(rows + previews, view)
    if not chart_rows:
        st.session_state[selected_key] = None

    with st.container(border=True):
        st.markdown(f'<div class="ind-section-title">{index:02d} · {_safe(name)}</div>', unsafe_allow_html=True)

        c1, c2, c3 = st.columns([1, 1, 4.5], gap="small")
        with c1:
            st.button("VISÃO TOTAL", key=f"ind_all_{index}", use_container_width=True,
                      type="primary" if view == "all" else "secondary",
                      on_click=_alterar_visao_indicador,
                      args=(state_key, selected_key, "all"))
        with c2:
            st.button("POR MÊS", key=f"ind_month_{index}", use_container_width=True,
                      type="primary" if view == "month" else "secondary",
                      on_click=_alterar_visao_indicador,
                      args=(state_key, selected_key, "month"))

        selected_index = st.session_state.get(selected_key)
        if selected_index is not None and selected_index >= len(chart_rows):
            selected_index = None
            st.session_state[selected_key] = None

        pending = _pending_accuracy_months(rows + previews) if name == "ACURÁCIA DE ESTOQUE" else []
        if previews:
            latest_preview = max(previews, key=lambda row: row["competencia"])
            cutoff = datetime.fromisoformat(latest_preview["competencia"]).strftime("%d/%m")
            st.caption(f"Prévia até {cutoff}")
        if pending:
            labels_pending = ", ".join(_month_label(month + "-01") for month in pending)
            st.markdown(f'<p class="gestao-kpi-pendente"><strong>{labels_pending}:</strong> '
                        'aguardando a acurácia confirmada no Fechamento Mensal.</p>', unsafe_allow_html=True)
        st.markdown(_kpis(chart_rows, selected_index), unsafe_allow_html=True)
        if name == "ACURÁCIA DE ESTOQUE" and chart_rows:
            selected = chart_rows[selected_index if selected_index is not None else -1]
            # A consolidação mensal via Pandas converte contagens de colunas
            # esparsas em floats. Os detalhes leem o registro validado original.
            render_details = getattr(_acuracia, "render_detalhes_previa", None)
            if render_details is not None:
                render_details(next(
                    (p for p in previews if p["competencia"] == selected.get("competencia")), None,
                ))
        # O gráfico e o cabeçalho agora compartilham o MESMO container.
        # Antes, tags HTML divididas entre st.markdown não envolviam o Plotly.
        with st.container(border=True):
            st.markdown('''<div class="ind-chart-head">
              <div class="ind-chart-title">Comparativo histórico</div>
              <div class="ind-legend"><span><i class="ind-dot result"></i>Resultado</span>
              <span><i class="ind-dot target"></i>Meta</span>'''
                + ('<span><i class="ind-dot partial"></i>Parcial</span>' if previews else '')
                + '</div></div>', unsafe_allow_html=True)
            clicked = _chart(chart_rows, name, f"ind_chart_{index}_{view}", pending=pending)

        if clicked is not None and clicked != selected_index and 0 <= clicked < len(chart_rows):
            st.session_state[selected_key] = clicked
            st.rerun()

        st.markdown('<div class="ind-actions-title">AÇÕES DO INDICADOR</div>', unsafe_allow_html=True)
        if name == "ENTREGAS NO PRAZO":
            render_alimentacao_entregas_v2(rows)
            render_historico_otif()
            render_audit(name, rows)
        elif name == "ACURÁCIA DE ESTOQUE":
            if erro_acuracia:
                st.warning("A fonte de acurácia do Fechamento Mensal está indisponível.")
            render_alimentacao_acuracia(rows)
            render_audit(name, rows)
        else:
            with st.expander(f"ALIMENTAR · {name}", expanded=False):
                st.caption("Estrutura preparada. A lógica de alimentação deste indicador será configurada na próxima etapa.")
            with st.expander("CONSULTAR · HISTÓRICO DETALHADO", expanded=False):
                st.caption("Estrutura preparada. O histórico detalhado será habilitado quando a regra deste indicador for construída.")


def render_indicadores(indicadores):
    # Assinatura de entrada estável, inclusive durante uma atualização do app.
    erro_acuracia, previas = False, {}
    if isinstance(indicadores, tuple):
        if len(indicadores) == 3:
            indicadores, erro_acuracia, previas = indicadores
        else:
            indicadores, erro_acuracia = indicadores
    groups = {"ACURÁCIA DE ESTOQUE": [], "ENTREGAS NO PRAZO": [], "5S": [], "PRODUTIVIDADE": []}
    aliases = {
        "ACURACIDADE DE ESTOQUE": "ACURÁCIA DE ESTOQUE",
        "ACURÁCIDADE DE ESTOQUE": "ACURÁCIA DE ESTOQUE",
        "ACURÁCIA DE ESTOQUE": "ACURÁCIA DE ESTOQUE",
        "ACURACIA DE ESTOQUE": "ACURÁCIA DE ESTOQUE",
        "ENTREGAS NO PRAZO": "ENTREGAS NO PRAZO",
        "5S": "5S",
        "PRODUTIVIDADE": "PRODUTIVIDADE",
    }
    for row in indicadores or []:
        key = aliases.get(str(row.get("indicador") or "").strip().upper())
        if key in groups:
            groups[key].append(row)

    st.markdown('''<style>
    /* Gestão Operacional: identidade própria com tipografia legível e espaçamento equilibrado */
    .ind-page-title{font-size:24px;font-weight:850;color:var(--setta-ink);text-transform:uppercase;letter-spacing:-.2px;margin:4px 0 5px}
    .ind-page-sub{font-size:13px;color:var(--setta-muted);margin-bottom:16px}
    .ind-section-title{font-size:18px;font-weight:850;color:#fff;background:var(--setta-charcoal);border-left:5px solid var(--setta-brand);border-radius:6px;text-transform:uppercase;letter-spacing:.2px;margin:2px 0 15px;padding:8px 12px}
    .ind-kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:13px;margin:4px 0 16px}
    .ind-kpi{position:relative;min-width:0;min-height:105px;border:1px solid var(--setta-line);border-radius:13px;background:var(--setta-panel);padding:16px 18px;box-sizing:border-box;overflow:hidden}
    .ind-kpi:after{content:"";position:absolute;width:76px;height:76px;border-radius:50%;right:-30px;bottom:-40px;background:rgba(255,187,0,.04);pointer-events:none}
    .ind-kpi-label{font-size:11px;font-weight:800;color:var(--setta-muted);letter-spacing:.6px;text-transform:uppercase}
    .ind-kpi-value{font-size:30px;line-height:1.13;font-weight:900;color:var(--setta-ink);margin-top:8px;font-variant-numeric:tabular-nums}
    .ind-kpi-sub{font-size:11px;color:var(--setta-muted);margin-top:6px;line-height:1.4}
    .ind-status{display:flex;align-items:center;gap:14px}.ind-status:after{background:rgba(34,197,94,.06)}
    .ind-status.bad:after{background:rgba(255,77,79,.06)}.ind-status.neutral:after{background:rgba(140,150,145,.05)}
    .ind-status-arrow{width:42px;height:42px;border-radius:50%;display:flex;align-items:center;justify-content:center;background:rgba(34,197,94,.12);color:var(--setta-good);font-size:23px;font-weight:900;flex:0 0 42px}
    .ind-status.bad .ind-status-arrow{background:rgba(255,77,79,.12);color:var(--setta-bad)}.ind-status.neutral .ind-status-arrow{background:rgba(140,150,145,.12);color:var(--setta-muted)}
    .ind-status-text{font-size:16px;font-weight:850;color:var(--setta-good);margin-top:7px;line-height:1.25}.ind-status.bad .ind-status-text{color:var(--setta-bad)}.ind-status.neutral .ind-status-text{color:var(--setta-muted)}
    .ind-chart-head{display:flex;justify-content:space-between;align-items:center;gap:16px;border-bottom:1px solid var(--setta-line);padding:0 1px 13px;margin:0 0 4px}
    .ind-chart-title{font-size:14px;font-weight:850;color:var(--setta-ink)}
    .ind-legend{display:flex;align-items:center;gap:18px;margin:0;font-size:12px;color:var(--setta-muted)}
    .ind-legend span{display:flex;align-items:center;gap:7px}
    .ind-dot{display:inline-block;width:17px;height:5px;border-radius:6px}
    .ind-dot.partial{background:#537898}.ind-dot.result{background:var(--setta-brand)}.ind-dot.target{background:var(--setta-ink)}
    .ind-actions-title{font-size:12px;font-weight:850;color:var(--setta-muted);letter-spacing:.5px;text-transform:uppercase;margin:18px 2px 10px;padding-top:15px;border-top:1px solid var(--setta-line)}
    div[data-testid="stExpander"]{margin-top:8px!important;margin-bottom:8px!important}
    div[data-testid="stExpander"] details summary{min-height:48px!important;display:flex!important;align-items:center!important}
    .ind-empty{height:160px;display:flex;align-items:center;justify-content:center;color:var(--setta-muted);font-size:13px;border-radius:10px;background:var(--setta-panel);margin-bottom:0}
    .ind-export{display:flex;justify-content:flex-end;margin:0 0 14px}
    .ind-export-label{font-size:12px;color:var(--setta-muted);text-transform:uppercase;letter-spacing:.35px;margin:14px 0 7px;text-align:right}
    div[data-testid="stPlotlyChart"]{margin-top:0!important;margin-bottom:0!important}
    div[data-testid="stVerticalBlockBorderWrapper"]{border-color:var(--setta-line)!important;background:var(--setta-panel)!important;border-radius:15px!important}
    @media(max-width:1080px){.ind-kpis{grid-template-columns:repeat(2,minmax(0,1fr))}}
    @media(max-width:670px){.ind-section-title{font-size:16px}.ind-kpi{padding:13px 14px;min-height:98px}.ind-kpi-value{font-size:25px}.ind-chart-head{flex-wrap:wrap;gap:8px}.ind-legend{font-size:11px}}
    @media(max-width:420px){.ind-kpis{grid-template-columns:1fr}.ind-kpi{min-height:92px}}
    </style>''', unsafe_allow_html=True)

    options = list(groups)
    name = st.radio("Indicador", options, key="gestao_indicador_aba", horizontal=True,
                    label_visibility="collapsed")
    if name:
        _render_indicator(name, groups[name], options.index(name)+1, erro_acuracia=erro_acuracia, previas=previas)

    st.markdown('<div class="ind-export-label">DIVULGAÇÃO · FECHAMENTO MENSAL</div>', unsafe_allow_html=True)
    meses = meses_disponiveis(indicadores or [])
    exp_modo_col, exp_mes_col, exp_btn_col = st.columns([1.6, 1.8, 1.4], gap="small")
    with exp_modo_col:
        modo_exportacao = st.selectbox(
            "PERÍODO DE EXPORTAÇÃO",
            ["ATUAL", "MÊS ESPECÍFICO"],
            key="indicadores_export_modo",
        )
    with exp_mes_col:
        mes_exportacao = None
        if modo_exportacao == "MÊS ESPECÍFICO":
            if meses:
                mes_exportacao = st.selectbox(
                    "MÊS",
                    meses,
                    format_func=rotulo_mes,
                    key="indicadores_export_mes",
                )
            else:
                st.text_input("MÊS", value="Sem histórico", disabled=True, key="indicadores_export_mes_vazio")
        else:
            st.text_input("REFERÊNCIA", value="Última competência exportável", disabled=True, key="indicadores_export_atual")

    source_stamp = sha256(json.dumps(indicadores or [], ensure_ascii=False, sort_keys=True,
                                    default=str).encode("utf-8")).hexdigest()
    export_selection = (modo_exportacao, mes_exportacao, EXPORT_LAYOUT_VERSION, source_stamp)
    zip_key = "setta_indicadores_imagens_prontas"
    blocked = modo_exportacao == "MÊS ESPECÍFICO" and not mes_exportacao
    with exp_btn_col:
        st.markdown('<div style="height:28px"></div>', unsafe_allow_html=True)
        if st.button("PREPARAR IMAGENS", key="preparar_indicadores_imagens", disabled=blocked):
            st.session_state.pop(zip_key, None)
            try:
                dados_exportacao = preparar_exportacao(indicadores or [], modo_exportacao, mes_exportacao)
                # Mantém o recorte explícito na imagem oficial.
                if modo_exportacao == "MÊS ESPECÍFICO":
                    corte = pd.Period(str(mes_exportacao), freq="M")
                    dados_exportacao = [
                        row for row in dados_exportacao
                        if pd.notna(dt := pd.to_datetime(row.get("competencia"), errors="coerce"))
                        and dt.year == corte.year and dt.to_period("M") <= corte
                    ]
                payload_pdf = json.dumps(dados_exportacao, ensure_ascii=False, sort_keys=True, default=str)
                with st.spinner("Preparando as imagens oficiais..."):
                    imagens_zip = _pdf_indicadores_cache(payload_pdf, "|".join(str(v) for v in export_selection))
                st.session_state[zip_key] = (export_selection, imagens_zip)
            except Exception as exc:
                st.error(f"Não foi possível gerar as imagens: {exc}")
        pronto = st.session_state.get(zip_key)
        if pronto and pronto[0] == export_selection and not blocked:
            sufixo = mes_exportacao if modo_exportacao == "MÊS ESPECÍFICO" else "atual"
            st.download_button(
                "EXPORTAR IMAGENS", data=pronto[1], file_name=f"indicadores_{sufixo}.zip",
                mime="application/zip", width="stretch", type="primary",
                key="exportar_indicadores_imagens", on_click="ignore",
            )

