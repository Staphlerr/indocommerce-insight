"""Order Extract → Transform → one local output row per consistent order ID."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Any

from ..extract import SourceRow, is_missing
from ..transform import AmbiguousValue, clean_text, parse_money, parse_timestamp, standardize_text
from ..validation import Issues


ORDER_FIELDS = (
    "order_date", "order_status", "cancellation_reason", "payment_method",
    "shipping_method", "province", "city", "total_payment", "total_discount",
    "shipping_paid", "shipping_discount", "shipping_estimated",
)
MONEY_FIELDS = {"total_payment", "total_discount", "shipping_paid", "shipping_discount", "shipping_estimated"}


def _raw_signature(value: Any) -> str:
    if isinstance(value, (int, float, Decimal)):
        return str(Decimal(str(value)).normalize())
    return clean_text(value) or ""


def _convert(field_name: str, value: Any) -> Any:
    if field_name == "order_date":
        return parse_timestamp(value)
    if field_name in MONEY_FIELDS:
        return parse_money(value, field_name)
    return standardize_text(field_name, value)


def build_orders(rows: list[SourceRow], issues: Issues) -> tuple[list[dict[str, Any]], dict[str, Decimal | None], set[str]]:
    groups: dict[str, list[SourceRow]] = defaultdict(list)
    for row in rows:
        order_id = clean_text(row.values.get("order_id"))
        if order_id is None:
            issues.add("invalid_order_id", "Missing order ID; row cannot enter orders or items", row, field="order_id", raw_value=row.values.get("order_id"), severity="ERROR")
            continue
        groups[order_id].append(row)

    orders: list[dict[str, Any]] = []
    payments: dict[str, Decimal | None] = {}
    rejected_orders: set[str] = set()
    for order_id in sorted(groups):
        group = groups[order_id]
        source_files = {row.source_file for row in group}
        if len(source_files) != 1:
            issues.add("order_conflict", "Order ID occurs in multiple source files", group[0], field="source_file", order_id=order_id, severity="ERROR")
            rejected_orders.add(order_id)
            continue
        output: dict[str, Any] = {"order_id": order_id, "source_file": group[0].source_file}
        conflict = False
        for field_name in ORDER_FIELDS:
            parsed: dict[Any, SourceRow] = {}
            ambiguous: dict[str, SourceRow] = {}
            for row in group:
                raw = row.values.get(field_name)
                if is_missing(raw) or clean_text(raw) is None:
                    continue
                try:
                    value = _convert(field_name, raw)
                    if value is not None:
                        parsed.setdefault(value, row)
                except AmbiguousValue as exc:
                    ambiguous.setdefault(_raw_signature(raw), row)
                    issues.add("ambiguous_" + field_name, str(exc), row, field=field_name, raw_value=raw, order_id=order_id)
            if len(parsed) + len(ambiguous) > 1:
                evidence = [f"{row.source_file}:{row.source_row}" for row in list(parsed.values()) + list(ambiguous.values())]
                issues.add("order_conflict", f"Conflicting {field_name} values at {', '.join(evidence)}; order and its items are quarantined", group[0], field=field_name, order_id=order_id, severity="ERROR")
                conflict = True
            output[field_name] = next(iter(parsed)) if len(parsed) == 1 and not ambiguous else None
        if conflict:
            rejected_orders.add(order_id)
            continue
        if output["total_payment"] is None:
            issues.add("missing_total_payment", "Payment is unavailable or ambiguous; NULL emitted", group[0], field="total_payment", order_id=order_id)
        orders.append(output)
        payments[order_id] = output["total_payment"]
    return orders, payments, rejected_orders
