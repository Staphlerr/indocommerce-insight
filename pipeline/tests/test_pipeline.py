import csv
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from pipeline.run_etl import CSV_COLUMNS, publish_csvs, run_pipeline
from .helpers import example_row, write_workbook


class PipelineTests(TestCase):
    def test_two_runs_are_identical_and_keep_item_rows(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            raw = root / "raw"
            raw.mkdir()
            write_workbook(raw / "jan.xlsx", [
                example_row(),
                example_row(product_category="Decor", Jumlah=2),
                example_row(order_id="B", product_category="Kitchen", **{"Total Pembayaran": "7.5"}),
            ])
            write_workbook(raw / "feb.xlsx", [example_row(order_id="C", **{"Total Pembayaran": 45200})])
            output, reports, logs = (root / name for name in ("processed", "reports", "logs"))
            first = run_pipeline(raw, output, reports, logs)
            self.assertEqual(first["status"], "WARNING")
            self.assertEqual(first["output_counts"], {"categories": 2, "orders": 3, "order_items": 4})
            self.assertTrue(all(first["checks"].values()))
            files_first = {name: (output / f"{name}.csv").read_bytes() for name in ("categories", "orders", "order_items")}
            second = run_pipeline(raw, output, reports, logs)
            self.assertEqual(second["status"], "WARNING")
            self.assertEqual(files_first, {name: (output / f"{name}.csv").read_bytes() for name in files_first})
            with (output / "orders.csv").open(newline="", encoding="utf-8") as stream:
                orders = {row["order_id"]: row for row in csv.DictReader(stream)}
            self.assertEqual(orders["A"]["total_payment"], "45200.00")
            self.assertEqual(orders["B"]["total_payment"], "")
            self.assertEqual(orders["A"]["province"], "JAWA BARAT")
            with (output / "order_items.csv").open(newline="", encoding="utf-8") as stream:
                items = list(csv.DictReader(stream))
            a_items = [row for row in items if row["order_id"] == "A"]
            self.assertEqual([row["source_row"] for row in a_items], ["2", "3"])
            self.assertTrue(all(row["weight_grams"] == "" for row in a_items))

    def test_conflicting_order_is_quarantined(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            raw = root / "raw"
            raw.mkdir()
            write_workbook(raw / "jan.xlsx", [example_row(), example_row(**{"Total Pembayaran": "96.445"})])
            result = run_pipeline(raw, root / "processed", root / "reports", root / "logs")
            self.assertEqual(result["output_counts"]["orders"], 0)
            self.assertEqual(result["output_counts"]["order_items"], 0)
            self.assertEqual(result["rejected_item_rows"], 2)
            self.assertIn("order_conflict", result["issue_counts"])

    def test_failed_input_keeps_previous_outputs(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            raw = root / "raw"
            raw.mkdir()
            write_workbook(raw / "jan.xlsx", [example_row()])
            output, reports, logs = (root / name for name in ("processed", "reports", "logs"))
            self.assertNotEqual(run_pipeline(raw, output, reports, logs)["status"], "FAILED")
            previous = (output / "orders.csv").read_bytes()
            bad = example_row()
            del bad["Total Pembayaran"]
            write_workbook(raw / "jan.xlsx", [bad])
            self.assertEqual(run_pipeline(raw, output, reports, logs)["status"], "FAILED")
            self.assertEqual((output / "orders.csv").read_bytes(), previous)

    def test_empty_input_and_validate_only(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            raw = root / "raw"
            raw.mkdir()
            output, reports, logs = (root / name for name in ("processed", "reports", "logs"))
            self.assertEqual(run_pipeline(raw, output, reports, logs)["status"], "FAILED")
            self.assertFalse(output.exists())
            write_workbook(raw / "jan.xlsx", [example_row()])
            self.assertNotEqual(run_pipeline(raw, output, reports, logs, validate_only=True)["status"], "FAILED")
            self.assertFalse(output.exists())

    def test_publish_rollback_restores_previous_csvs(self):
        with TemporaryDirectory() as folder:
            output = Path(folder) / "processed"
            output.mkdir()
            names = ("categories", "orders", "order_items")
            for name in names:
                (output / f"{name}.csv").write_text(f"old {name}", encoding="utf-8")
            datasets = {name: [{column: None for column in CSV_COLUMNS[name]}] for name in names}
            replace = os.replace

            def fail_orders(source, destination):
                if Path(destination).name == "orders.csv" and Path(source).suffix == ".csv":
                    raise OSError("simulated publish failure")
                return replace(source, destination)

            with patch("pipeline.run_etl.os.replace", side_effect=fail_orders):
                with self.assertRaisesRegex(OSError, "simulated publish failure"):
                    publish_csvs(output, datasets)
            for name in names:
                self.assertEqual((output / f"{name}.csv").read_text(encoding="utf-8"), f"old {name}")
