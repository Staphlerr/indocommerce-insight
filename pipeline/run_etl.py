"""Run the local modular RAW_PUBLIC ETL without a database connection."""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import tempfile
from typing import Any

from .extract import ExtractedData, extract_workbooks
from .logging_config import close_logging, configure_logging
from .modules.categories import build_categories
from .modules.orders import build_orders
from .modules.order_items import build_order_items
from .transform import decimal_csv, timestamp_csv
from .validation import Issues, markdown_report, report_data, validate_outputs


ROOT = Path(__file__).resolve().parent.parent
CSV_COLUMNS = {
    "categories": ("category_id", "category_name"),
    "orders": (
        "order_id", "order_date", "order_status", "cancellation_reason",
        "payment_method", "shipping_method", "province", "city",
        "total_payment", "total_discount", "shipping_paid", "shipping_discount",
        "shipping_estimated", "source_file",
    ),
    "order_items": (
        "item_id", "order_id", "category_id", "quantity", "returned_quantity",
        "weight_grams", "source_file", "source_row",
    ),
}
MONEY_FIELDS = {"total_payment", "total_discount", "shipping_paid", "shipping_discount", "shipping_estimated", "weight_grams"}


def _csv_value(key: str, value: Any) -> str:
    if value is None:
        return ""  # Empty unquoted field is the agreed CSV NULL representation.
    if key == "order_date":
        return timestamp_csv(value)
    if key in MONEY_FIELDS:
        return decimal_csv(value)
    return str(value)


def _write_csv(path: Path, name: str, records: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        columns = CSV_COLUMNS[name]
        writer.writerow(columns)
        for record in records:
            writer.writerow([_csv_value(column, record[column]) for column in columns])


def publish_csvs(output_dir: Path, datasets: dict[str, list[dict[str, Any]]]) -> None:
    """Stage all CSVs, then replace final files with rollback on publish failure."""
    output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="etl-stage-", dir=output_dir.parent) as directory:
        stage = Path(directory)
        for name, records in datasets.items():
            _write_csv(stage / f"{name}.csv", name, records)
        backups: dict[str, Path | None] = {}
        replaced: list[str] = []
        try:
            for name in datasets:
                destination = output_dir / f"{name}.csv"
                backup = stage / f"{name}.backup" if destination.exists() else None
                if backup:
                    shutil.copy2(destination, backup)
                backups[name] = backup
                os.replace(stage / f"{name}.csv", destination)
                replaced.append(name)
        except OSError:
            for name in reversed(replaced):
                destination = output_dir / f"{name}.csv"
                backup = backups[name]
                if backup:
                    os.replace(backup, destination)
                else:
                    destination.unlink(missing_ok=True)
            raise


def _atomic_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, prefix=".etl-", delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(content)
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def run_pipeline(
    input_dir: Path = ROOT / "data" / "raw",
    output_dir: Path = ROOT / "data" / "processed",
    report_dir: Path = ROOT / "reports",
    log_dir: Path = ROOT / "logs",
    *,
    validate_only: bool = False,
) -> dict[str, Any]:
    started = datetime.now(timezone.utc)
    logger = configure_logging(log_dir)
    logger.info("ETL started: input=%s, output=%s, validation_only=%s", input_dir, output_dir, validate_only)
    extracted: ExtractedData | None = None
    files_found = sum(not path.name.startswith("~$") for path in input_dir.glob("*.xlsx")) if input_dir.is_dir() else 0
    categories: list[dict[str, Any]] = []
    orders: list[dict[str, Any]] = []
    items: list[dict[str, Any]] = []
    rejected_items: set[tuple[str, int]] = set()
    checks: dict[str, bool] = {}
    issues = Issues()
    error: str | None = None
    try:
        extracted = extract_workbooks(input_dir)
        logger.info("Extracted %d rows from %d files", len(extracted.rows), extracted.files_processed)
        categories = build_categories(extracted.rows, issues)
        logger.info("Categories transformed: %d", len(categories))
        orders, payment_values, rejected_orders = build_orders(extracted.rows, issues)
        logger.info("Orders transformed: %d; conflicting IDs quarantined: %d", len(orders), len(rejected_orders))
        items, rejected_items = build_order_items(extracted.rows, categories, orders, issues)
        logger.info("Order items transformed: %d; rejected rows: %d", len(items), len(rejected_items))
        checks = validate_outputs(extracted, categories, orders, items, rejected_items, payment_values, rejected_orders)
        if not all(checks.values()):
            error = "Critical cross-dataset validation failed"
        if not error and not validate_only:
            publish_csvs(output_dir, {"categories": categories, "orders": orders, "order_items": items})
            logger.info("Published CSVs to %s", output_dir)
    except Exception as exc:
        error = str(exc)
        logger.exception("ETL failed")

    finished = datetime.now(timezone.utc)
    result = report_data(
        started=started, finished=finished, extracted=extracted, files_found=files_found,
        categories=categories, orders=orders, items=items, rejected_items=rejected_items,
        issues=issues, checks=checks, error=error, validate_only=validate_only,
    )
    try:
        _atomic_text(report_dir / "etl_validation.json", json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        _atomic_text(report_dir / "etl_report.md", markdown_report(result))
        logger.info("ETL finished: status=%s, issues=%d", result["status"], len(issues.items))
    finally:
        close_logging(logger)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=ROOT / "data" / "raw")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data" / "processed")
    parser.add_argument("--report-dir", type=Path, default=ROOT / "reports")
    parser.add_argument("--log-dir", type=Path, default=ROOT / "logs")
    parser.add_argument("--validate-only", action="store_true", help="Write reports, but do not publish CSVs")
    args = parser.parse_args()
    result = run_pipeline(args.input_dir, args.output_dir, args.report_dir, args.log_dir, validate_only=args.validate_only)
    counts = result["output_counts"]
    print(f"{result['status']}: {result['files_processed']}/{result['files_found']} files, {result['source_rows']} rows, "
          f"{counts['categories']} categories, {counts['orders']} orders, {counts['order_items']} items; "
          f"{len(result['issues'])} issues. See {args.report_dir / 'etl_report.md'}")
    return 1 if result["status"] == "FAILED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
