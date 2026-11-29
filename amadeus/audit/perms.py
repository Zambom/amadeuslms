"""Permissões declaradas pela auditoria."""

from django.utils.translation import gettext_lazy as _

from amadeus.access.catalog import register

register("audit.view", label=_("Consultar o registro de ações"))
