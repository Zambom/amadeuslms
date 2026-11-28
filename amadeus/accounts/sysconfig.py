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
