"""Resolução de permissões de um usuário.

Os vínculos do usuário são lidos numa consulta e guardados em cache (por usuário e por
versão). Qualquer mudança em papel ou vínculo incrementa a versão, invalidando tudo.
Dentro da mesma requisição, o resultado fica também no próprio objeto do usuário.
"""

from dataclasses import dataclass

from django.core.cache import cache

from . import catalog, scopes
from .catalog import SYSTEM

VERSION_KEY = "access:version"
CACHE_TIMEOUT = 60 * 60


@dataclass(frozen=True)
class Grant:
    scope_type: str
    scope_id: int | None
    permissions: frozenset[str]
    grants_all: bool

    def allows(self, key: str) -> bool:
        if key in self.permissions:
            return True
        # "Concede todas" não inclui permissões de designação (catalog.register).
        return self.grants_all and not catalog.is_designation(key)


def current_version() -> int:
    version = cache.get(VERSION_KEY)
    if version is None:
        cache.add(VERSION_KEY, 1, None)
        version = cache.get(VERSION_KEY, 1)
    return version


def bump_version() -> None:
    """Invalida as permissões em cache de todos os usuários."""
    try:
        cache.incr(VERSION_KEY)
    except ValueError:
        cache.set(VERSION_KEY, 2, None)


def grants_for(user) -> tuple[Grant, ...]:
    if user is None or not user.is_authenticated or not user.is_active:
        return ()
    version = current_version()
    cached = getattr(user, "_access_grants", None)
    if cached and cached[0] == version:
        return cached[1]
    key = f"access:grants:{user.pk}:{version}"
    grants = cache.get(key)
    if grants is None:
        from .models import RoleAssignment

        rows = RoleAssignment.objects.filter(user_id=user.pk).values_list(
            "scope_type", "scope_id", "role__permissions", "role__grants_all"
        )
        grants = tuple(
            Grant(scope_type, scope_id, frozenset(perms or ()), grants_all)
            for scope_type, scope_id, perms, grants_all in rows
        )
        cache.set(key, grants, CACHE_TIMEOUT)
    user._access_grants = (version, grants)
    return grants


def has_perm(user, key: str, obj=None) -> bool:
    """O usuário tem a permissão `key` no objeto (ou no sistema, se `obj` for None)?

    Vale um vínculo no sistema ou em qualquer escopo do objeto ou acima dele.
    """
    definition = catalog.definition(key)  # falha cedo para chave inexistente
    if user is None or not user.is_authenticated or not user.is_active:
        return False
    if user.is_superuser and not definition.designation:
        return True
    grants = grants_for(user)
    targets = {(SYSTEM, None)}
    if obj is not None:
        targets.update(scopes.chain(obj))
    return any(g.allows(key) and (g.scope_type, g.scope_id) in targets for g in grants)


def has_perm_anywhere(user, key: str) -> bool:
    """O usuário tem a permissão em algum escopo? Útil para menus (ex.: analytics do
    coordenador de qualquer categoria)."""
    definition = catalog.definition(key)
    if user is None or not user.is_authenticated or not user.is_active:
        return False
    if user.is_superuser and not definition.designation:
        return True
    return any(g.allows(key) for g in grants_for(user))


def scope_ids_with_perm(user, key: str, scope_type: str) -> set[int] | None:
    """Ids de escopos do tipo dado em que o usuário tem a permissão por vínculo direto.

    `None` significa "todos" (permissão no sistema ou superusuário). Os filtros de
    queryset dos apps (ex.: `Subject.objects.with_perm`) combinam isto com a herança.
    """
    definition = catalog.definition(key)
    if user is None or not user.is_authenticated or not user.is_active:
        return set()
    if user.is_superuser and not definition.designation:
        return None
    ids: set[int] = set()
    for g in grants_for(user):
        if not g.allows(key):
            continue
        if g.scope_type == SYSTEM:
            return None
        if g.scope_type == scope_type:
            ids.add(g.scope_id)
    return ids


def users_with_perm(key: str):
    """Usuários ativos com a permissão no sistema (ex.: atendentes de suporte).

    Para permissões de designação, só conta quem tem um papel que a concede de forma
    explícita (o Administrador não entra na fila só por ter "todas").
    """
    from django.contrib.auth import get_user_model
    from django.db.models import Q

    definition = catalog.definition(key)
    User = get_user_model()
    granted = Q(role_assignments__role__permissions__contains=[key])
    if not definition.designation:
        granted |= Q(role_assignments__role__grants_all=True)
    via_role = Q(role_assignments__scope_type=SYSTEM) & granted
    return User.objects.filter(is_active=True).filter(via_role).distinct()
