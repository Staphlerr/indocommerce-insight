"""Shared rendering for the read-only financial explorer."""

from django.db import DatabaseError
from django.http import HttpResponseBadRequest
from django.shortcuts import render

from .services import WINDOW_SIZES, read_window, summarize

PAGES = {
    "overview": ("Overview", "Explore a bounded window of financial transaction records."),
    "sales": ("Amounts & merchants", "Signed amounts and merchant activity in the loaded window."),
    "shipping": ("Cards & channels", "Card brands and recorded payment channels in the loaded window."),
    "transactions": ("Transactions", "Browse transaction IDs without reading card numbers or CVVs."),
}


def render_finance(request, page):
    if request.method not in {"GET", "HEAD"}:
        from django.http import HttpResponseNotAllowed
        return HttpResponseNotAllowed(["GET", "HEAD"])
    try:
        limit = int(request.GET.get("limit", "100"))
        before_id = int(request.GET["before_id"]) if "before_id" in request.GET else None
        if limit not in WINDOW_SIZES or (before_id is not None and not -(2**63) <= before_id < 2**63):
            raise ValueError
    except (ValueError, TypeError):
        return HttpResponseBadRequest("Use limit=100, 500, or 1000 and a valid integer before_id.")
    context = {
        "finance_mode": True, "active_page": page, "finance_title": PAGES[page][0],
        "finance_subtitle": PAGES[page][1], "window_limit": limit, "window_sizes": WINDOW_SIZES,
        "before_id": before_id, "finance_error": False,
    }
    try:
        rows, has_more = read_window(limit, before_id)
    except DatabaseError:
        # Do not expose driver messages, SQL credentials, or fabricated demo values.
        context["finance_error"] = True
        return render(request, "finance/explorer.html", context, status=503)
    context["finance"] = summarize(rows)
    context["next_cursor"] = rows[-1]["id"] if rows and has_more else None
    return render(request, "finance/explorer.html", context)
