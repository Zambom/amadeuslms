"""Expiração de sessão por inatividade, com aviso em tela.

Legado (docs/legado/01-nucleo-usuarios.md, regras 14 e 20): aviso após 55 min sem
atividade, expiração após 60 min e encerramento ao fechar o navegador, feitos na v1
pelo `django-session-security`. Na v2:

- o servidor guarda na sessão o horário da última atividade e é quem decide a
  expiração (`SessionIdleMiddleware`);
- a página (`static/js/session-timeout.js`) mostra o aviso e informa a atividade do
  usuário (teclado, mouse, rolagem) ao servidor no máximo uma vez por minuto, como a
  v1, que considerava essa atividade mesmo sem requisições;
- a expiração grava `user/session_expired/system`, separado do logout voluntário
  (na v1 era `user/logout/system` com `condition=session_expire`).
"""

import math
import time
from datetime import UTC, datetime

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.models import AnonymousUser
from django.contrib.auth.signals import user_logged_in
from django.dispatch import receiver
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from amadeus.audit.services import record
from amadeus.core import system_config

LAST_ACTIVITY_KEY = "_last_activity"
EXPIRED_MESSAGE = _("Sua sessão expirou por inatividade. Entre novamente.")


def idle_timeout_seconds() -> int:
    """Tempo de inatividade configurado, limitado pela validade do cookie de sessão."""
    configured = system_config.get("accounts.session_idle_timeout") * 60
    return min(configured, settings.SESSION_COOKIE_AGE)


def warning_seconds() -> int:
    timeout = idle_timeout_seconds()
    warning = system_config.get("accounts.session_warning_before") * 60
    return warning if warning < timeout else min(60, timeout // 2)


def remaining_seconds(session, now: float | None = None) -> int:
    last = session.get(LAST_ACTIVITY_KEY)
    if last is None:
        return idle_timeout_seconds()
    now = time.time() if now is None else now
    # Arredonda para cima: enquanto a sessão vale, o restante nunca chega a 0.
    return max(0, math.ceil(last + idle_timeout_seconds() - now))


def touch(session, now: float | None = None) -> None:
    session[LAST_ACTIVITY_KEY] = time.time() if now is None else now


def _iso(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, tz=UTC).isoformat()


@receiver(user_logged_in, dispatch_uid="accounts_session_touch_on_login")
def _touch_on_login(sender, request, user, **kwargs):
    if request is not None and hasattr(request, "session"):
        touch(request.session)


class SessionIdleMiddleware:
    """Encerra sessões inativas e registra a última atividade.

    Fica depois de `AuthenticationMiddleware` e `MessageMiddleware`. Só atua em
    requisições autenticadas por sessão: chamadas com token da API não passam por
    aqui (a autenticação do DRF acontece na view).
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.session_expired = False
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            now = time.time()
            last = request.session.get(LAST_ACTIVITY_KEY)
            timeout = idle_timeout_seconds()
            if last is not None and now - last >= timeout:
                self._expire(request, user, last, timeout)
            elif request.path != reverse("accounts:session_status"):
                # Consultar o tempo restante não conta como atividade.
                touch(request.session, now)
        return self.get_response(request)

    @staticmethod
    def _expire(request, user, last: float, timeout: int) -> None:
        record(
            "user",
            "session_expired",
            "system",
            actor=user,
            context={
                "last_activity": _iso(last),
                "expired_at": _iso(last + timeout),
                "idle_timeout_minutes": timeout // 60,
            },
        )
        # `flush` em vez de `logout()`: não dispara `user_logged_out`, para a
        # expiração não ser registrada também como logout voluntário.
        request.session.flush()
        request.user = AnonymousUser()
        request.session_expired = True
        messages.warning(request, EXPIRED_MESSAGE)
