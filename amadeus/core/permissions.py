from rest_framework.permissions import BasePermission


class IsSystemAdmin(BasePermission):
    """Administrador do sistema (equivalente ao `is_staff` do legado)."""

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_staff)
