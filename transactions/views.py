from django.shortcuts import render
from .demo_data import TRANSACTIONS


def list_transactions(request):
    return render(request, "transactions/list.html", {"transactions": TRANSACTIONS, "active_page": "transactions"})
