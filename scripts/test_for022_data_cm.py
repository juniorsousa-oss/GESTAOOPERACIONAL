import sys
from pathlib import Path
from unittest import TestCase

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from indicadores_entregas_v2 import _for022_data_cm


def pack(rows, title="Datas esperadas"):
    return {"format": "SETTA_SOURCE_V1", "sheets": [
        {"name": "Prazos", "rows": [["OP", "MONTAGEM_FIM"], ["errada", "20/12/2026"]]},
        {"name": title, "rows": rows},
    ]}


class TestFor022DataCM(TestCase):
    def test_sheet_and_header_not_physical_column(self):
        source = pack([["Separação", "Montagem Final", "OP"], ["10/12/2026", "18/12/2026", "26000001001"]])
        self.assertEqual(_for022_data_cm(source).values.tolist(), [["26000001001", "18/12/2026"]])

    def test_never_use_separacao_or_inicio_instead_of_montagem_fim(self):
        with self.assertRaisesRegex(ValueError, "Montagem Final"):
            _for022_data_cm(pack([["OP", "Separação", "MONTAGEM_INICIO"], ["1", "10/12/2026", "18/12/2026"]]))

    def test_reject_duplicate_candidates(self):
        with self.assertRaisesRegex(ValueError, "duplicados"):
            _for022_data_cm(pack([["OP", "MONTAGEM_FIM", "Montagem Final"]]))

    def test_reject_only_valid_header_in_other_sheet(self):
        with self.assertRaisesRegex(ValueError, "Datas esperadas"):
            _for022_data_cm(pack([["OP", "MONTAGEM_FIM"]], title="outro"))
