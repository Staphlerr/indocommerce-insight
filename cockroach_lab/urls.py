from django.urls import path
from . import views

app_name = "cockroach_lab"
urlpatterns = [
    path("", views.transfers, name="transfers"),
    path("workloads/", views.workloads, name="workloads"),
    path("runs/<uuid:run_id>/", views.run_detail, name="run"),
    path("runs/<uuid:run_id>/status/", views.run_status, name="run_status"),
    path("runs/<uuid:run_id>/events/", views.add_event, name="event"),
    path("requests/<uuid:request_id>/", views.request_status, name="request_status"),
    path("cluster/", views.cluster, name="cluster"),
    path("queries/", views.queries, name="queries"),
    path("history/", views.history, name="history"),
]
