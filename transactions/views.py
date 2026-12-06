from django.shortcuts import render
from django.conf import settings
from .finance_views import render_finance
from .demo_data import TRANSACTIONS


def list_transactions(request):
    if settings.COCKROACH_DATABASE_URL:
        return render_finance(request, "transactions")
    return render(request, "transactions/list.html", {"transactions": TRANSACTIONS, "active_page": "transactions"})
