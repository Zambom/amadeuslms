from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class AccountsConfig(AppConfig):
    name = "amadeus.accounts"
    label = "accounts"
    verbose_name = _("Contas de usuário")

    def ready(self):
        from . import session  # noqa: F401  (registra o receiver de login)
