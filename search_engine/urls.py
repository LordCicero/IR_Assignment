from django.urls import path

from . import views


app_name = "search_engine"


urlpatterns = [
    path("", views.home, name="home"),
    path("search/", views.results, name="results"),
    path("status/", views.status, name="status"),
    path("demo/", views.demo, name="demo"),
]
