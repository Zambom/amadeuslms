from django.core.cache import cache
from django.db import models
from django.utils.translation import gettext_lazy as _


class TimeStampedModel(models.Model):
    """Base abstrata com datas de criação e atualização."""

    created_at = models.DateTimeField(_("criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("atualizado em"), auto_now=True)

    class Meta:
        abstract = True


class SystemSettings(models.Model):
    """Configurações globais do sistema (registro único, id=1).

    Substitui o modelo legado `security.Security`. Os nomes dos campos agora
    descrevem o que é PERMITIDO (o legado usava `allow_register` com o sentido
    inverso de "não permitir cadastro"). Ver docs/legado/01-nucleo-usuarios.md.
    """

    CACHE_KEY = "core:system-settings"

    allow_signup = models.BooleanField(
        _("permitir auto-cadastro de usuários"),
        default=True,
    )
    maintenance_mode = models.BooleanField(
        _("modo manutenção"),
        default=False,
        help_text=_("Somente administradores conseguem entrar enquanto estiver ativo."),
    )
    allow_email_change = models.BooleanField(
        _("permitir que usuários alterem o e-mail de acesso"),
        default=False,
    )
    allow_social_name_change = models.BooleanField(
        _("permitir que usuários alterem o nome social"),
        default=False,
    )

    class Meta:
        verbose_name = _("configurações do sistema")
        verbose_name_plural = _("configurações do sistema")

    def __str__(self):
        return str(_("Configurações do sistema"))

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)
        cache.delete(self.CACHE_KEY)

    def delete(self, *args, **kwargs):  # registro único não pode ser removido
        return (0, {})

    @classmethod
    def load(cls) -> "SystemSettings":
        obj = cache.get(cls.CACHE_KEY)
        if obj is None:
            obj, _created = cls.objects.get_or_create(pk=1)
            cache.set(cls.CACHE_KEY, obj, timeout=300)
        return obj
