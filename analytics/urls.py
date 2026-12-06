from django.urls import path
from . import views

app_name = "analytics"
urlpatterns = [
    path("amounts/", views.sales, name="amounts"),
    path("cards/", views.shipping, name="cards"),
    path("sales/", views.sales, name="sales"),
    path("shipping/", views.shipping, name="shipping"),
]
