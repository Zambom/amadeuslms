"""Usuário da requisição atual, para quem não tem acesso à requisição (sinais de modelo)."""

from contextvars import ContextVar

_actor: ContextVar = ContextVar("audit_actor", default=None)


def current_actor():
    """Usuário autenticado da requisição em andamento, ou `None` (tarefas, comandos)."""
    user = _actor.get()
    return user if getattr(user, "is_authenticated", False) else None


def set_actor(user):
    return _actor.set(user)


def reset_actor(token) -> None:
    _actor.reset(token)
