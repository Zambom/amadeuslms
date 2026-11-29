from django.apps import AppConfig
from django.utils.module_loading import autodiscover_modules
from django.utils.translation import gettext_lazy as _


class AccessConfig(AppConfig):
    name = "amadeus.access"
    label = "access"
    verbose_name = _("Papéis e permissões")

    def ready(self):
        # Catálogo de permissões declarado em `<app>/perms.py`.
        autodiscover_modules("perms")
        from . import signals  # noqa: F401
