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
