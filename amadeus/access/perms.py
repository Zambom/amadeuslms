"""Permissões declaradas pelo app de papéis e permissões."""

from django.utils.translation import gettext_lazy as _

from .catalog import register

register(
    "access.manage_roles",
    label=_("Gerenciar papéis"),
    help_text=_("Criar, editar e remover papéis e as permissões de cada um."),
)
register(
    "access.assign_roles",
    label=_("Atribuir papéis"),
    help_text=_("Vincular e desvincular usuários de papéis."),
)
