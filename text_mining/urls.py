from django.urls import path

from . import views


app_name = "text_mining"


urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("test/", views.test_input, name="test_input"),
]
