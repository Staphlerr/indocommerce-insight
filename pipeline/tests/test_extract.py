from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import pandas as pd

from pipeline.extract import ExtractionError, RAW_COLUMNS, extract_workbooks
from .helpers import example_row, write_workbook


class ExtractTests(TestCase):
    def test_maps_all_17_columns_across_two_files(self):
        self.assertEqual(len(RAW_COLUMNS), 17)
        with TemporaryDirectory() as folder:
            root = Path(folder)
            write_workbook(root / "jan.xlsx", [example_row(), example_row(product_category="Decor")])
            write_workbook(root / "feb.xlsx", [example_row(order_id="B")])
            result = extract_workbooks(root)
        self.assertEqual(result.files_processed, 2)
        self.assertEqual(len(result.rows), 3)
        self.assertEqual(set(result.rows[0].values), set(RAW_COLUMNS.values()))
        self.assertEqual([(row.source_file, row.source_row) for row in result.rows], [("feb.xlsx", 2), ("jan.xlsx", 2), ("jan.xlsx", 3)])
        self.assertEqual(result.repeated_order_ids, 1)

    def test_missing_required_column_fails(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            row = example_row()
            del row["Total Pembayaran"]
            write_workbook(root / "bad.xlsx", [row])
            with self.assertRaisesRegex(ExtractionError, "missing required columns"):
                extract_workbooks(root)

    def test_empty_workbook_has_no_source_rows(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            pd.DataFrame(columns=example_row().keys()).to_excel(root / "empty.xlsx", index=False)
            with self.assertRaisesRegex(ExtractionError, "No source rows"):
                extract_workbooks(root)

    def test_two_nonempty_sheets_fail_source_identity(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            with pd.ExcelWriter(root / "two.xlsx") as writer:
                pd.DataFrame([example_row()]).to_excel(writer, sheet_name="first", index=False)
                pd.DataFrame([example_row(order_id="B")]).to_excel(writer, sheet_name="second", index=False)
            with self.assertRaisesRegex(ExtractionError, "multiple nonempty worksheets"):
                extract_workbooks(root)
