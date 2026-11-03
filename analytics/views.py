from django.shortcuts import render
from .demo_data import SALES, SHIPPING


def sales(request):
    return render(request, "analytics/sales.html", {"demo": SALES, "active_page": "sales"})


def shipping(request):
    return render(request, "analytics/shipping.html", {"demo": SHIPPING, "active_page": "shipping"})
