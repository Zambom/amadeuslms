"""Tipos de escopo em que um papel pode valer.

`system` existe sempre. Os apps acadêmicos registram os seus (etapa 4)::

    register_scope("category", Category, label=_("Categoria"))
    register_scope("subject", Subject, label=_("Disciplina"), parent=lambda s: s.category)

Uma permissão concedida num escopo vale nele e em tudo abaixo dele
(sistema > categoria > disciplina): `parent` devolve o objeto do escopo de cima, ou
`None` quando o pai é o sistema.
"""

from collections.abc import Callable
from dataclasses import dataclass

from django.utils.translation import gettext_lazy as _

from .catalog import SYSTEM


@dataclass(frozen=True)
class ScopeType:
    name: str
    label: str
    model: type | None
    parent: Callable | None = None


_scopes: dict[str, ScopeType] = {SYSTEM: ScopeType(SYSTEM, _("Sistema"), None)}


def register_scope(name: str, model, *, label: str, parent: Callable | None = None) -> None:
    if name in _scopes:
        raise ValueError(f"Escopo já registrado: {name!r}")
    if any(s.model is model for s in _scopes.values()):
        raise ValueError(f"Modelo já registrado como escopo: {model.__name__}")
    _scopes[name] = ScopeType(name, label, model, parent)


def unregister_scope(name: str) -> None:
    """Remove um escopo (usado em testes)."""
    if name != SYSTEM:
        _scopes.pop(name, None)


def exists(name: str) -> bool:
    return name in _scopes


def get(name: str) -> ScopeType:
    try:
        return _scopes[name]
    except KeyError:
        raise KeyError(f"Escopo não registrado: {name!r}") from None


def all_scopes() -> list[ScopeType]:
    return list(_scopes.values())


def choices() -> list[tuple[str, str]]:
    return [(s.name, s.label) for s in _scopes.values()]


def scope_of(obj) -> ScopeType:
    """Tipo de escopo do objeto (pelo modelo)."""
    for scope in _scopes.values():
        if scope.model is not None and isinstance(obj, scope.model):
            return scope
    raise ValueError(f"{type(obj).__name__} não é um escopo registrado")


def chain(obj) -> list[tuple[str, int]]:
    """O objeto e os seus escopos acima dele, como (tipo de escopo, pk).

    Não inclui o sistema, que vale para tudo.
    """
    result = []
    seen = set()
    current = obj
    while current is not None:
        scope = scope_of(current)
        key = (scope.name, current.pk)
        if key in seen:  # proteção contra ciclos
            break
        seen.add(key)
        result.append(key)
        current = scope.parent(current) if scope.parent else None
    return result
