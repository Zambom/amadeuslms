from . import session


def session_timeout(request):
    """Tempos da sessão para o aviso de expiração (só para usuários autenticados)."""
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {}
    return {
        "session_timeout": session.idle_timeout_seconds(),
        "session_warning": session.warning_seconds(),
    }
