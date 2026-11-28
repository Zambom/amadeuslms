"""Configurações do sistema declaradas pelo núcleo."""

from django import forms
from django.utils.translation import gettext_lazy as _

from .system_config import register

# Legado: security.Security.maintence (docs/legado/01-nucleo-usuarios.md, regra 9 de users).
register(
    "core.maintenance_mode",
    forms.BooleanField(required=False),
    default=False,
    label=_("Modo manutenção"),
    help_text=_("Somente administradores conseguem entrar enquanto estiver ativo."),
)
