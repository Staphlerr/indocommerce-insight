from django.urls import path
from . import views

app_name = "analytics"
urlpatterns = [
    path("sales/", views.sales, name="sales"),
    path("shipping/", views.shipping, name="shipping"),
]
