from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .catalog import SYSTEM


class Role(models.Model):
    """Papel configurável: um conjunto de permissões do catálogo válido num tipo de escopo.

    Os papéis padrão vêm de migração de dados (Administrador e Suporte nesta etapa;
    Coordenador, Professor e Estudante com a estrutura acadêmica). Altere e consulte
    por `amadeus.access.services`, que aplica as proteções e registra a auditoria.
    """

    name = models.CharField(_("nome"), max_length=100, unique=True)
    slug = models.SlugField(_("identificador"), max_length=100, unique=True)
    description = models.TextField(_("descrição"), blank=True)
    scope = models.CharField(_("escopo"), max_length=30, default=SYSTEM)
    permissions = models.JSONField(_("permissões"), default=list, blank=True)
    grants_all = models.BooleanField(
        _("concede todas as permissões"),
        default=False,
        help_text=_("Só o papel Administrador: inclui permissões criadas no futuro."),
    )
    is_protected = models.BooleanField(
        _("protegido"),
        default=False,
        help_text=_("Papel do sistema: não pode ser removido nem trocar de escopo."),
    )
    created_at = models.DateTimeField(_("criado em"), default=timezone.now, editable=False)
    updated_at = models.DateTimeField(_("atualizado em"), auto_now=True)

    class Meta:
        verbose_name = _("papel")
        verbose_name_plural = _("papéis")
        ordering = ["scope", "name"]

    def __str__(self):
        return self.name

    @property
    def scope_label(self) -> str:
        from . import scopes

        return str(scopes.get(self.scope).label) if scopes.exists(self.scope) else self.scope

    def grants(self, key: str) -> bool:
        return self.grants_all or key in self.permissions


class RoleAssignment(models.Model):
    """Vínculo: um usuário tem um papel num escopo (vazio = sistema)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("usuário"),
        on_delete=models.CASCADE,
        related_name="role_assignments",
    )
    role = models.ForeignKey(
        Role, verbose_name=_("papel"), on_delete=models.PROTECT, related_name="assignments"
    )
    scope_type = models.CharField(_("tipo de escopo"), max_length=30, default=SYSTEM)
    scope_id = models.PositiveBigIntegerField(_("escopo"), null=True, blank=True)
    created_at = models.DateTimeField(_("criado em"), default=timezone.now, editable=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("criado por"),
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    class Meta:
        verbose_name = _("vínculo")
        verbose_name_plural = _("vínculos")
        ordering = ["scope_type", "scope_id", "role__name"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "role", "scope_type", "scope_id"],
                nulls_distinct=False,
                name="access_assignment_unique",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(scope_type=SYSTEM, scope_id__isnull=True)
                    | (~models.Q(scope_type=SYSTEM) & models.Q(scope_id__isnull=False))
                ),
                name="access_assignment_scope_consistent",
            ),
        ]
        indexes = [models.Index(fields=["scope_type", "scope_id"], name="access_assign_scope_idx")]

    def __str__(self):
        where = self.scope_type if self.scope_id is None else f"{self.scope_type}:{self.scope_id}"
        return f"{self.user} - {self.role} ({where})"
