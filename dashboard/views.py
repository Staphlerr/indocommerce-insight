from django.shortcuts import render
from django.conf import settings
from transactions.finance_views import render_finance
from .demo_data import OVERVIEW


def overview(request):
    if settings.COCKROACH_DATABASE_URL:
        return render_finance(request, "overview")
    return render(request, "dashboard/overview.html", {"demo": OVERVIEW, "active_page": "overview"})
