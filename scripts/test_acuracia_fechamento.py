"""Contrato de integração: fonte única, período e evidência."""
import hashlib
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from indicadores_acuracia import integrar_acuracia_fechamento

k = "2026-11-26|S2|520|00000001|DOC"
old = {"competencia": "2026-10-31", "indicador": "ACURÁCIA DE ESTOQUE", "valor": 97.16}
nov = {"competencia": "2026-11-30", "indicador": "ACURACIDADE DE ESTOQUE", "valor": 62, "meta": 97}
otif = {"competencia": "2026-11-30", "indicador": "ENTREGAS NO PRAZO", "valor": 43.39}
snapshot = {"status": "FECHADO", "armazem": "S2", "itens_conferidos": 100,
            "ajustes_confirmados": 1, "itens_sem_ajuste": 99, "acuracia": 99,
            "ajustes_sha256": hashlib.sha256(k.encode()).hexdigest(), "base_s2_validada": True}
reg = {"2026-11": [k, "2026-11-24|EP|520|00000002|EP-DOC"]}
rows = [old, nov, otif]
assert integrar_acuracia_fechamento(rows, {}, {}) == [otif, old]
assert integrar_acuracia_fechamento(rows, {"2026-11": snapshot}, {}) == [otif, old]
assert integrar_acuracia_fechamento(rows, {"2026-11": snapshot}, {"2026-11": [k.replace("DOC", "DO2")]}) == [otif, old]
assert integrar_acuracia_fechamento(rows, {"2026-11": {**snapshot, "acuracia": 98}}, reg) == [otif, old]
result = integrar_acuracia_fechamento(rows, {"2026-11": snapshot}, reg)
assert len(result) == 3 and nov not in result and old in result and otif in result
one = result[1]
assert one["id"] == "fechamento_acuracia_2026-11"
assert one["valor"] == 99 and one["meta"] == 97 and one["competencia"] == "2026-11-30"
print("ACURACIA_FECHAMENTO_OK")

from datetime import date
import json
from indicadores_acuracia import auditar_fechamentos, detalhes_previa, linhas_previa_acuracia
from indicadores_dashboard import _kpis

october = {
    **old, "observacao": json.dumps({
        "origem": "fechamento_mensal_setta", "status_competencia": "FECHADO", "armazem": "S2",
        "materiais_s2_com_saldo": 4362, "ajustes_confirmados": 124, "itens_sem_ajuste": 4238,
        "periodo_fim": "2026-10-31",
    }),
}
preview = {
    "armazem": "S2", "criterio": "kardex_subgrupo_ajuste_de_estoque",
    "codigos_saldo_positivo": 4356, "movimentos_ajuste": 77, "data_corte": "2026-11-26",
    "tes": {"520": 13, "020": 64}, "abertura_analitico": "2026-10-31",
    "fonte": "Fechamento Mensal SETTA",
}
[partial] = linhas_previa_acuracia([october], {"2026-11": preview}, now=date(2026, 11, 30))
assert partial["valor"] == 98.23 and partial["meta"] == 97
assert detalhes_previa(partial) == {
    "Kardex até": "26/11/2026", "Analítico de abertura": "31/10/2026",
    "Códigos com saldo positivo": 4356, "Movimentos de ajuste na prévia": 77,
    "Movimentos por TES": [{"TES": "020", "Movimentos": 64}, {"TES": "520", "Movimentos": 13}],
    "Fonte": "Fechamento Mensal SETTA",
}
assert "97,00%" in _kpis([partial]) and "+1,23 p.p." in _kpis([partial])
assert "Meta mensal" in _kpis([partial]) and "Parcial" in _kpis([partial])
assert "S2" not in _kpis([partial]) and "Armazém" not in detalhes_previa(partial)
assert detalhes_previa(october) is None
[closed] = auditar_fechamentos([october, partial, {"observacao": "Histórico inicial"}])
assert closed["Itens conferidos"] == 4362 and closed["Ajustes confirmados"] == 124
assert closed["Itens sem ajuste"] == 4238 and closed["Acurácia (%)"] == 97.16
[no_meta] = auditar_fechamentos([{**old, "observacao": {
    "origem": "fechamento_mensal_setta", "status_competencia": "FECHADO",
}}])
assert no_meta["Itens conferidos"] is None and no_meta["Ajustes confirmados"] is None
no_detail = {**partial, "fonte": None, "tes": None, "abertura_analitico": "inválida"}
assert detalhes_previa(no_detail)["Movimentos por TES"] == []
assert detalhes_previa(no_detail)["Fonte"] is None
assert detalhes_previa(no_detail)["Analítico de abertura"] is None
assert linhas_previa_acuracia([one], {"2026-11": preview}, now=date(2026, 11, 30)) == []
assert integrar_acuracia_fechamento([october], {}, {}) == [october]
print("ACURACIA_DETALHES_UI_OK")
