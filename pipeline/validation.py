"""Issue collection, referential checks, and run reports."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
from typing import Any

from .extract import ExtractedData, SourceRow
from .transform import AmbiguousValue, clean_text, parse_money


class Issues:
    def __init__(self) -> None:
        self.items: list[dict[str, Any]] = []

    def add(
        self,
        code: str,
        message: str,
        row: SourceRow | None = None,
        *,
        field: str | None = None,
        raw_value: Any = None,
        severity: str = "WARNING",
        order_id: str | None = None,
    ) -> None:
        self.items.append({
            "severity": severity,
            "code": code,
            "message": message,
            "source_file": row.source_file if row else None,
            "source_row": row.source_row if row else None,
            "order_id": order_id,
            "field": field,
            "raw_value": None if raw_value is None else str(raw_value)[:200],
        })

    def counts(self) -> dict[str, int]:
        return dict(sorted(Counter(issue["code"] for issue in self.items).items()))


def validate_outputs(
    extracted: ExtractedData,
    categories: list[dict[str, Any]],
    orders: list[dict[str, Any]],
    items: list[dict[str, Any]],
    rejected_items: set[tuple[str, int]],
    payment_values: dict[str, Decimal | None],
    rejected_orders: set[str] | None = None,
) -> dict[str, bool]:
    order_ids = [order["order_id"] for order in orders]
    category_names = [category["category_name"] for category in categories]
    category_ids = {category["category_id"] for category in categories}
    item_keys = [(item["source_file"], item["source_row"]) for item in items]
    item_ids = [item["item_id"] for item in items]
    order_id_set = set(order_ids)
    source_payments: dict[str, set[Decimal]] = defaultdict(set)
    for source in extracted.rows:
        order_id = clean_text(source.values.get("order_id"))
        if order_id is None:
            continue
        try:
            amount = parse_money(source.values.get("total_payment"), "total_payment")
        except AmbiguousValue:
            continue
        if amount is not None:
            source_payments[order_id].add(amount)
    checks = {
        "at least one valid order": bool(orders),
        "orders.order_id unique": len(order_ids) == len(order_id_set),
        "all unique order IDs accounted for": len(order_ids) + len(rejected_orders or set()) == extracted.unique_order_ids,
        "categories.category_name unique": len(category_names) == len(set(category_names)),
        "categories.category_id unique": len(category_ids) == len(categories),
        "all order_items.order_id exist": all(item["order_id"] in order_id_set for item in items),
        "all order_items.category_id exist": all(item["category_id"] in category_ids for item in items),
        "(source_file, source_row) unique": len(item_keys) == len(set(item_keys)),
        "item_id unique": len(item_ids) == len(set(item_ids)),
        "all source rows accounted for": len(items) + len(rejected_items) == len(extracted.rows),
        "order payments not summed across item rows": len(payment_values) == len(orders) and all(
            order["total_payment"] == payment_values[order["order_id"]]
            and (order["total_payment"] is None or source_payments[order["order_id"]] == {order["total_payment"]})
            for order in orders
        ),
    }
    return checks


def report_data(
    *,
    started: datetime,
    finished: datetime,
    extracted: ExtractedData | None,
    files_found: int,
    categories: list[dict[str, Any]],
    orders: list[dict[str, Any]],
    items: list[dict[str, Any]],
    rejected_items: set[tuple[str, int]],
    issues: Issues,
    checks: dict[str, bool],
    error: str | None,
    validate_only: bool,
) -> dict[str, Any]:
    status = "FAILED" if error or not all(checks.values()) else ("WARNING" if issues.items or extracted and extracted.schema_warnings else "SUCCESS")
    return {
        "status": status,
        "started_at": started.isoformat(),
        "finished_at": finished.isoformat(),
        "files_found": files_found,
        "files_processed": extracted.files_processed if extracted else 0,
        "sheets_processed": extracted.sheets_processed if extracted else 0,
        "source_rows": len(extracted.rows) if extracted else 0,
        "unique_order_ids": extracted.unique_order_ids if extracted else 0,
        "repeated_order_ids": extracted.repeated_order_ids if extracted else 0,
        "exact_duplicate_rows": extracted.duplicate_rows if extracted else 0,
        "output_counts": {"categories": len(categories), "orders": len(orders), "order_items": len(items)},
        "accepted_order_payment_idr": format(sum((order["total_payment"] for order in orders if order["total_payment"] is not None), Decimal("0.00")), ".2f"),
        "orders_without_payment": sum(order["total_payment"] is None for order in orders),
        "rejected_item_rows": len(rejected_items),
        "affected_source_rows": len({(issue["source_file"], issue["source_row"]) for issue in issues.items if issue["source_file"] is not None}),
        "quarantined_order_ids": len({issue["order_id"] for issue in issues.items if issue["code"] == "order_conflict" and issue["order_id"] is not None}),
        "missing_values": dict(sorted(extracted.missing_values.items())) if extracted else {},
        "schema_warnings": extracted.schema_warnings if extracted else [],
        "file_summaries": extracted.file_summaries if extracted else [],
        "issue_counts": issues.counts(),
        "issues": issues.items,
        "checks": checks,
        "error": error,
        "validate_only": validate_only,
    }


def markdown_report(data: dict[str, Any]) -> str:
    counts = data["output_counts"]
    lines = [
        "# IndoCommerce ETL report", "",
        f"**Status: {data['status']}**", "",
        f"- Started: {data['started_at']}",
        f"- Finished: {data['finished_at']}",
        f"- Excel files found / processed: {data['files_found']} / {data['files_processed']}",
        f"- Worksheets processed: {data['sheets_processed']}",
        f"- Source rows: {data['source_rows']}",
        f"- Unique order IDs: {data['unique_order_ids']}",
        f"- Repeated order IDs: {data['repeated_order_ids']}",
        f"- Exact duplicate source rows: {data['exact_duplicate_rows']}",
        f"- Output categories / orders / order items: {counts['categories']} / {counts['orders']} / {counts['order_items']}",
        f"- Total payment of accepted orders, counted once per order (IDR): {data['accepted_order_payment_idr']}",
        f"- Accepted orders with NULL payment: {data['orders_without_payment']}",
        f"- Rejected item rows: {data['rejected_item_rows']}",
        f"- Quarantined order IDs: {data['quarantined_order_ids']}",
        f"- Source rows with at least one issue: {data['affected_source_rows']}",
        f"- Ambiguous or invalid values: {len(data['issues'])}",
        f"- Validation only: {'yes' if data['validate_only'] else 'no'}", "",
        "## Validation checks", "",
    ]
    lines += [f"- {'PASS' if ok else 'FAIL'} — {name}" for name, ok in data["checks"].items()]
    if data["error"]:
        lines += ["", "## Failure", "", data["error"]]
    if data["schema_warnings"]:
        lines += ["", "## Schema warnings", ""] + [f"- {warning}" for warning in data["schema_warnings"]]
    lines += ["", "## Missing values", "", "| Field | Rows |", "| --- | ---: |"]
    lines += [f"| {field} | {count} |" for field, count in data["missing_values"].items()]
    lines += ["", "## Issues by type", "", "| Code | Count |", "| --- | ---: |"]
    lines += [f"| {code} | {count} |" for code, count in data["issue_counts"].items()]
    lines += ["", "## Issue examples", ""]
    for issue in data["issues"][:20]:
        location = f"{issue['source_file']}:{issue['source_row']}" if issue["source_file"] else "run"
        lines.append(f"- `{issue['code']}` at `{location}` ({issue['field'] or 'record'}): {issue['message']}; raw `{issue['raw_value'] or ''}`")
    if len(data["issues"]) > 20:
        lines.append(f"- {len(data['issues']) - 20} more issues are listed with row provenance in `etl_validation.json`.")
    lines += ["", "Nonzero numeric shipping and discount fields are left NULL because RAW_PUBLIC does not establish whether they are rupiah or thousands of rupiah. Repeated-order total weight is left NULL on item rows because its item scope is unverified. Exact duplicate item rows retain distinct Excel source rows.", ""]
    return "\n".join(lines)
