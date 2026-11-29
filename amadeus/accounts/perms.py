"""Permissões declaradas pelo módulo de contas."""

from django.utils.translation import gettext_lazy as _

from amadeus.access.catalog import register

register("accounts.view_users", label=_("Ver usuários"))
register(
    "accounts.manage_users",
    label=_("Criar, editar e excluir usuários"),
    help_text=_("Inclui ativar e desativar contas e redefinir senhas."),
)
# Legado: is_support (um único usuário). Agora qualquer papel pode conceder.
register(
    "support.attend",
    label=_("Atender pedidos de suporte"),
    help_text=_("Recebe as mensagens do botão 'Falar com o suporte'."),
)
