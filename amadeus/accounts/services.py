from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from amadeus.core.models import SystemSettings

MAINTENANCE_MESSAGE = _("Sistema em manutenção. Tente novamente mais tarde.")


def ensure_can_login(user) -> None:
    """Regras de negócio aplicadas a todo login (web e API).

    - Em modo manutenção, somente administradores entram.
    """
    if SystemSettings.load().maintenance_mode and not user.is_staff:
        raise ValidationError(MAINTENANCE_MESSAGE, code="maintenance")
