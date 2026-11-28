from django.apps import AppConfig
from django.utils.module_loading import autodiscover_modules
from django.utils.translation import gettext_lazy as _


class CoreConfig(AppConfig):
    name = "amadeus.core"
    label = "core"
    verbose_name = _("Núcleo")

    def ready(self):
        # Carrega o catálogo de configurações declarado em `<app>/sysconfig.py`.
        autodiscover_modules("sysconfig")
