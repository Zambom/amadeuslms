"""Operações sobre papéis e vínculos, com as proteções e a auditoria.

Telas e API chamam só estas funções. Erros de regra levantam `AccessError` (um
`ValidationError` com `code`): `invalid`, `protected`, `in_use`, `last_admin`,
`duplicate`, `scope`.

Proteções (docs/arquitetura.md, "Papéis e permissões"):
- o papel Administrador (`grants_all`) não pode ser removido, ter permissões editadas
  nem ter os vínculos movidos, e o sistema nunca fica sem usuário ativo com ele;
- papel em uso não é removido: os vínculos precisam ser movidos antes (`reassign_role`);
- o escopo de um papel não muda depois de criado.
"""

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from amadeus.audit.services import record

from . import catalog, scopes
from .catalog import SYSTEM
from .models import Role, RoleAssignment

ADMIN_SLUG = "admin"
SUPPORT_SLUG = "support"
COMPONENT = "access"


class AccessError(ValidationError):
    pass


# Consultas -------------------------------------------------------------------


def admin_role() -> Role:
    return Role.objects.get(slug=ADMIN_SLUG)


def active_admin_ids(exclude_assignment=None) -> set[int]:
    qs = RoleAssignment.objects.filter(
        role__grants_all=True, scope_type=SYSTEM, user__is_active=True
    )
    if exclude_assignment is not None:
        qs = qs.exclude(pk=exclude_assignment.pk)
    return set(qs.values_list("user_id", flat=True))


def ensure_admin_remains(*, without_user=None) -> None:
    """Levanta `last_admin` se, sem `without_user`, não sobrar administrador ativo."""
    ids = active_admin_ids()
    if without_user is not None:
        ids.discard(without_user.pk)
    if not ids:
        raise AccessError(
            _("O sistema precisa de pelo menos um usuário ativo com o papel Administrador."),
            code="last_admin",
        )


def user_roles(user):
    return RoleAssignment.objects.filter(user=user).select_related("role")


# Validação ---------------------------------------------------------------------


def clean_permissions(scope: str, keys) -> list[str]:
    keys = sorted(set(keys or ()))
    unknown = [k for k in keys if not catalog.exists(k)]
    if unknown:
        raise AccessError(
            _("Permissões inexistentes: %(keys)s") % {"keys": ", ".join(unknown)}, code="invalid"
        )
    invalid = [k for k in keys if scope not in catalog.definition(k).scopes]
    if invalid:
        raise AccessError(
            _("Permissões que não valem no escopo %(scope)s: %(keys)s")
            % {"scope": scopes.get(scope).label, "keys": ", ".join(invalid)},
            code="scope",
        )
    return keys


def _role_context(role: Role, **extra) -> dict:
    return {"role_id": role.pk, "role_name": role.name, "scope": role.scope, **extra}


def _scope_object_label(scope_type: str, scope_id) -> str:
    return scope_type if scope_id is None else f"{scope_type}:{scope_id}"


# Papéis ------------------------------------------------------------------------


@transaction.atomic
def create_role(*, name, scope=SYSTEM, permissions=(), description="", slug="", actor=None):
    if not scopes.exists(scope):
        raise AccessError(_("Escopo inexistente: %(scope)s") % {"scope": scope}, code="scope")
    perms = clean_permissions(scope, permissions)
    slug = slug or slugify(name)[:100]
    if Role.objects.filter(slug=slug).exists() or Role.objects.filter(name__iexact=name).exists():
        raise AccessError(_("Já existe um papel com este nome."), code="duplicate")
    role = Role.objects.create(
        name=name, slug=slug, scope=scope, permissions=perms, description=description
    )
    record(COMPONENT, "create", "role", actor=actor, context=_role_context(role, permissions=perms))
    return role


@transaction.atomic
def update_role(role: Role, *, name=None, description=None, permissions=None, actor=None):
    role = Role.objects.select_for_update().get(pk=role.pk)
    changes: dict = {}
    if name is not None and name != role.name:
        if Role.objects.filter(name__iexact=name).exclude(pk=role.pk).exists():
            raise AccessError(_("Já existe um papel com este nome."), code="duplicate")
        changes["name"] = {"old": role.name, "new": name}
        role.name = name
    if description is not None and description != role.description:
        changes["description"] = True
        role.description = description
    if permissions is not None:
        perms = clean_permissions(role.scope, permissions)
        if role.grants_all:
            if perms:
                raise AccessError(
                    _("O papel Administrador já tem todas as permissões."), code="protected"
                )
        elif perms != sorted(role.permissions):
            old = set(role.permissions)
            changes["added"] = sorted(set(perms) - old)
            changes["removed"] = sorted(old - set(perms))
            role.permissions = perms
    if not changes:
        return role
    role.save()
    record(
        COMPONENT,
        "update",
        "role",
        actor=actor,
        context=_role_context(role, changes=changes, users=role.assignments.count()),
    )
    return role


