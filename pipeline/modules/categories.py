"""Category Extract → Transform → local Load dataset."""

from __future__ import annotations

from uuid import NAMESPACE_URL, uuid5

from ..extract import SourceRow
from ..transform import category_name
from ..validation import Issues


def build_categories(rows: list[SourceRow], issues: Issues) -> list[dict[str, str]]:
    names: set[str] = set()
    for row in rows:
        name = category_name(row.values.get("product_category"))
        if name is None:
            issues.add("invalid_category", "Missing or placeholder category; item row will be rejected", row, field="product_category", raw_value=row.values.get("product_category"))
            continue
        names.add(name)
    return [
        {"category_id": str(uuid5(NAMESPACE_URL, f"indocommerce:category:{name}")), "category_name": name}
        for name in sorted(names)
    ]
