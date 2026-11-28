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


def delete_user(user, *, actor, before_delete: Callable[[], None] | None = None) -> list[str]:
    """Tenta excluir `user` e registra a tentativa. Devolve os impedimentos (vazio = excluído).

    Legado (01, regra 32): toda tentativa registra `dependencies`. O evento é
    `user/remove_account/user` quando o próprio usuário se exclui e `user/delete/user`
    quando é um administrador. `before_delete` roda logo antes da exclusão (a tela
    encerra a sessão ali, para o logout ser registrado enquanto o usuário existe).
    """
    from amadeus.audit.services import record

    from .events import COMPONENT, target

    blockers = deletion_blockers(user)
    action = "remove_account" if actor.pk == user.pk else "delete"
    record(
        COMPONENT,
        action,
        "user",
        actor=actor,
        context={**target(user), "dependencies": bool(blockers)},
    )
    if blockers:
        return blockers
    if before_delete:
        before_delete()
    if user.image:
        user.image.delete(save=False)
    user.delete()
    return []
