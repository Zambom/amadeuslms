"""Regras de exclusão de conta.

Legado (docs/legado/01-nucleo-usuarios.md, regra 30): um usuário só pode ser
excluído se não tiver vínculos (administrador, coordenador de categoria,
professor ou estudante de disciplina). Cada módulo acadêmico registra aqui a
sua verificação de vínculo conforme for reimplementado.
"""

from collections.abc import Callable

from django.utils.translation import gettext_lazy as _

DependencyCheck = Callable[[object], str | None]

_checks: list[DependencyCheck] = []


def register_dependency_check(check: DependencyCheck) -> DependencyCheck:
    _checks.append(check)
    return check


@register_dependency_check
def _is_admin(user):
    return _("é administrador do sistema") if user.is_staff else None


def deletion_blockers(user) -> list[str]:
    """Motivos que impedem a exclusão (lista vazia quando pode excluir)."""
    return [str(reason) for check in _checks if (reason := check(user))]
