"""Explicit CockroachDB CSV loader. Never called by run_etl."""

from __future__ import annotations

import argparse
import csv
from datetime import datetime
from decimal import Decimal, InvalidOperation
import os
from pathlib import Path
import time
from typing import Any, Callable
from uuid import UUID

from config.database import cockroach_database_config
from config.environment import load_local_env
from .run_etl import CSV_COLUMNS, ROOT


TABLE_ORDER = ("categories", "orders", "order_items")
UUID_COLUMNS = {"category_id", "item_id"}
INTEGER_COLUMNS = {"quantity", "returned_quantity", "source_row"}
DECIMAL_COLUMNS = {"total_payment", "total_discount", "shipping_paid", "shipping_discount", "shipping_estimated", "weight_grams"}


def _load_csv(path: Path, table: str) -> list[dict[str, Any]]:
    if not path.is_file():
        raise ValueError(f"Missing input file: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if tuple(reader.fieldnames or ()) != CSV_COLUMNS[table]:
            raise ValueError(f"{path.name} does not match the expected {table} column order")
        rows = []
        for line_number, raw in enumerate(reader, start=2):
            if None in raw or any(value is None for value in raw.values()):
                raise ValueError(f"Malformed CSV row in {path.name}:{line_number}")
            parsed: dict[str, Any] = {}
            for column, value in raw.items():
                if value == "":
                    parsed[column] = None
                elif column in UUID_COLUMNS:
                    parsed[column] = UUID(value)
                elif column in INTEGER_COLUMNS:
                    parsed[column] = int(value)
                elif column in DECIMAL_COLUMNS:
                    parsed[column] = Decimal(value)
                elif column == "order_date":
                    parsed[column] = datetime.fromisoformat(value)
                else:
                    parsed[column] = value
            rows.append(parsed)
    return rows


def validate_csvs(input_dir: Path) -> dict[str, list[dict[str, Any]]]:
    datasets = {table: _load_csv(input_dir / f"{table}.csv", table) for table in TABLE_ORDER}
    categories, orders, items = (datasets[table] for table in TABLE_ORDER)
    category_ids = {row["category_id"] for row in categories}
    order_ids = {row["order_id"] for row in orders}
    item_keys = {(row["source_file"], row["source_row"]) for row in items}
    if len(category_ids) != len(categories) or len({row["category_name"] for row in categories}) != len(categories):
        raise ValueError("Duplicate category ID or name")
    if any(row["category_id"] is None or row["category_name"] is None for row in categories):
        raise ValueError("Category ID and name are required")
    if len(order_ids) != len(orders):
        raise ValueError("Duplicate order ID")
    if any(row["order_id"] is None for row in orders):
        raise ValueError("Order ID is required")
    if len(item_keys) != len(items) or len({row["item_id"] for row in items}) != len(items):
        raise ValueError("Duplicate item ID or source row")
    if any(row["item_id"] is None or row["order_id"] is None or row["category_id"] is None for row in items):
        raise ValueError("Item ID, order ID, and category ID are required")
    if any(row["order_id"] not in order_ids or row["category_id"] not in category_ids for row in items):
        raise ValueError("Broken item foreign key")
    if any(row["source_file"] is None or row["source_row"] is None for row in items):
        raise ValueError("Item source identity is required")
    return datasets


def _validate_tls_url(url: str) -> None:
    cockroach_database_config(
        url,
        allow_insecure_local=os.getenv("COCKROACH_ALLOW_INSECURE_LOCAL", "false").lower() in {"1", "true", "yes"},
    )


def run_loader(
    input_dir: Path = ROOT / "data" / "processed",
    *,
    execute: bool = False,
    database_url: str | None = None,
    connect: Callable[..., Any] | None = None,
    batch_size: int = 500,
) -> dict[str, Any]:
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    datasets = validate_csvs(input_dir)
    counts = {table: len(rows) for table, rows in datasets.items()}
    url = database_url if database_url is not None else os.getenv("COCKROACH_DATABASE_URL", "")
    if not execute:
        if url:
            _validate_tls_url(url)
        return {"mode": "dry-run", "counts": counts, "database_url_configured": bool(url), "connected": False}
    if not url:
        raise ValueError("COCKROACH_DATABASE_URL is required for --execute")
    _validate_tls_url(url)
    if connect is None:
        try:
            import psycopg
        except ImportError as exc:
            raise RuntimeError("Install requirements-db.txt before --execute") from exc
        connect = psycopg.connect
    connection_options = cockroach_database_config(
        url,
        allow_insecure_local=os.getenv("COCKROACH_ALLOW_INSECURE_LOCAL", "false").lower() in {"1", "true", "yes"},
    )["OPTIONS"]
    for attempt in range(3):
        connection = connect(url, connect_timeout=connection_options["connect_timeout"])
        try:
            with connection.transaction():
                with connection.cursor() as cursor:
                    for table in TABLE_ORDER:
                        columns = CSV_COLUMNS[table]
                        placeholders = ", ".join(["%s"] * len(columns))
                        assignments = ", ".join(f"{column} = EXCLUDED.{column}" for column in columns if column != columns[0])
                        query = (f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders}) "
                                 f"ON CONFLICT ({columns[0]}) DO UPDATE SET {assignments}")
                        rows = datasets[table]
                        for start in range(0, len(rows), batch_size):
                            batch = rows[start:start + batch_size]
                            cursor.executemany(query, [tuple(row[column] for column in columns) for row in batch])
            return {"mode": "execute", "counts": counts, "database_url_configured": True, "connected": True}
        except Exception as exc:
            if getattr(exc, "sqlstate", None) != "40001" or attempt == 2:
                raise
            time.sleep(0.25 * (2**attempt))
        finally:
            connection.close()
    raise AssertionError("Unreachable retry state")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=ROOT / "data" / "processed")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="Validate CSV files; never open a database connection")
    mode.add_argument("--execute", action="store_true", help="Explicitly upsert to the configured CockroachDB")
    parser.add_argument("--batch-size", type=int, default=500)
    args = parser.parse_args()
    load_local_env()
    try:
        result = run_loader(args.input_dir, execute=args.execute, batch_size=args.batch_size)
    except (ValueError, RuntimeError, OSError, InvalidOperation) as exc:
        parser.exit(1, f"Loader failed: {exc}\n")
    print(f"{result['mode']}: {result['counts']}; connected={result['connected']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
