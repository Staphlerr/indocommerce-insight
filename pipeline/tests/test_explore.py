from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import pandas as pd

from pipeline.explore_dataset import build_report


class ProfileTests(TestCase):
    def test_empty_folder(self):
        with TemporaryDirectory() as folder:
            report = build_report(Path(folder))
        self.assertIn("Excel files found: **0**", report)
        self.assertIn("No `.xlsx` files were found", report)

    def test_multiple_files_and_repeated_order_ids(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            pd.DataFrame({"order_id": ["A", "A"], "Waktu Pesanan Dibuat": ["2025-01-01", "2025-01-01"], "Metode Pembayaran": ["COD", "COD"], "Total Pembayaran": ["Rp 1.000", "Rp 2.000"]}).to_excel(root / "jan.xlsx", index=False)
            pd.DataFrame({"order_id": ["B"], "Provinsi": ["Bali"], "Total Pembayaran": [5000]}).to_excel(root / "feb.xlsx", index=False)
            report = build_report(root)
        self.assertIn("Excel files found: **2**", report)
        self.assertIn("Records read: **3**", report)
        self.assertIn("**1 distinct IDs**, **2 rows**", report)
        self.assertIn("currency symbols", report)
        self.assertIn("Provinsi", report)
