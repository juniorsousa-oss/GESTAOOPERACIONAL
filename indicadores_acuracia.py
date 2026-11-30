"""Leitura única da acurácia S2 fechada no Fechamento Mensal SETTA."""
from __future__ import annotations

import hashlib
import json
from calendar import monthrange
from datetime import date, datetime
from zoneinfo import ZoneInfo

import streamlit as st

INDICADOR = "ACURÁCIA DE ESTOQUE"
ALIASES = {INDICADOR, "ACURACIDADE DE ESTOQUE", "ACURÁCIDADE DE ESTOQUE", "ACURACIA DE ESTOQUE"}
ACURACIA_KEY = "fm_acuracia_estoque_v1"
AJUSTES_KEY = "fm_kardex_ajustes_confirmados_v1"
PREVIA_KEY = "fm_acuracia_estoque_previa_v1"
INICIO = "2026-11"  # Preserva o histórico anterior à integração.
ORIGEM = "fechamento_mensal_setta"


def _mes(value):
    if not isinstance(value, str):
        return ""
    try:
        return date.fromisoformat(value[:7] + "-01").isoformat()[:7]
    except ValueError:
        return ""


def _month_payload(value):
    months = value.get("meses") if isinstance(value, dict) else None
    return months if isinstance(months, dict) else {}


def _meta_mensal(data_ref: date) -> float:
    # Referência vigente: AGO/2026 = 95,50%; +0,50 p.p. por mês.
    meses = (data_ref.year - 2026) * 12 + data_ref.month - 8
    return round(95.50 + meses * 0.50, 2)


def carregar_acuracia_fechamento(client, *, incluir_previas=False):
    keys = [ACURACIA_KEY, AJUSTES_KEY]
    if incluir_previas:
        keys.append(PREVIA_KEY)
    rows = (client.table("fm_configuracoes").select("chave,valor")
            .in_("chave", keys).execute().data or [])
    configs = {r["chave"]: _month_payload(r.get("valor")) for r in rows}
    official = configs.get(ACURACIA_KEY, {}), configs.get(AJUSTES_KEY, {})
    return (*official, configs.get(PREVIA_KEY, {})) if incluir_previas else official


def linhas_previa_acuracia(rows, previews, *, now=None):
    """Projeção exclusivamente visual; não vai para o lançamento oficial nem exportação."""
    closed = {_mes(row.get("competencia")) for row in rows if row.get("valor") is not None}
    as_of = now if now is not None else datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    result = []
    for month, item in (previews or {}).items():
        if not isinstance(month, str) or _mes(month) != month or month < INICIO or month in closed:
            continue
        if not isinstance(item, dict) or item.get("armazem") != "S2" or (
            item.get("criterio") != "kardex_subgrupo_ajuste_de_estoque"
        ):
            continue
        total = item.get("codigos_saldo_positivo")
        count = item.get("movimentos_ajuste")
        if type(total) is not int or type(count) is not int or not 0 <= count <= total or not total:
            continue
        try:
            cutoff = date.fromisoformat(item["data_corte"])
        except (KeyError, TypeError, ValueError):
            continue
        if cutoff.isoformat()[:7] != month or cutoff > as_of:
            continue
        result.append({
            "competencia": cutoff.isoformat(),
            "valor": round((total-count)/total * 100, 2),
            "meta": None,
            "observacao": {"status_competencia": "PARCIAL", "armazem": "S2"},
            "_acuracia_previa": True,
            "codigos_saldo_positivo": total,
            "movimentos_ajuste": count,
        })
    return result


def _valida(competencia, snapshot, ajustes):
    if snapshot.get("status") != "FECHADO" or snapshot.get("armazem") != "S2":
        return False
    if not isinstance(ajustes, list) or any(
        not isinstance(key, str) or len(key.split("|")) != 5 or
        not key.startswith(competencia + "-") or key.split("|")[1] != "S2"
        for key in ajustes
    ) or len(ajustes) != len(set(ajustes)):
        return False
    total = snapshot.get("itens_conferidos")
    count = snapshot.get("ajustes_confirmados")
    if (type(total) is not int or type(count) is not int or total <= 0
            or not 0 <= count <= total or count != len(ajustes)
            or snapshot.get("itens_sem_ajuste") != total - count):
        return False
    if competencia >= INICIO:
        digest = hashlib.sha256("\n".join(sorted(ajustes)).encode("utf-8")).hexdigest()
        if snapshot.get("ajustes_sha256") != digest or snapshot.get("base_s2_validada") is not True:
            return False
    value = snapshot.get("acuracia")
    return type(value) in (int, float) and abs(value - (total - count) / total * 100) <= 0.000001


