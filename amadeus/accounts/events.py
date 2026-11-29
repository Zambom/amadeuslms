"""Eventos de auditoria de contas.

Único lugar com a taxonomia (`component/action/resource`) e o contexto dos eventos de
usuário. A tela e a API chamam estas funções, então o mesmo fato é sempre registrado do
mesmo jeito (a gravação em si fica em `amadeus.audit.services.record`).

Operações com regra de negócio própria (excluir conta, designar suporte) registram
dentro do serviço correspondente, em `services.py` e `services_deletion.py`.
Legado: docs/legado/01-nucleo-usuarios.md, regras 12, 13, 21, 22, 26, 27 e 32.
"""

from amadeus.audit.services import record

COMPONENT = "user"


def target(user) -> dict:
    """Identificação do usuário afetado, no padrão de contexto da v1 (`user_*`)."""
    return {"user_id": user.pk, "user_name": user.display_name, "user_email": user.email}


def signed_up(user):
    return record(COMPONENT, "signup", "user", actor=user, context=target(user))


def token_issued(user):
    return record(COMPONENT, "access", "system", actor=user, context={"channel": "api"})


def profile_updated(user, *, channel: str, fields):
    return record(
        COMPONENT,
        "edit_profile",
        "user",
        actor=user,
        context={"channel": channel, "fields": sorted(fields)},
    )


def password_changed(user, *, channel: str):
    return record(COMPONENT, "change_password", "user", actor=user, context={"channel": channel})


def password_reset(user, *, channel: str):
    return record(COMPONENT, "reset_password", "user", actor=user, context={"channel": channel})


def user_created(actor, user):
    return record(COMPONENT, "create", "user", actor=actor, context=target(user))


def user_updated(actor, user, *, fields, password_changed: bool):
    return record(
        COMPONENT,
        "update",
        "user",
        actor=actor,
        context={
            **target(user),
            "fields": sorted(set(fields) - {"password"}),
            "password_changed": password_changed,
        },
    )
