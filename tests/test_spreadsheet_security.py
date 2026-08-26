from __future__ import annotations

import csv
from pathlib import Path
import tempfile
import unittest

from openpyxl import load_workbook
import pandas as pd

from survey_ginf.io_utils import write_normalized_xlsx, write_safe_csv
from survey_ginf.lineage import write_lineage


PAYLOADS = (
    '=HYPERLINK("https://example.invalid","abrir")',
    "=cmd|' /C calc'!A0",
    "  =cmd|' /C calc'!A0",
    "\t+SUM(1,1)",
    " -2+3",
    "  @SUM(1,1)",
)


class SpreadsheetInjectionTests(unittest.TestCase):
    def test_all_derived_xlsx_sheets_write_payloads_as_literal_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "seguro.xlsx"
            frame = pd.DataFrame({"=ENCABEZADO_PELIGROSO": PAYLOADS})
            write_normalized_xlsx(
                frame,
                output,
                audit=frame,
                original=frame,
                metadata={payload: payload for payload in PAYLOADS},
            )

            workbook = load_workbook(output, data_only=False)
            for sheet_name in ("datos_estandar", "datos_originales", "auditoria", "metadatos"):
                sheet = workbook[sheet_name]
                for row in sheet.iter_rows(min_row=1):
                    for cell in row:
                        if cell.value is not None:
                            self.assertNotEqual(
                                cell.data_type,
                                "f",
                                f"{sheet_name}!{cell.coordinate} fue interpretada como formula",
                            )

    def test_safe_csv_neutralizes_formula_and_dde_prefixes_after_whitespace(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "seguro.csv"
            write_safe_csv(pd.DataFrame({"valor": PAYLOADS}), output, index=False, encoding="utf-8-sig")

            with output.open(encoding="utf-8-sig", newline="") as handle:
                values = [row["valor"] for row in csv.DictReader(handle)]
            self.assertEqual(values, ["'" + payload for payload in PAYLOADS])

    def test_native_numbers_are_not_converted_to_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "numeros.xlsx"
            write_normalized_xlsx(pd.DataFrame({"numero": [-75.5, 6.25]}), output)
            sheet = load_workbook(output, data_only=False)["datos_estandar"]
            self.assertEqual(sheet["A2"].data_type, "n")
            self.assertEqual(sheet["A3"].data_type, "n")

    def test_derived_csv_writers_use_the_central_safe_serializer(self):
        modules = (
            "inventory.py", "preflight.py", "portfolio.py", "lineage.py",
            "batch.py", "spatial_export.py", "review.py", "review_control.py",
        )
        package = Path(__file__).resolve().parents[1] / "survey_ginf"
        for module in modules:
            source = (package / module).read_text(encoding="utf-8")
            self.assertNotIn(".to_csv(", source, f"{module} omite write_safe_csv")

        with tempfile.TemporaryDirectory() as tmp:
            csv_path, _ = write_lineage(
                pd.DataFrame({"fuente": ["  =cmd|' /C calc'!A0"]}),
                Path(tmp) / "linaje",
            )
            with csv_path.open(encoding="utf-8-sig", newline="") as handle:
                self.assertEqual(next(csv.DictReader(handle))["fuente"], "'  =cmd|' /C calc'!A0")


if __name__ == "__main__":
    unittest.main()