def integrar_acuracia_fechamento(indicadores, snapshots, confirmacoes):
    """Um resultado oficial por mês; nenhuma atualização nas tabelas da Gestão."""
    resultado, antigos = [], {}
    for row in indicadores:
        if str(row.get("indicador") or "").strip().upper() not in ALIASES:
            resultado.append(row)
            continue
        competencia = _mes(row.get("competencia"))
        if competencia:
            antigos.setdefault(competencia, []).append(row)
    for mes, saved in snapshots.items():
        if _mes(mes) != mes or mes < INICIO:
            continue
        registered = confirmacoes.get(mes)
        s2 = ([k for k in registered if isinstance(k, str) and k.split("|")[1:2] == ["S2"]]
              if isinstance(registered, list) else None)
        if not isinstance(saved, dict) or not _valida(mes, saved, s2):
            continue
        inicio = date.fromisoformat(mes + "-01")
        fim = inicio.replace(day=monthrange(inicio.year, inicio.month)[1])
        prev = antigos.get(mes, [])
        configured_meta = next((r["meta"] for r in prev if r.get("meta") is not None), None)
        resultado.append({
            "id": "fechamento_acuracia_" + mes,
            "competencia": fim.isoformat(),
            "categoria": "OPERACIONAL",
            "indicador": INDICADOR,
            "valor": round(saved["acuracia"], 2),
            "meta": configured_meta if configured_meta is not None else _meta_mensal(inicio),
            "unidade": "%",
            "observacao": json.dumps({
                "origem": ORIGEM,
                "status_competencia": "FECHADO",
                "periodo_inicio": inicio.isoformat(),
                "periodo_fim": fim.isoformat(),
                "armazem": "S2",
                "itens_conferidos": saved["itens_conferidos"],
                "ajustes_confirmados": saved["ajustes_confirmados"],
                "itens_sem_ajuste": saved["itens_sem_ajuste"],
            }, ensure_ascii=False),
        })
    for mes, rows in antigos.items():
        if mes < INICIO:
            resultado.extend(rows)
    return sorted(resultado, key=lambda r: str(r.get("competencia") or ""), reverse=True)


def render_alimentacao_acuracia(indicadores):
    with st.expander("ORIGEM E CONFERÊNCIA · ACURÁCIA DE ESTOQUE", expanded=False):
        st.caption("Fonte: Fechamento Mensal SETTA. Só entram os ajustes físicos confirmados no Kardex S2 e o indicador gravado no fechamento.")
        st.link_button("ABRIR FECHAMENTO MENSAL", "https://fechamentomensalsetta.streamlit.app/")
        oficiais, meses_oficiais = [], set()
        for row in indicadores or []:
            try:
                info = json.loads(row.get("observacao") or "{}")
            except (ValueError, TypeError):
                continue
            if not isinstance(info, dict) or info.get("origem") != ORIGEM or "itens_conferidos" not in info:
                continue
            meses_oficiais.add(_mes(row["competencia"]))
            oficiais.append({
                "Competência": datetime.fromisoformat(row["competencia"]).strftime("%m/%Y"),
                "Itens conferidos": info["itens_conferidos"],
                "Ajustes confirmados": info["ajustes_confirmados"],
                "Acurácia (%)": row["valor"],
            })
        if oficiais:
            st.dataframe(oficiais, hide_index=True, use_container_width=True)
        current = datetime.now(ZoneInfo("America/Sao_Paulo")).strftime("%Y-%m")
        if current not in meses_oficiais:
            st.info(f"{current[5:]}/{current[:4]} ainda sem acurácia confirmada no Fechamento Mensal.")
