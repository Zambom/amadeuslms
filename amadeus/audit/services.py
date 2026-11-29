"""Gravação de registros de ação (auditoria).

Uso:

    from amadeus.audit import services as audit

    audit.record("user", "edit_profile", "user", actor=request.user)
    audit.record(
        "resources", "view", "pdf",
        actor=request.user,
        subject_id=subject.pk, topic_id=topic.pk, resource_id=pdf.pk, resource_type="pdf",
        context={"pdf_name": pdf.name},
    )

A taxonomia `component/action/resource` segue a da v1
(docs/legado/05-comunicacao-analytics.md, app `log`, regra 11) para que os
indicadores possam ser reproduzidos.
"""

import json
import logging
from collections.abc import Mapping
from typing import Any

from django.core.serializers.json import DjangoJSONEncoder
from django.db import DatabaseError, transaction

from .models import ActionLog

logger = logging.getLogger(__name__)

_FIELD_LIMIT = 50


def _json_safe(context: Mapping[str, Any] | None) -> dict[str, Any]:
    """Converte o contexto para tipos JSON (datas, UUID, Decimal viram texto)."""
    if not context:
        return {}
    return json.loads(json.dumps(dict(context), cls=DjangoJSONEncoder))


def record(
    component: str,
    action: str,
    resource: str,
    *,
    actor=None,
    context: Mapping[str, Any] | None = None,
    category_id: int | None = None,
    subject_id: int | None = None,
    topic_id: int | None = None,
    resource_id: int | None = None,
    resource_type: str = "",
) -> ActionLog | None:
    """Grava um registro de ação e o devolve.

    - `actor` anônimo ou `None` grava um evento de sistema (sem usuário).
    - Falha de banco ao gravar não interrompe a ação do usuário: o erro vai para o
      log da aplicação e a função devolve `None`. A gravação usa um savepoint, então
      a transação da requisição continua válida.
    - Se a transação da ação for desfeita, o registro também é (os dois ficam
      consistentes).
    """
    for name, value in (("component", component), ("action", action), ("resource", resource)):
        if not value or len(value) > _FIELD_LIMIT:
            raise ValueError(f"{name} deve ter de 1 a {_FIELD_LIMIT} caracteres: {value!r}")

    user = actor if getattr(actor, "is_authenticated", False) else None
    entry = ActionLog(
        actor=user,
        actor_email=getattr(user, "email", "") or "",
        actor_name=(getattr(user, "display_name", "") or "")[:200],
        component=component,
        action=action,
        resource=resource,
        category_id=category_id,
        subject_id=subject_id,
        topic_id=topic_id,
        resource_id=resource_id,
        resource_type=resource_type or "",
        context=_json_safe(context),
    )
    try:
        with transaction.atomic():
            entry.save()
    except DatabaseError:
        logger.exception("Falha ao gravar registro de auditoria %s", entry.event)
        return None
    return entry
