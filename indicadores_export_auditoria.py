"""Auditoria oficial agregada dos indicadores SETTA, sem reprocessar fontes."""
from __future__ import annotations

from collections import Counter
from datetime import date
from decimal import Decimal, InvalidOperation
from io import BytesIO
import json

import streamlit as st
from openpyxl import Workbook

import indicadores_acuracia as acuracia
import setta_excel as brand

OTIF = "ENTREGAS NO PRAZO"
ESTOQUE = acuracia.INDICADOR
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# Mesmas abas da auditoria histórica. Só campos operacionais de lista fechada.
_COMMON = (
    "Projeto", "Código", "Lote", "Data CM", "Projeto_Código", "Tipo", "Tipo II", "Ação MRP",
    "Grupo Solicitação", "Qtd Necessária", "Qtd. necessária", "Qtd Atendida", "Qtd. atendida",
    "Qtd Pendente Atual", "Qtd. pendências", "Estoque atual MRP", "Necessidade MRP",
    "Qtd Elegível OnTime Almox", "Qtd OnTime Almox", "Qtd Excluída Compra",
    "Qtd Excluída Fabricação", "Qtd Excluída S.C.", "Qtd Excluída Causa Externa",
    "Qtd Excluída Janela OnTime Almox", "Motivo Exclusão Janela",
    "Qtd Excluída Consumível OnTime Almox", "Motivo Exclusão Consumível Almox",
)
_OTIF_TABS = {
    "causas": ("Causas", ("Etapa / Causa", "Quantidade")),
    "projetos": ("Projetos", (
        "Projeto", "Data CM", "Projeto Elegível In Full Almox", "Completo Almox",
        "Qtd Elegível In Full Almox", "Qtd Atendida In Full Almox", "Qtd Pendente In Full Almox",
        "Qtd Excluída Externa In Full Almox", "Completo Global", "Qtd Global",
        "Qtd Atendida Global", "Qtd Pendente Global",
    )),
    "solicitacoes": ("Solicitações", _COMMON + (
        "Data Solicitação", "Linhas Origem", "Ação S.C.", "Ação Compra", "Ação Estoque", "Ação Externa",
        "Ação Fabricação", "Classificação OnTime", "Solicitada antes da CM", "Separação mais cedo",
        "Separação mais tarde", "Conferência mais cedo", "Conferência mais tarde", "Qtd Base Global",
        "Qtd OnTime Global", "Qtd OnTime Separação", "Qtd OnTime Conferência",
        "Elegível Inicial OnTime Almox", "Qtd OnTime Almox Simulado Entrega", "Qtd OnTime Global Simulado Entrega",
    )),
    "funil_geral": ("Funil geral", _COMMON + (
        "Descrição", "Linha Relatório Geral", "Data de separação", "Data de conferência", "Última solicitação",
        "Solicitada antes da CM", "Separada no prazo", "Conferida no prazo", "Valor mínimo encontrado",
        "Qtd OnTime Almox Simulado Entrega", "AUD_Camada 1 · Período", "AUD_Camada 2 · Tipo",
        "AUD_Camada 3 · Solicitação", "AUD_Camada 4 · Causa atual",
        "AUD_Camada 5 · Elegibilidade On Time Almox", "AUD_Camada 6 · Resultado",
    )),
    "materiais_mrp": ("Materiais MRP", _COMMON + (
        "Ação S.C.", "Ação Compra", "Ação Estoque", "Ação Fabricação",
        "Diferença Pendência Relatório x Necessidade MRP",
    )),
    "datas_projeto": ("Datas CM", ("Projeto", "Data CM")),
}


def _obs(row):
    raw = row.get("observacao")
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return {}
    return raw if isinstance(raw, dict) else {}


def _date(value):
    try:
        return date.fromisoformat(value).isoformat()
    except (TypeError, ValueError):
        return None


