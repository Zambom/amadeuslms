"""Auditoria de CRUD de modelos simples, por sinais, com adesão explícita.

Para cadastros sem regra própria, em vez de escrever `record` em cada view::

    # amadeus/<app>/audit.py   (carregado na inicialização)
    from amadeus.audit import registry
    registry.register_model(Tag, component="tags", resource="tag", fields=["name"])

Cada gravação vira `<component>/create|update|delete/<resource>` com `object_id`,
`object` (texto do objeto) e, no update, `fields` com os campos que mudaram.

- Só modelos registrados são auditados, e só os campos listados (nunca liste senha ou
  token). Com `values=True`, o update traz também `old`/`new` de cada campo.
- O usuário vem da requisição (`AuditActorMiddleware`); fora dela (comando, tarefa) o
  evento fica sem usuário.
- Limite conhecido do Django: `queryset.update()` e `bulk_create()` não disparam
  sinais e não são registrados. Operações em lote relevantes registram à parte.
- Mudanças de dados **com intenção** (excluir conta, trocar senha) não entram aqui:
  registram no serviço, com contexto próprio.
"""

from dataclasses import dataclass

from django.db.models.signals import post_delete, post_save, pre_save

from .context import current_actor
from .services import record


@dataclass(frozen=True)
class Registration:
    model: type
    component: str
    resource: str
    fields: tuple[str, ...]
    values: bool
    scope: dict[str, str]


_registrations: dict[type, Registration] = {}


def register_model(
    model, *, component: str, resource: str, fields, values: bool = False, scope=None
) -> None:
    """Passa a auditar create/update/delete do modelo.

    `scope` mapeia colunas do registro para atributos do objeto, por exemplo
    `{"subject_id": "subject_id"}`.
    """
    if model in _registrations:
        raise ValueError(f"Modelo já registrado para auditoria: {model.__name__}")
    unknown = [f for f in fields if not _has_field(model, f)]
    if unknown:
        raise ValueError(f"Campos inexistentes em {model.__name__}: {unknown}")
    _registrations[model] = Registration(
        model, component, resource, tuple(fields), values, dict(scope or {})
    )
    uid = f"audit_{model._meta.label_lower}"
    pre_save.connect(_pre_save, sender=model, dispatch_uid=f"{uid}_pre")
    post_save.connect(_post_save, sender=model, dispatch_uid=f"{uid}_post")
    post_delete.connect(_post_delete, sender=model, dispatch_uid=f"{uid}_del")


def unregister_model(model) -> None:
    """Remove a adesão (usado em testes)."""
    if _registrations.pop(model, None) is None:
        return
    uid = f"audit_{model._meta.label_lower}"
    pre_save.disconnect(sender=model, dispatch_uid=f"{uid}_pre")
    post_save.disconnect(sender=model, dispatch_uid=f"{uid}_post")
    post_delete.disconnect(sender=model, dispatch_uid=f"{uid}_del")


def registrations() -> list[Registration]:
    return list(_registrations.values())


def _has_field(model, name: str) -> bool:
    try:
        model._meta.get_field(name)
    except Exception:
        return False
    return True


def _snapshot(instance, reg: Registration) -> dict:
    return {name: getattr(instance, name) for name in reg.fields}


def _columns(instance, reg: Registration) -> dict:
    columns = {}
    for column, attr in reg.scope.items():
        value = getattr(instance, attr, None)
        if value is not None:
            columns[column] = value
    return columns


def _base_context(instance) -> dict:
    return {"object_id": instance.pk, "object": str(instance)[:200]}


def _pre_save(sender, instance, **kwargs):
    reg = _registrations[sender]
    before = None
    if instance.pk is not None and not kwargs.get("raw"):
        old = sender._default_manager.filter(pk=instance.pk).first()
        before = _snapshot(old, reg) if old else None
    instance._audit_before = before


def _post_save(sender, instance, created, **kwargs):
    reg = _registrations[sender]
    if kwargs.get("raw"):
        return
    context = _base_context(instance)
    if created:
        action = "create"
    else:
        before = getattr(instance, "_audit_before", None) or {}
        after = _snapshot(instance, reg)
        changed = sorted(name for name in reg.fields if before.get(name) != after[name])
        if not changed:
            return
        action = "update"
        context["fields"] = changed
        if reg.values:
            context["changes"] = {
                name: {"old": _plain(before.get(name)), "new": _plain(after[name])}
                for name in changed
            }
    record(
        reg.component,
        action,
        reg.resource,
        actor=current_actor(),
        context=context,
        **_columns(instance, reg),
    )


def _post_delete(sender, instance, **kwargs):
    reg = _registrations[sender]
    record(
        reg.component,
        "delete",
        reg.resource,
        actor=current_actor(),
        context=_base_context(instance),
        **_columns(instance, reg),
    )


def _plain(value):
    return value if isinstance(value, str | int | float | bool | type(None)) else str(value)
