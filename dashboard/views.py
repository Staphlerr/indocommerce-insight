from django.shortcuts import render
from .demo_data import OVERVIEW


def overview(request):
    return render(request, "dashboard/overview.html", {"demo": OVERVIEW, "active_page": "overview"})