def _num(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        out = Decimal(str(value))
        return out if out.is_finite() else None
    except InvalidOperation:
        return None


def _number(value):
    d = _num(value)
    return float(d) if d is not None else None


def _pct(value):
    d = _num(value)
    return float(d / 100) if d is not None else None


def _active_official(row, indicator):
    obs = _obs(row)
    name = str(row.get("indicador") or "").strip().upper()
    matches = name in acuracia.ALIASES if indicator == ESTOQUE else name == OTIF
    return (matches and _date(row.get("competencia")) and not row.get("_acuracia_previa")
            and obs.get("status_competencia") == "FECHADO" and _num(row.get("valor")) is not None
            and (indicator != ESTOQUE or obs.get("origem") == acuracia.ORIGEM))


def _snapshot_match(row, item):
    obs, summary = _obs(row), item.get("resumo")
    if not isinstance(summary, dict) or item.get("estado") != "FECHADO" or item.get("indicador") != OTIF:
        return False
    if item.get("competencia") != row.get("competencia"):
        return False
    if any(_num(item.get(k)) != _num(row.get(k)) for k in ("valor", "meta")):
        return False
    if any(item.get(k) != obs.get(k) or not obs.get(k) for k in ("periodo_inicio", "periodo_fim", "logic_version")):
        return False
    official_id = obs.get("snapshot_id")
    official_receipt = obs.get("receipt_token")
    if official_id and str(item.get("id")) != official_id:
        return False
    if official_receipt and summary.get("receipt_token") != official_receipt:
        return False
    parts = ("ontime_almox_pct", "infull_almox_pct", "otif_almox_pct", "almox_base_ontime_qtd", "almox_ontime_qtd",
             "projetos_infull_almox", "projetos_completos_almox")
    for key in parts:
        expected, actual = _num(obs.get(key)), _num(summary.get(key))
        if actual is None or (expected is not None and abs(expected - actual) > Decimal("0.000001")):
            return False
    return True


def _otif_snapshot(client, row):
    candidates = (client.table("almox_indicador_snapshots")
          .select("id,indicador,competencia,versao,valor,meta,periodo_inicio,periodo_fim,"
                  "logic_version,resumo,estado:detalhes->>status_competencia")
          .eq("indicador", OTIF).eq("competencia", row["competencia"]).order("versao", desc=True)
          .limit(30).execute().data or [])
    matching = [item for item in candidates if _snapshot_match(row, item)]
    if len(matching) != 1:
        raise ValueError("Não foi possível vincular um snapshot único ao fechamento oficial do OTIF.")
    match = matching[0]
    # Carrega apenas as seis seções necessárias e só após casar o recibo.
    projection = ",".join(f"{key}:detalhes->{key}" for key in _OTIF_TABS)
    rows = (client.table("almox_indicador_snapshots").select(projection).eq("id", match["id"])
            .limit(1).execute().data or [])
    if len(rows) != 1:
        raise ValueError("Não foi possível recuperar os detalhes da versão oficial do OTIF.")
    return match, rows[0]


def _stock_snapshot(client, row):
    month = row["competencia"][:7]
    results, confirmed = acuracia.carregar_acuracia_fechamento(client)
    snapshot, keys = results.get(month), confirmed.get(month)
    s2 = ([key for key in keys if isinstance(key, str) and key.split("|")[1:2] == ["S2"]]
          if isinstance(keys, list) else None)
    if not isinstance(snapshot, dict) or not acuracia._valida(month, snapshot, s2):
        raise ValueError("Não foi possível comprovar o fechamento de estoque com o registro confirmado do S2.")
    if abs(_num(snapshot["acuracia"]) - _num(row["valor"])) > Decimal("0.005001"):
        raise ValueError("O resultado oficial mudou. Atualize a página e escolha a competência novamente.")
    return snapshot, sorted(s2)


def _setta_sheet(book, name, title, period, headers, widths, rows):
    """Template SETTA idêntico ao Fechamento, em streaming nas abas grandes."""
    from openpyxl.cell import WriteOnlyCell
    from openpyxl.utils import get_column_letter

    ws = book.create_sheet(name)
    ws.freeze_panes = "B5"
    for i, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = width
    ws.row_dimensions[4].height = 34
    brand.banner(ws, title, len(headers), period, streaming=True)
    titles = [WriteOnlyCell(ws, value) for value in headers]
    for cell in titles:
        brand.apply(cell, "header", horizontal="center")
    ws.append(titles)
    last = 4
    for last, values in enumerate(rows, start=5):
        cells, height = [], 22
        for value, width in zip(values, widths):
            cell = WriteOnlyCell(ws, value)
            if cell.data_type == "f":
                cell.data_type = "s"
            numeric = type(value) in (int, float)
            multiline = isinstance(value, str) and len(value) > 40
            brand.apply(cell, "body", shade=brand.ZEBRA if last % 2 == 0 else brand.WHITE,
                        horizontal="right" if numeric else "left", multiline=multiline)
            if multiline:
                height = max(height, brand.row_height(value, width))
            cells.append(cell)
        if height > 22:
            ws.row_dimensions[last].height = height
        ws.append(cells)
    ws.auto_filter.ref = f"A4:{get_column_letter(len(headers))}{last}"


def _export(book):
    content = BytesIO()
    book.save(content)
    return content.getvalue()


def _base_workbook(title, period, metrics):
    from openpyxl.cell import WriteOnlyCell

    wb = Workbook(write_only=True)
    ws = wb.create_sheet("Resumo")
    ws.freeze_panes = "B5"
    for col, width in (("A", 50), ("B", 23), ("C", 78)):
        ws.column_dimensions[col].width = width
    brand.banner(ws, title, 3, period, streaming=True)
    labels = [WriteOnlyCell(ws, value) for value in ("Indicador / componente", "Valor", "Referência")]
    ws.row_dimensions[4].height = 34
    for cell in labels:
        brand.apply(cell, "header", horizontal="center")
    ws.append(labels)
    for i, (label, value, note, fmt) in enumerate(metrics, 5):
        cells = [WriteOnlyCell(ws, element) for element in (label, value, note)]
        if fmt:
            cells[1].number_format = fmt
        ws.row_dimensions[i].height = max(22, brand.row_height(note, 78))
        for j, cell in enumerate(cells):
            brand.apply(cell, "total" if i == 5 else "body", shade=brand.ZEBRA if i % 2 == 0 else brand.WHITE,
                        horizontal="right" if j == 1 else "left", multiline=(j == 2))
        ws.append(cells)
    return wb


def _trace(wb, period, pairs):
    _setta_sheet(wb, "Rastreabilidade", "Rastreabilidade", period, ("Evidência", "Registro"),
                 (48, 105), [(label, val) for label, val in pairs if val is not None])


def _safe_value(value):
    return value if value is None or isinstance(value, (str, bool, int, float)) else None


def _otif_excel(row, snapshot, details):
    obs, summary = _obs(row), snapshot["resumo"]
    period = "Competência " + row["competencia"][:7] + " | FECHADO"
    p, q, n = "0.00%", '#,##0.00', '#,##0'
    wb = _base_workbook("Auditoria · OTIF Almoxarifado", period, [
        ("OTIF Almoxarifado", _pct(row["valor"]), "Indicador oficial fechado. On Time × In Full.", p),
        ("Meta", _pct(row.get("meta")), "Referência registrada para a competência.", p),
        ("On Time Almoxarifado", _pct(summary["ontime_almox_pct"]), "Quantidade atendida no prazo / quantidade elegível.", p),
        ("In Full Almoxarifado", _pct(summary["infull_almox_pct"]), "Projetos completos / projetos elegíveis.", p),
        ("Quantidade elegível · On Time", _number(summary["almox_base_ontime_qtd"]), None, q),
        ("Quantidade atendida no prazo", _number(summary["almox_ontime_qtd"]), None, q),
        ("Projetos elegíveis · In Full", _number(summary["projetos_infull_almox"]), None, n),
        ("Projetos completos", _number(summary["projetos_completos_almox"]), None, n),
    ])
    absent = []
    for key, (name, fields) in _OTIF_TABS.items():
        records = details.get(key)
        records = [r for r in records if isinstance(r, dict)] if isinstance(records, list) else []
        available = set().union(*(record.keys() for record in records)) if records else set()
        cols = tuple(field for field in fields if field in available)
        if not cols:
            absent.append(name)
            continue
        widths = tuple(23 if len(col) < 20 else min(len(col) + 6, 45) for col in cols)
        _setta_sheet(wb, name, name + " · OTIF", period, cols, widths,
                     ([_safe_value(record.get(col)) for col in cols] for record in records))
    evidence = summary.get("fechamento_evidencia")
    evidence = evidence if isinstance(evidence, dict) else {}
    _trace(wb, period, [
        ("Fonte", "Snapshot oficial OTIF registrado na Gestão Operacional SETTA"),
        ("Versão do snapshot", snapshot.get("versao")),
        ("Período", snapshot["periodo_inicio"] + " a " + snapshot["periodo_fim"]),
        ("Versão da lógica", snapshot["logic_version"]),
        ("Recibo do fechamento", obs.get("receipt_token")),
        ("Versão do Relatório Geral", evidence.get("relatorio_geral")),
        ("Versão FOR022", evidence.get("for022")),
        ("Versão do Cadastro", evidence.get("cadastros")),
        ("Snapshot MRP", evidence.get("mrp_snapshot")),
        ("Eventos considerados", evidence.get("evento_count")),
        ("SHA-256 dos eventos", evidence.get("evento_sha256")),
        ("Detalhes não disponíveis neste snapshot", ", ".join(absent) or None),
    ])
    return _export(wb)


def _stock_excel(row, snapshot, keys):
    tes = Counter(key.split("|")[2] for key in keys)
    obs = _obs(row)
    period = "Competência " + row["competencia"][:7] + " | FECHADO"
    p, n = "0.00%", '#,##0'
    wb = _base_workbook("Auditoria · Acurácia de Estoque S2", period, [
        ("Acurácia de estoque S2", _pct(snapshot["acuracia"]), "Indicador oficial fechado. Itens sem ajuste / itens conferidos.", p),
        ("Meta", _pct(row.get("meta")), "Referência registrada para a competência.", p),
        ("Códigos com saldo positivo", snapshot["itens_conferidos"], "Analítico: saldo consolidado por código no S2.", n),
        ("Movimentos de ajuste", snapshot["ajustes_confirmados"], "Chaves do Kardex S2 confirmadas no Fechamento Mensal.", n),
        ("Itens sem ajuste no cálculo", snapshot["itens_sem_ajuste"], "Base do S2 menos a quantidade de movimentos confirmados.", n),
    ])
    if tes:
        _setta_sheet(wb, "Ajustes por TES", "Ajustes confirmados por TES", period, ("TES", "Movimentos confirmados"),
                     (32, 36), sorted(tes.items()))
    if keys:
        _setta_sheet(wb, "Movimentos confirmados", "Movimentos confirmados · Kardex S2", period,
                     ("Data", "Armazém", "TES", "Código", "Documento"), (22, 18, 15, 22, 30),
                     (key.split("|") for key in keys))
    _trace(wb, period, [
        ("Fonte", "Fechamento Mensal SETTA · Acurácia de Estoque"),
        ("Limite da evidência", "A fotografia detalhada por código do Analítico não é armazenada neste registro do indicador."),
        ("Movimentos confirmados", "Nenhum movimento no registro da competência." if not keys else None),
        ("Armazém", snapshot.get("armazem")),
        ("Período", " a ".join(x for x in (obs.get("periodo_inicio"), obs.get("periodo_fim")) if x) or None),
        ("SHA-256 dos ajustes confirmados", snapshot.get("ajustes_sha256")),
    ])
    return _export(wb)


def audit_excel(client, indicator, row):
    if indicator not in (OTIF, ESTOQUE) or not _active_official(row, indicator):
        raise ValueError("Selecione uma competência oficial fechada.")
    if indicator == OTIF:
        snapshot, details = _otif_snapshot(client, row)
        return _otif_excel(row, snapshot, details)
    snapshot, keys = _stock_snapshot(client, row)
    return _stock_excel(row, snapshot, keys)


def render_audit(indicator, rows):
    slug = "otif" if indicator == OTIF else "acuracia"
    options = {r["competencia"]: r for r in rows if _active_official(r, indicator)}
    with st.expander("Auditoria oficial · Excel", expanded=False):
        if not options:
            st.caption("Sem competência oficial fechada disponível para exportar.")
            return
        chosen = st.selectbox("Competência fechada", sorted(options, reverse=True),
                              format_func=lambda value: value[5:7] + "/" + value[:4],
                              key=f"setta_auditoria_mes_{slug}")
        row = options[chosen]
        fingerprint = json.dumps(row, sort_keys=True, default=str)
        cache_key = f"setta_auditoria_pronta_{slug}"
        if st.button("Preparar auditoria Excel", key=f"setta_auditoria_gerar_{slug}"):
            st.session_state.pop(cache_key, None)
            from supabase_client import get_client

            try:
                with st.spinner("Conferindo o registro oficial..."):
                    st.session_state[cache_key] = (fingerprint, audit_excel(get_client(), indicator, row))
            except ValueError as exc:
                st.warning(str(exc))
            except Exception:
                st.error("Não foi possível gerar a auditoria do fechamento.")
        cached = st.session_state.get(cache_key)
        if cached and cached[0] == fingerprint:
            st.download_button("Baixar auditoria Excel", cached[1],
                               file_name=f"auditoria_setta_{slug}_{chosen[:7]}.xlsx",
                               mime=XLSX_MIME, key=f"setta_auditoria_baixar_{slug}", on_click="ignore")