@transaction.atomic
def delete_role(role: Role, *, actor=None) -> None:
    role = Role.objects.select_for_update().get(pk=role.pk)
    if role.is_protected or role.grants_all:
        raise AccessError(_("Este papel é do sistema e não pode ser removido."), code="protected")
    in_use = role.assignments.count()
    if in_use:
        raise AccessError(
            _("O papel tem %(n)d vínculo(s). Mova-os para outro papel antes de remover.")
            % {"n": in_use},
            code="in_use",
        )
    context = _role_context(role, permissions=role.permissions)
    role.delete()
    record(COMPONENT, "delete", "role", actor=actor, context=context)


@transaction.atomic
def reassign_role(role: Role, target: Role, *, actor=None) -> int:
    """Move todos os vínculos de `role` para `target` (mesmo escopo). Devolve quantos."""
    if role.pk == target.pk:
        raise AccessError(_("Escolha um papel diferente."), code="invalid")
    if role.grants_all:
        raise AccessError(
            _("Os vínculos do papel Administrador não podem ser movidos em bloco."),
            code="protected",
        )
    if role.scope != target.scope:
        raise AccessError(_("Os dois papéis precisam ter o mesmo escopo."), code="scope")
    moved = 0
    for assignment in role.assignments.select_for_update():
        exists = RoleAssignment.objects.filter(
            user_id=assignment.user_id,
            role=target,
            scope_type=assignment.scope_type,
            scope_id=assignment.scope_id,
        ).exists()
        if exists:
            assignment.delete()
        else:
            assignment.role = target
            assignment.save(update_fields=["role"])
        moved += 1
    record(
        COMPONENT,
        "reassign",
        "role",
        actor=actor,
        context=_role_context(role, target_id=target.pk, target_name=target.name, moved=moved),
    )
    return moved


# Vínculos ----------------------------------------------------------------------


def _scope_of_target(role: Role, obj):
    if role.scope == SYSTEM:
        if obj is not None:
            raise AccessError(_("Este papel vale para o sistema todo."), code="scope")
        return SYSTEM, None
    if obj is None:
        raise AccessError(
            _("Informe em qual %(scope)s o papel vale.")
            % {"scope": str(scopes.get(role.scope).label).lower()},
            code="scope",
        )
    scope = scopes.scope_of(obj)
    if scope.name != role.scope:
        raise AccessError(
            _("O papel vale em %(expected)s, não em %(got)s.")
            % {"expected": scopes.get(role.scope).label, "got": scope.label},
            code="scope",
        )
    return scope.name, obj.pk


def _assignment_context(assignment: RoleAssignment) -> dict:
    user = assignment.user
    return {
        "user_id": user.pk,
        "user_name": user.display_name,
        "user_email": user.email,
        "role_id": assignment.role_id,
        "role_name": assignment.role.name,
        "scope": _scope_object_label(assignment.scope_type, assignment.scope_id),
    }


def _scope_columns(scope_type: str, scope_id) -> dict:
    if scope_type in ("category", "subject"):
        return {f"{scope_type}_id": scope_id}
    return {}


@transaction.atomic
def assign_role(user, role: Role, obj=None, *, actor=None) -> RoleAssignment:
    scope_type, scope_id = _scope_of_target(role, obj)
    try:
        with transaction.atomic():
            assignment = RoleAssignment.objects.create(
                user=user,
                role=role,
                scope_type=scope_type,
                scope_id=scope_id,
                created_by=actor if getattr(actor, "is_authenticated", False) else None,
            )
    except IntegrityError:
        raise AccessError(
            _("O usuário já tem este papel neste escopo."), code="duplicate"
        ) from None
    record(
        COMPONENT,
        "assign",
        "assignment",
        actor=actor,
        context=_assignment_context(assignment),
        **_scope_columns(scope_type, scope_id),
    )
    return assignment


@transaction.atomic
def unassign(assignment: RoleAssignment, *, actor=None) -> None:
    assignment = (
        RoleAssignment.objects.select_for_update()
        .select_related("role", "user")
        .get(pk=assignment.pk)
    )
    is_admin = assignment.role.grants_all and assignment.scope_type == SYSTEM
    if (
        is_admin
        and assignment.user.is_active
        and not active_admin_ids(exclude_assignment=assignment)
    ):
        raise AccessError(
            _("O sistema precisa de pelo menos um usuário ativo com o papel Administrador."),
            code="last_admin",
        )
    context = _assignment_context(assignment)
    columns = _scope_columns(assignment.scope_type, assignment.scope_id)
    assignment.delete()
    record(COMPONENT, "unassign", "assignment", actor=actor, context=context, **columns)
