from django.urls import path

from . import views

app_name = "core"
urlpatterns = [
    path("", views.HomeView.as_view(), name="home"),
    path("configuracoes/", views.SystemConfigView.as_view(), name="system_config"),
    path("health/", views.health, name="health"),
]
