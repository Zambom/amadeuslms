"""Garantia de que toda rota da API que altera dados é auditada (ou isenta, com motivo).

Cada view da API que aceita POST, PUT, PATCH ou DELETE herda `AuditCoverageMixin` e
declara, por ação:

    class UserViewSet(AuditCoverageMixin, viewsets.ModelViewSet):
        audit_events = {"create": "user/create/user", "destroy": "user/delete/user"}
        audit_exempt = {"some_action": "motivo da isenção"}

A chave é o nome da ação do ViewSet (`create`, `update`, `partial_update`, `destroy`
ou o nome da `@action`) ou, em `APIView`, o método HTTP em minúsculas (`post`).

Uma ação que responde com sucesso sem alterar nada chama `self.audit_noop()`.

As views de tela seguem o mesmo contrato com `ViewAuditCoverageMixin` (classes) ou
`@audit_view` (funções); ver abaixo.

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


# Views de tela (Django) -----------------------------------------------------------

MUTATING = ("post", "put", "patch", "delete")


def _declared(events) -> tuple[str, ...]:
    if not events:
        return ()
    return (events,) if isinstance(events, str) else tuple(events)


def _check_recorded(name: str, key: str, events, last_id: int) -> None:
    accepted = _declared(events)
    if not accepted:
        return
    for event in accepted:
        component, action, resource = event.split("/")
        if ActionLog.objects.filter(
            id__gt=last_id, component=component, action=action, resource=resource
        ).exists():
            return
    raise AuditCoverageError(f"{name}.{key} declara {accepted!r} mas não registrou nenhum")


def _last_log_id() -> int:
    return ActionLog.objects.order_by("-id").values_list("id", flat=True).first() or 0


class ViewAuditCoverageMixin:
    """Equivalente de `AuditCoverageMixin` para views de tela (classes do Django).

    `audit_events` e `audit_exempt` são indexados pelo método HTTP em minúsculas. O
    valor de `audit_events` pode ser um evento ou uma tupla de eventos aceitos (basta
    um). A verificação vale quando a resposta é um redirecionamento (3xx), o padrão
    das telas depois de salvar com sucesso; formulário inválido volta 200 ou 400 e não
    é verificado. Uma ação que não muda nada chama `self.audit_noop()`.
    """

    audit_events: dict = {}
    audit_exempt: dict[str, str] = {}

    def audit_noop(self) -> None:
        self._audit_noop = True

    @classmethod
    def audit_declaration(cls, method: str):
        """Evento declarado para o método. As views de formulário do Django tratam PUT
        como POST (`ProcessFormView.put`), então PUT herda a declaração de POST."""
        if method == "put" and "put" not in cls.audit_events and "put" not in cls.audit_exempt:
            return cls.audit_events.get("post")
        return cls.audit_events.get(method)

    @classmethod
    def audit_exemption(cls, method: str):
        if method == "put" and "put" not in cls.audit_events and "put" not in cls.audit_exempt:
            return cls.audit_exempt.get("post")
        return cls.audit_exempt.get(method)

    def dispatch(self, request, *args, **kwargs):
        self._audit_noop = False
        method = request.method.lower()
        enforce = settings.AUDIT_ENFORCE_COVERAGE and method in MUTATING
        last_id = _last_log_id() if enforce else None
        response = super().dispatch(request, *args, **kwargs)
        if enforce and 300 <= response.status_code < 400 and not self._audit_noop:
            _check_recorded(type(self).__name__, method, self.audit_declaration(method), last_id)
        return response


def audit_view(*, events=None, exempt=None, safe_only: bool = False):
    """Declaração de auditoria para views de função.

    `safe_only=True` para views que só aceitam GET/HEAD. Nas demais, declare `events`
    (`{"post": "comp/acao/recurso"}`) ou `exempt` (`{"post": "motivo"}`).
    """

    def decorator(view):
        view.audit_events = dict(events or {})
        view.audit_exempt = dict(exempt or {})
        view.audit_safe_only = safe_only
        return view

    return decorator
