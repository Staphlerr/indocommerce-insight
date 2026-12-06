from django.urls import include, path

urlpatterns = [
    path("", include("dashboard.urls")),
    path("analytics/", include("analytics.urls")),
    path("transactions/", include("transactions.urls")),
    path("lab/", include("cockroach_lab.urls")),
]
