"""Garantia de que toda rota da API que altera dados é auditada (ou isenta, com motivo).

Cada view da API que aceita POST, PUT, PATCH ou DELETE herda `AuditCoverageMixin` e
declara, por ação:

    class UserViewSet(AuditCoverageMixin, viewsets.ModelViewSet):
        audit_events = {"create": "user/create/user", "destroy": "user/delete/user"}
        audit_exempt = {"some_action": "motivo da isenção"}

A chave é o nome da ação do ViewSet (`create`, `update`, `partial_update`, `destroy`
ou o nome da `@action`) ou, em `APIView`, o método HTTP em minúsculas (`post`).

Uma ação que responde com sucesso sem alterar nada chama `self.audit_noop()`.

Dois testes (`amadeus/audit/tests/test_coverage.py`) cuidam do resto:
1. percorrem as rotas de `/api/v1/` e falham se alguma rota mutável não declarar
   evento nem isenção (ou usar isenção sem motivo);
2. com `AUDIT_ENFORCE_COVERAGE` ligado (testes), uma chamada mutável bem-sucedida
   que declarou evento e **não** gravou esse evento levanta `AuditCoverageError`.
   Em produção a verificação fica desligada.
"""

from django.conf import settings
from rest_framework.permissions import SAFE_METHODS

from .models import ActionLog


class AuditCoverageError(AssertionError):
    """Ação da API declarou um evento de auditoria e não o gravou."""


class AuditCoverageMixin:
    audit_events: dict[str, str] = {}
    audit_exempt: dict[str, str] = {}

    def audit_noop(self) -> None:
        """A ação respondeu com sucesso mas não mudou nada (ex.: PATCH com os valores
        atuais). Dispensa o evento só nesta chamada."""
        self._audit_noop = True

    def _audit_key(self, request) -> str:
        action = getattr(self, "action", None)
        return action or request.method.lower()

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self._audit_noop = False
        self._audit_last_id = (
            ActionLog.objects.order_by("-id").values_list("id", flat=True).first() or 0
            if settings.AUDIT_ENFORCE_COVERAGE and request.method not in SAFE_METHODS
            else None
        )

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        last_id = getattr(self, "_audit_last_id", None)
        if last_id is not None and response.status_code < 400 and not self._audit_noop:
            key = self._audit_key(request)
            event = self.audit_events.get(key)
            if event:
                component, action, resource = event.split("/")
                recorded = ActionLog.objects.filter(
                    id__gt=last_id, component=component, action=action, resource=resource
                ).exists()
                if not recorded:
                    raise AuditCoverageError(
                        f"{type(self).__name__}.{key} declara {event!r} mas não registrou o evento"
                    )
        return response
