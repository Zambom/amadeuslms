from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from amadeus.core import system_config

MAINTENANCE_MESSAGE = _("Sistema em manutenção. Tente novamente mais tarde.")


def ensure_can_login(user) -> None:
    """Regras de negócio aplicadas a todo login (web e API).

    - Em modo manutenção, só entra quem tem `core.access_maintenance` (v1: is_staff).
    """
    if system_config.get("core.maintenance_mode") and not user.has_perm("core.access_maintenance"):
        raise ValidationError(MAINTENANCE_MESSAGE, code="maintenance")


def support_attendants():
    """Usuários ativos que recebem os pedidos de suporte (permissão `support.attend`).

    Legado: um único `is_support` (docs/legado/01, regras 33 e 34). Agora qualquer
    papel pode conceder a permissão, com vários atendentes (mudança 15), mas só de forma
    explícita: o Administrador não entra na fila automaticamente (mudança 26).
    """
    from amadeus.access.resolver import users_with_perm

    return users_with_perm("support.attend")
