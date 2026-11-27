"""Rotas da API REST v1. Cada app registra seus ViewSets no roteador comum."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from amadeus.accounts.api.views import ObtainTokenView, UserViewSet
from amadeus.core.api import SystemSettingsView

router = DefaultRouter()
router.register("users", UserViewSet, basename="user")

app_name = "api"
urlpatterns = [
    path("auth/token/", ObtainTokenView.as_view(), name="token"),
    path("system-settings/", SystemSettingsView.as_view(), name="system-settings"),
    path("", include(router.urls)),
]
