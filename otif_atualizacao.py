"""Recálculo da parcial do OTIF quando a Central publica o MRP coerente."""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime
from threading import Lock
from uuid import NAMESPACE_URL, uuid5

_LOG = logging.getLogger(__name__)
_LOCK = Lock()
INDICADOR = "ENTREGAS NO PRAZO"
CHAVES = ("relatorio_geral", "for022", "cadastros")


def _timestamp(value):
    try:
        t = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return t if t.tzinfo else None
    except ValueError:
        return None


def _version(value):
    try:
        v = int(str(value).lower().removeprefix("v"))
        return v if v > 0 else None
    except ValueError:
        return None


def _metadata(row):
    value = (row or {}).get("observacao") or {}
    try:
        value = json.loads(value) if isinstance(value, str) else value
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def comprovante(state, logic_version):
    sources = state.get("sources") or {}
    derived = state.get("derived") or {}
    mrp = derived.get("relatorio_mrp") or {}
    tratado = derived.get("relatorio_geral_tratado") or {}
    mrp_refs = mrp.get("source_versions") or {}
    tratado_refs = tratado.get("source_versions") or {}
    mrp_at = _timestamp(mrp.get("processed_at"))
    tratado_at = _timestamp(tratado.get("processed_at"))
    if not (
        state.get("ready") and mrp.get("available") and tratado.get("available")
        and mrp_at and tratado_at and mrp_at >= tratado_at
        and _timestamp(mrp_refs.get("relatorio_geral_tratado")) == tratado_at
    ):
        return None
    versions = {key: _version((sources.get(key) or {}).get("version")) for key in CHAVES}
    if any(not version or _version(tratado_refs.get(key)) != version for key, version in versions.items()):
        return None
    if _version(mrp_refs.get("cadastros")) != versions["cadastros"]:
        return None
    for key in CHAVES:
        source = sources[key]
        if not source.get("available") or source.get("normalization_pending"):
            return None
    return {
        "versoes_fontes": versions,
        "mrp_publicado_em": mrp_at.isoformat(),
        "relatorio_geral_tratado_em": tratado_at.isoformat(),
        "regra": logic_version,
    }


def _token(receipt):
    return hashlib.sha256(json.dumps(receipt, sort_keys=True).encode()).hexdigest()


def atualizar_parcial(hoje, competencia, *, ler_status, baixar, calcular,
                      ler_registro, salvar, regra):
    if hoje.day == 1:
        return {"estado": "sem_dia"}
    if not _LOCK.acquire(blocking=False):
        return {"estado": "em_andamento"}
    try:
        atual = ler_registro(competencia)
        obs = _metadata(atual)
        if str(obs.get("status_competencia", "")).upper() == "FECHADO":
            return {"estado": "fechado"}
        state = ler_status()
        receipt = comprovante(state, regra)
        if not receipt:
            return {"estado": "aguardando_mrp"}
        token = _token(receipt)
        audit = {**receipt, "token": token}
        if (obs.get("central_otif") or {}).get("token") == token:
            return {"estado": "confirmado", "recibo": receipt}
        bundle = baixar(state)
        resultado = calcular(
            bundle["relatorio"], bundle["for022"], bundle["cadastro"], bundle["mrp"], hoje, hoje
        )
        if resultado["competencia"] != competencia or resultado["status_competencia"] != "PARCIAL":
            raise ValueError("Apuração automática fora do mês em aberto.")
        # A API baixa a versão vigente; revalide sem cache antes de qualquer gravação.
        if comprovante(ler_status(), regra) != receipt:
            return {"estado": "aguardando_mrp"}
        resultado["central_otif"] = audit
        if not salvar(resultado, atual):
            return {"estado": "alteracao_concorrente"}
        return {"estado": "aplicado", "recibo": receipt, "valor": resultado["otif_almox_pct"]}
    except Exception as exc:
        _LOG.warning("Apuração OTIF preservou o último resultado (%s).", type(exc).__name__)
        return {"estado": "falha"}
    finally:
        _LOCK.release()


def ler_registro(client, competencia):
    rows = (
        client.table("almox_indicadores").select("id,observacao,atualizado_em")
        .eq("indicador", INDICADOR).eq("competencia", competencia).limit(2).execute().data or []
    )
    if len(rows) > 1:
        raise ValueError("Competência OTIF ambígua.")
    return rows[0] if rows else None


def gravar_parcial(client, payload, esperado):
    if str(_metadata(payload).get("status_competencia", "")).upper() != "PARCIAL":
        return False
    tabela = client.table("almox_indicadores")
    if esperado:
        if str(_metadata(esperado).get("status_competencia", "")).upper() == "FECHADO":
            return False
        if not esperado.get("atualizado_em"):
            return False
        resultado = tabela.update(payload).eq("id", esperado["id"]).eq(
            "atualizado_em", esperado["atualizado_em"]
        ).execute()
    else:
        if ler_registro(client, payload["competencia"]):
            return False
        # ID estável protege a primeira inserção entre instâncias. Sem upsert.
        chave = uuid5(NAMESPACE_URL, f"setta/otif/{payload['competencia']}")
        resultado = tabela.insert({**payload, "id": str(chave)}).execute()
    return bool(resultado.data)
