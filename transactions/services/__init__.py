"""Bounded, read-only financial transaction exploration."""

from collections import Counter, defaultdict
from decimal import Decimal

from transactions.models import Transaction


WINDOW_SIZES = (100, 500, 1000)
FIELDS = (
    "id", "date", "client_id", "card_id", "amount", "use_chip", "merchant_id",
    "merchant_city", "merchant_state", "mcc", "errors", "card__card_brand", "card__card_type",
)


def read_window(limit=100, before_id=None):
    """One SELECT with a primary-key cursor, no whole-dataset COUNT or OFFSET."""
    if limit not in WINDOW_SIZES:
        raise ValueError("Unsupported window size")
    query = Transaction.objects.order_by("-id")
    if before_id is not None:
        query = query.filter(id__lt=before_id)
    rows = list(query.values(*FIELDS)[:limit + 1])
    return rows[:limit], len(rows) > limit


def _distribution(counter, limit=8):
    top = counter.most_common(limit)
    remainder = sum(counter.values()) - sum(value for _, value in top)
    labels = [str(label) for label, _ in top]
    values = [value for _, value in top]
    if remainder:
        labels.append("Other")
        values.append(remainder)
    return {"labels": labels, "values": values}


def summarize(rows):
    """All metrics describe only the loaded window; preserve signed Decimal amounts."""
    total = sum((row["amount"] for row in rows), Decimal("0"))
    error_count = sum(bool((row.get("errors") or "").strip()) for row in rows)
    daily = defaultdict(lambda: Decimal("0"))
    brands, methods, categories, merchants = Counter(), Counter(), Counter(), Counter()
    formatted_rows = []
    for row in rows:
        day = row["date"].date().isoformat()
        daily[day] += row["amount"]
        brands[row["card__card_brand"] or "Unknown"] += 1
        methods[row.get("use_chip") or "Unknown"] += 1
        categories[str(row["mcc"]) if row.get("mcc") is not None else "Unknown"] += 1
        merchants[row["merchant_id"]] += 1
        formatted_rows.append({
            "id": row["id"], "date": row["date"], "client_id": row["client_id"],
            "card_id": row["card_id"], "brand": row["card__card_brand"],
            "card_type": row["card__card_type"], "amount": f"{row['amount']:,.2f}",
            "method": row.get("use_chip") or "Unknown", "merchant_id": row["merchant_id"],
            "city": row.get("merchant_city") or "Unknown", "state": row.get("merchant_state") or "",
            "mcc": row.get("mcc"), "has_error": bool((row.get("errors") or "").strip()),
        })
    count = len(rows)
    average = total / count if count else Decimal("0")
    return {
        "count": count, "net_amount": total, "average": average, "error_count": error_count,
        "distinct_clients": len({row["client_id"] for row in rows}),
        "distinct_cards": len({row["card_id"] for row in rows}),
        "kpis": [
            {"label": "Loaded transactions", "value": f"{count:,}", "change": "Current ID window", "icon": "#", "tone": "indigo"},
            {"label": "Net amount", "value": f"{total:,.2f}", "change": "Signed sum; dataset units", "icon": "+", "tone": "violet"},
            {"label": "Clients in window", "value": f"{len({row['client_id'] for row in rows}):,}", "change": "Distinct client IDs", "icon": "U", "tone": "sky"},
            {"label": "Rows with error text", "value": f"{error_count:,}", "change": "Nonempty errors field", "icon": "!", "tone": "rose"},
        ],
        "daily": {"labels": sorted(daily), "values": [float(daily[day]) for day in sorted(daily)]},
        "brands": _distribution(brands), "methods": _distribution(methods), "categories": _distribution(categories),
        "merchants": [{"id": merchant, "count": value} for merchant, value in merchants.most_common(10)],
        "rows": formatted_rows,
    }
