from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class TimeStampedModel(models.Model):
    """Base abstrata com datas de criação e atualização."""

    created_at = models.DateTimeField(_("criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("atualizado em"), auto_now=True)

    class Meta:
        abstract = True


class Setting(models.Model):
    """Valor de uma configuração do sistema (armazenamento chave-valor).

    Guarda só o que foi alterado em relação ao padrão. Tipo, padrão, rótulo e
    validação vêm do catálogo declarado em código (`<app>/sysconfig.py`).
    Leia e grave sempre por `amadeus.core.system_config`, nunca direto no modelo.
    """

    key = models.CharField(_("chave"), max_length=100, unique=True)
    value = models.JSONField(_("valor"))
    updated_at = models.DateTimeField(_("atualizado em"), auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("atualizado por"),
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    class Meta:
        verbose_name = _("configuração do sistema")
        verbose_name_plural = _("configurações do sistema")
        ordering = ["key"]

    def __str__(self):
        return self.key
