"""Item Extract → Transform → local output rows with stable source identity."""

from __future__ import annotations

from collections import Counter
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from ..extract import SourceRow
from ..transform import AmbiguousValue, category_name, clean_text, parse_integer, parse_weight_grams
from ..validation import Issues


def build_order_items(
    rows: list[SourceRow],
    categories: list[dict[str, str]],
    orders: list[dict[str, Any]],
    issues: Issues,
) -> tuple[list[dict[str, Any]], set[tuple[str, int]]]:
    category_ids = {category["category_name"]: category["category_id"] for category in categories}
    order_ids = {order["order_id"] for order in orders}
    row_counts = Counter(clean_text(row.values.get("order_id")) for row in rows)
    items: list[dict[str, Any]] = []
    rejected: set[tuple[str, int]] = set()
    for row in rows:
        order_id = clean_text(row.values.get("order_id"))
        name = category_name(row.values.get("product_category"))
        if order_id not in order_ids or name not in category_ids:
            issues.add("invalid_item_reference", "Order or category unavailable; item row quarantined", row, order_id=order_id, severity="ERROR")
            rejected.add(row.key)
            continue
        try:
            quantity = parse_integer(row.values.get("quantity"))
            returned = parse_integer(row.values.get("returned_quantity"))
            if quantity is not None and (quantity < 0 or quantity > 2**63 - 1):
                raise AmbiguousValue("Quantity outside nonnegative INT range")
            if returned is not None and (returned < 0 or returned > 2**63 - 1):
                raise AmbiguousValue("Returned quantity outside nonnegative INT range")
            if quantity is not None and returned is not None and returned > quantity:
                raise AmbiguousValue("Returned quantity exceeds item quantity")
        except AmbiguousValue as exc:
            issues.add("invalid_item_quantity", str(exc), row, field="quantity/returned_quantity", raw_value=f"{row.values.get('quantity')} / {row.values.get('returned_quantity')}", order_id=order_id, severity="ERROR")
            rejected.add(row.key)
            continue
        if quantity is None:
            issues.add("missing_quantity", "Quantity is missing; NULL emitted", row, field="quantity", order_id=order_id)
        try:
            weight = parse_weight_grams(row.values.get("weight_grams"))
        except AmbiguousValue as exc:
            issues.add("ambiguous_weight", str(exc), row, field="weight_grams", raw_value=row.values.get("weight_grams"), order_id=order_id)
            weight = None
        if row_counts[order_id] > 1 and weight is not None:
            issues.add("order_weight_scope_unverified", "Total Berat may repeat at order level; item weight withheld", row, field="weight_grams", raw_value=row.values.get("weight_grams"), order_id=order_id)
            weight = None
        items.append({
            "item_id": str(uuid5(NAMESPACE_URL, f"indocommerce:item:{row.source_file}:{row.source_row}")),
            "order_id": order_id,
            "category_id": category_ids[name],
            "quantity": quantity,
            "returned_quantity": returned,
            "weight_grams": weight,
            "source_file": row.source_file,
            "source_row": row.source_row,
        })
    return items, rejected
