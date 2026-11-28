"""Configurações do sistema declaradas pela auditoria."""

from django import forms
from django.utils.translation import gettext_lazy as _

from amadeus.core.system_config import register

register(
    "audit.retention_days",
    forms.IntegerField(min_value=0, max_value=36500),
    default=0,
    label=_("Guardar registros de ações por (dias)"),
    help_text=_(
        "Registros mais antigos são apagados pelo comando purge_audit_logs. "
        "0 guarda para sempre, como na versão anterior."
    ),
)
