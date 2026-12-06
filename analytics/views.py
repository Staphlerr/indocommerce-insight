from django.shortcuts import render
from django.conf import settings
from transactions.finance_views import render_finance
from .demo_data import SALES, SHIPPING


def sales(request):
    if settings.COCKROACH_DATABASE_URL:
        return render_finance(request, "sales")
    return render(request, "analytics/sales.html", {"demo": SALES, "active_page": "sales"})


def shipping(request):
    if settings.COCKROACH_DATABASE_URL:
        return render_finance(request, "shipping")
    return render(request, "analytics/shipping.html", {"demo": SHIPPING, "active_page": "shipping"})
