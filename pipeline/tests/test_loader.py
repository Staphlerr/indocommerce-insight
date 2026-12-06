from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import MagicMock, patch

from pipeline.load_cockroachdb import run_loader
from pipeline.run_etl import run_pipeline
from .helpers import example_row, write_workbook


class LoaderTests(TestCase):
    def test_dry_run_validates_files_without_connecting(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            raw = root / "raw"
            raw.mkdir()
            write_workbook(raw / "jan.xlsx", [example_row()])
            run_pipeline(raw, root / "processed", root / "reports", root / "logs")
            connector = MagicMock(side_effect=AssertionError("must not connect"))
            result = run_loader(root / "processed", execute=False, connect=connector)
            self.assertEqual(result["mode"], "dry-run")
            self.assertFalse(result["connected"])
            with self.assertRaisesRegex(ValueError, "sslmode=verify-full"):
                run_loader(root / "processed", execute=False, database_url="postgresql://localhost/test?sslmode=disable", connect=connector)
            connector.assert_not_called()

    def test_execute_requires_tls_and_uses_dependency_order(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            raw = root / "raw"
            raw.mkdir()
            write_workbook(raw / "jan.xlsx", [example_row()])
            run_pipeline(raw, root / "processed", root / "reports", root / "logs")
            connector = MagicMock()
            with self.assertRaisesRegex(ValueError, "sslmode=verify-full"):
                run_loader(root / "processed", execute=True, database_url="postgresql://localhost/test?sslmode=disable", connect=connector)
            connector.assert_not_called()
            result = run_loader(root / "processed", execute=True, database_url="postgresql://localhost/test?sslmode=verify-full", connect=connector, batch_size=1)
            self.assertEqual(result["mode"], "execute")
            cursor = connector.return_value.cursor.return_value.__enter__.return_value
            statements = [call.args[0] for call in cursor.executemany.call_args_list]
            self.assertIn("INSERT INTO categories", statements[0])
            self.assertIn("INSERT INTO orders", statements[1])
            self.assertIn("INSERT INTO order_items", statements[2])
            self.assertTrue(all("%s" in statement and "ON CONFLICT" in statement for statement in statements))
            connector.return_value.close.assert_called_once()

    def test_retries_retryable_transaction_once(self):
        class RetryableError(Exception):
            sqlstate = "40001"

        with TemporaryDirectory() as folder:
            root = Path(folder)
            raw = root / "raw"
            raw.mkdir()
            write_workbook(raw / "jan.xlsx", [example_row()])
            run_pipeline(raw, root / "processed", root / "reports", root / "logs")
            first, second = MagicMock(), MagicMock()
            first.cursor.return_value.__enter__.return_value.executemany.side_effect = RetryableError()
            connector = MagicMock(side_effect=[first, second])
            with patch("pipeline.load_cockroachdb.time.sleep"):
                result = run_loader(root / "processed", execute=True, database_url="postgresql://localhost/test?sslmode=verify-full", connect=connector)
            self.assertTrue(result["connected"])
            self.assertEqual(connector.call_count, 2)
            first.close.assert_called_once()
            second.close.assert_called_once()
