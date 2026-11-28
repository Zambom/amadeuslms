"""Registro declarativo de eventos de acesso e uso (ver, abrir, assistir...).

Para eventos de **uso** (`resources/view/pdf`, `subject/view/subject`), que não são
mudança de dados, a view declara o evento em vez de chamar `record` à mão::

    @audited("subject", "view", "subject", scope={"subject_id": "subject_id"})
    def subject_detail(request, subject_id): ...

    class PdfView(AuditedViewMixin, DetailView):
        audit_event = ("resources", "view", "pdf")
        audit_scope = {"subject_id": "subject_id", "resource_id": "pk"}
        audit_resource_type = "pdf"

Regras (corrigem os problemas do `log_decorator` da v1, docs/legado/05, app `log`):

- só registra depois que a view respondeu sem erro (status < 400) e para usuário
  autenticado; não há efeito colateral além do registro;
- o escopo (`subject_id`, `category_id`, `topic_id`, `resource_id`) vem dos argumentos
  da URL (`scope` mapeia coluna -> nome do argumento) ou de uma função
  `scope=lambda request, **kwargs: {...}`; `context` aceita o mesmo formato;
- argumento de URL ausente ou não numérico é ignorado, nunca derruba a view.

Mudanças de dados com intenção (cadastro, troca de senha...) não usam isto: registram
no serviço correspondente. Ver docs/arquitetura.md, seção "Registro de ações".
"""

from collections.abc import Callable, Mapping
from functools import wraps
from typing import Any

from .services import record

SCOPE_COLUMNS = ("category_id", "subject_id", "topic_id", "resource_id")

Scope = Mapping[str, str] | Callable[..., Mapping[str, Any]] | None


def _resolve(spec: Scope, request, kwargs) -> dict[str, Any]:
    if spec is None:
        return {}
    if callable(spec):
        return dict(spec(request, **kwargs))
    return {column: kwargs[arg] for column, arg in spec.items() if arg in kwargs}


def _scope_columns(values: Mapping[str, Any]) -> dict[str, int]:
    columns = {}
    for column in SCOPE_COLUMNS:
        raw = values.get(column)
        try:
            columns[column] = int(raw) if raw is not None else None
        except (TypeError, ValueError):
            columns[column] = None
    return {k: v for k, v in columns.items() if v is not None}


def record_view_event(
    request, response, kwargs, *, event, scope=None, context=None, resource_type=""
) -> None:
    """Grava o evento se a resposta foi bem-sucedida e o usuário está autenticado."""
    user = getattr(request, "user", None)
    if not getattr(user, "is_authenticated", False) or response.status_code >= 400:
        return
    component, action, resource = event
    record(
        component,
        action,
        resource,
        actor=user,
        resource_type=resource_type,
        context=_resolve(context, request, kwargs),
        **_scope_columns(_resolve(scope, request, kwargs)),
    )


def audited(
    component: str,
    action: str,
    resource: str,
    *,
    scope: Scope = None,
    context: Scope = None,
    resource_type: str = "",
):
    """Decorator para views de função (ou `method_decorator` em views de classe)."""

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            response = view(request, *args, **kwargs)
            record_view_event(
                request,
                response,
                kwargs,
                event=(component, action, resource),
                scope=scope,
                context=context,
                resource_type=resource_type,
            )
            return response

        return wrapper

    return decorator


class AuditedViewMixin:
    """Mixin para views de classe: declare `audit_event` (e, se houver, o escopo)."""

    audit_event: tuple[str, str, str] | None = None
    audit_scope: Scope = None
    audit_context: Scope = None
    audit_resource_type: str = ""
    audit_methods: tuple[str, ...] = ("GET",)

    def dispatch(self, request, *args, **kwargs):
        response = super().dispatch(request, *args, **kwargs)
        if self.audit_event and request.method in self.audit_methods:
            # Respostas lazy (TemplateResponse) já têm status_code; o registro não
            # depende de renderizar.
            record_view_event(
                request,
                response,
                kwargs,
                event=self.audit_event,
                scope=self.audit_scope,
                context=self.audit_context,
                resource_type=self.audit_resource_type,
            )
        return response
