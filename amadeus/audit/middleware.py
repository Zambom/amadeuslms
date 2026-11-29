from .context import reset_actor, set_actor


class AuditActorMiddleware:
    """Disponibiliza o usuário da requisição para os sinais de modelo (`registry.py`).

    Deve ficar depois de `AuthenticationMiddleware`. Não faz consulta própria: o
    usuário é resolvido de forma preguiçosa, só se algum registro precisar dele.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        token = set_actor(getattr(request, "user", None))
        try:
            return self.get_response(request)
        finally:
            reset_actor(token)
