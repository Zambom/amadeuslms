class AccessBackend:
    """Liga o catálogo ao `user.has_perm` do Django.

    `user.has_perm("core.manage_settings")` e `user.has_perm("subjects.edit", subject)`
    passam a consultar papéis e vínculos. Também funciona nos templates com a variável
    `perms` do Django (`{% if perms.core.manage_settings %}`), que checa o sistema.
    Permissões fora do catálogo (as de modelo do Django admin) ficam com o ModelBackend.

    Atenção: o `User.has_perm` do Django devolve True para qualquer superusuário antes de
    consultar os backends. Para permissões de designação (ex.: `support.attend`), que o
    superusuário não recebe automaticamente, consulte `resolver.has_perm` ou
    `resolver.users_with_perm` diretamente.
    """

    def authenticate(self, request, **credentials):
        return None

    def has_perm(self, user_obj, perm, obj=None):
        from . import catalog, resolver

        if not catalog.exists(perm):
            return False
        return resolver.has_perm(user_obj, perm, obj)

    def has_module_perms(self, user_obj, app_label):
        from . import catalog, resolver

        return any(
            resolver.has_perm_anywhere(user_obj, d.key)
            for d in catalog.definitions()
            if d.group == app_label
        )
