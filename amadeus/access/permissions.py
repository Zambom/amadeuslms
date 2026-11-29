"""Permissões da API REST ligadas ao catálogo."""

from rest_framework.permissions import BasePermission

from . import resolver


def HasPerm(key: str, *, read: str | None = None):
    """Classe de permissão do DRF que exige `key` no sistema (e no objeto, se houver).

    `read` permite exigir outra permissão nos métodos de leitura, por exemplo
    `HasPerm("accounts.manage_users", read="accounts.view_users")`.
    """

    class _HasPerm(BasePermission):
        message = "Você não tem permissão para esta ação."

        def _key(self, request):
            if read and request.method in ("GET", "HEAD", "OPTIONS"):
                return read
            return key

        def has_permission(self, request, view):
            return resolver.has_perm(request.user, self._key(request))

        def has_object_permission(self, request, view, obj):
            return resolver.has_perm(request.user, self._key(request))

    _HasPerm.__name__ = f"HasPerm[{key}]"
    return _HasPerm


def ScopedPerm(key: str):
    """Exige `key` no objeto da view (com herança de escopo). Para endpoints de um objeto
    acadêmico; na listagem, filtre o queryset com `resolver.scope_ids_with_perm`."""

    class _ScopedPerm(BasePermission):
        def has_permission(self, request, view):
            return bool(request.user and request.user.is_authenticated)

        def has_object_permission(self, request, view, obj):
            return resolver.has_perm(request.user, key, obj)

    _ScopedPerm.__name__ = f"ScopedPerm[{key}]"
    return _ScopedPerm
