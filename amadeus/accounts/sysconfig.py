"""Configurações do sistema declaradas pelo módulo de contas.

Equivalem às flags de `security.Security` da v1, com nomes positivos
(docs/legado/01-nucleo-usuarios.md). Os padrões reproduzem o efeito da v1.
"""

from django import forms
from django.utils.translation import gettext_lazy as _

from amadeus.core.system_config import register

# v1: allow_register=False ("não permitir cadastro" desligado) -> cadastro permitido.
register(
    "accounts.allow_signup",
    forms.BooleanField(required=False),
    default=True,
    label=_("Permitir auto-cadastro de usuários"),
)
# v1: deny_email_change=True.
register(
    "accounts.allow_email_change",
    forms.BooleanField(required=False),
    default=False,
    label=_("Permitir que usuários alterem o e-mail de acesso"),
)
# v1: deny_socialname_change=True.
register(
    "accounts.allow_social_name_change",
    forms.BooleanField(required=False),
    default=False,
    label=_("Permitir que usuários alterem o nome social"),
)
# v1: SESSION_SECURITY_EXPIRE_AFTER = 3600 s (docs/legado/01-nucleo-usuarios.md, regra 20).
register(
    "accounts.session_idle_timeout",
    forms.IntegerField(min_value=5, max_value=1440),
    default=60,
    label=_("Encerrar a sessão após (minutos sem atividade)"),
    help_text=_("Limitado pela variável de ambiente SESSION_COOKIE_AGE."),
)
# v1: SESSION_SECURITY_WARN_AFTER = 3300 s, ou seja, aviso 5 min antes da expiração.
register(
    "accounts.session_warning_before",
    forms.IntegerField(min_value=1, max_value=60),
    default=5,
    label=_("Avisar antes da expiração (minutos)"),
    help_text=_(
        "Precisa ser menor que o tempo de inatividade; se não for, o aviso aparece 1 minuto antes."
    ),
)
