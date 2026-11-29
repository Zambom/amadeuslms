"""Eventos registrados por sinais: login, logout e configurações do sistema.

Legado (docs/legado/01-nucleo-usuarios.md, regras 12 e 13): `user/access/system`
no login e `user/logout/system` no logout.
"""

from django.contrib.auth.signals import user_logged_in, user_logged_out
from django.dispatch import receiver

from amadeus.core.system_config import settings_changed

from .services import record


@receiver(user_logged_in, dispatch_uid="audit_user_logged_in")
def _on_login(sender, request, user, **kwargs):
    record("user", "access", "system", actor=user, context={"channel": "web"})


@receiver(user_logged_out, dispatch_uid="audit_user_logged_out")
def _on_logout(sender, request, user, **kwargs):
    if user is not None:
        record("user", "logout", "system", actor=user, context={"channel": "web"})


@receiver(settings_changed, dispatch_uid="audit_settings_changed")
def _on_settings_changed(sender, changes, user, **kwargs):
    record("core", "update", "settings", actor=user, context={"changes": changes})
