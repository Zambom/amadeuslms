"""Permissões declaradas pelo núcleo."""

from django.utils.translation import gettext_lazy as _

from amadeus.access.catalog import register

register(
    "core.manage_settings",
    label=_("Alterar configurações do sistema"),
)
# Legado: com Security.maintence, só is_staff entrava (docs/legado/01, regra 9 de users).
register(
    "core.access_maintenance",
    label=_("Entrar durante o modo manutenção"),
)
