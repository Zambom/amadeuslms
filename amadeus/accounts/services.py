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


def audit_target(user) -> dict:
    """Identificação do usuário afetado para o registro de ações.

    Segue o padrão de contexto da v1 (`user_id`, `user_name`, `user_email`).
    """
    return {"user_id": user.pk, "user_name": user.display_name, "user_email": user.email}
