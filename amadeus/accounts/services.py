from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from amadeus.core import system_config

MAINTENANCE_MESSAGE = _("Sistema em manutenção. Tente novamente mais tarde.")


def ensure_can_login(user) -> None:
    """Regras de negócio aplicadas a todo login (web e API).

    - Em modo manutenção, somente administradores entram.
    """
    if system_config.get("core.maintenance_mode") and not user.is_staff:
        raise ValidationError(MAINTENANCE_MESSAGE, code="maintenance")


def designate_support(user, *, actor):
    """Define `user` como o único usuário de suporte e registra o evento."""
    from amadeus.audit.services import record

    from .events import COMPONENT, target

    user.make_support()
    record(COMPONENT, "make_support", "user", actor=actor, context=target(user))
