"""Rotas da API REST v1. Cada app registra seus ViewSets no roteador comum."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from amadeus.access.api.views import AssignmentViewSet, PermissionCatalogView, RoleViewSet
from amadeus.accounts.api.views import ObtainTokenView, UserViewSet
from amadeus.audit.api import ActionLogViewSet
from amadeus.core.api import SystemConfigView

router = DefaultRouter()
router.register("users", UserViewSet, basename="user")
router.register("audit-logs", ActionLogViewSet, basename="audit-log")
router.register("roles", RoleViewSet, basename="role")
router.register("role-assignments", AssignmentViewSet, basename="role-assignment")

app_name = "api"
urlpatterns = [
    path("auth/token/", ObtainTokenView.as_view(), name="token"),
    path("settings/", SystemConfigView.as_view(), name="settings"),
    path("permissions/", PermissionCatalogView.as_view(), name="permissions"),
    path("", include(router.urls)),
]
