"""Telas de gestão de papéis e de usuários (HTMX + templates).

Toda alteração passa por `amadeus.access.services` ou pelos serviços de contas, que
aplicam as proteções e registram a auditoria. Cada tela declara o evento esperado
(`ViewAuditCoverageMixin`).
"""

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext_lazy as _
from django.views import View

from amadeus.accounts import events as account_events
from amadeus.accounts.services_deletion import delete_user, deletion_blockers
from amadeus.audit.coverage import ViewAuditCoverageMixin

from . import services
from .forms import AssignRoleForm, ReassignForm, RoleForm, UserForm
from .models import Role, RoleAssignment
from .services import AccessError

User = get_user_model()


class Perm(LoginRequiredMixin, PermissionRequiredMixin):
    raise_exception = True  # 403 para logado sem permissão


# Papéis ------------------------------------------------------------------------


class RoleListView(Perm, View):
    permission_required = "access.manage_roles"

    def get(self, request):
        roles = Role.objects.annotate(users=Count("assignments")).order_by("scope", "name")
        return render(request, "access/role_list.html", {"roles": roles})


class RoleFormView(ViewAuditCoverageMixin, Perm, View):
    permission_required = "access.manage_roles"
    audit_events = {"post": ("access/create/role", "access/update/role")}

    def get_role(self):
        pk = self.kwargs.get("pk")
        return get_object_or_404(Role, pk=pk) if pk else None

    def get(self, request, pk=None):
        role = self.get_role()
        form = RoleForm(
            role=role, initial={"scope": request.GET.get("scope")} if not role else None
        )
        template = "access/_role_permissions.html" if request.htmx else "access/role_form.html"
        return render(request, template, self._context(form, role))

    def post(self, request, pk=None):
        role = self.get_role()
        form = RoleForm(request.POST, role=role)
        if form.is_valid():
            data = form.cleaned_data
            try:
                if role is None:
                    role = services.create_role(
                        name=data["name"],
                        scope=data["scope"],
                        permissions=data["permissions"],
                        description=data["description"],
                        actor=request.user,
                    )
                    messages.success(request, _("Papel criado."))
                else:
                    before = role.updated_at
                    role = services.update_role(
                        role,
                        name=data["name"],
                        description=data["description"],
                        permissions=None if role.grants_all else data["permissions"],
                        actor=request.user,
                    )
                    if role.updated_at == before:
                        self.audit_noop()
                    messages.success(request, _("Papel atualizado."))
                return redirect("access:role_list")
            except AccessError as exc:
                form.add_error(None, exc.messages[0])
        return render(request, "access/role_form.html", self._context(form, role), status=400)

    def _context(self, form, role):
        members = []
        if role is not None:
            members = (
                RoleAssignment.objects.filter(role=role)
                .select_related("user")
                .order_by("user__first_name")
            )
        return {"form": form, "role": role, "members": members}


class RoleDeleteView(ViewAuditCoverageMixin, Perm, View):
    permission_required = "access.manage_roles"
    audit_events = {"post": ("access/delete/role", "access/reassign/role")}

    def get(self, request, pk):
        role = get_object_or_404(Role, pk=pk)
        return render(
            request, "access/role_delete.html", self._context(role, ReassignForm(role=role))
        )

    def post(self, request, pk):
        role = get_object_or_404(Role, pk=pk)
        form = ReassignForm(request.POST or None, role=role)
        try:
            if role.assignments.exists():
                if not form.is_valid():
                    return render(
                        request, "access/role_delete.html", self._context(role, form), status=400
                    )
                services.reassign_role(role, form.cleaned_data["target"], actor=request.user)
            services.delete_role(role, actor=request.user)
        except AccessError as exc:
            messages.error(request, exc.messages[0])
            return render(request, "access/role_delete.html", self._context(role, form), status=409)
        messages.success(request, _("Papel removido."))
        return redirect("access:role_list")

    def _context(self, role, form):
        return {"role": role, "form": form, "users": role.assignments.count()}


# Usuários ----------------------------------------------------------------------


class UserListView(Perm, View):
    permission_required = "accounts.view_users"

    def get(self, request):
        q = request.GET.get("q", "").strip()
        users = User.objects.prefetch_related("role_assignments__role").order_by(
            "social_name", "first_name", "last_name"
        )
        if q:
            users = users.filter(
                Q(email__icontains=q)
                | Q(first_name__icontains=q)
                | Q(last_name__icontains=q)
                | Q(social_name__icontains=q)
            )
        page = Paginator(users, 20).get_page(request.GET.get("page"))
        template = "access/_user_rows.html" if request.htmx else "access/user_list.html"
        return render(request, template, {"page": page, "q": q})


def render_user_page(request, target, *, form=None, assign_form=None, status=200):
    """Tela de edição do usuário (dados + papéis de sistema), usada também para
    mostrar erros das ações de papéis sem perder o contexto."""
    context = {
        "form": form or UserForm(instance=target),
        "target": target,
        "can_manage": request.user.has_perm("accounts.manage_users"),
    }
    if target is not None:
        context.update(
            assignments=RoleAssignment.objects.filter(user=target).select_related("role"),
            assign_form=assign_form or AssignRoleForm(user=target),
            can_assign=request.user.has_perm("access.assign_roles"),
        )
    return render(request, "access/user_form.html", context, status=status)


class UserFormView(ViewAuditCoverageMixin, Perm, View):
    """Cadastro (sem pk) e edição (com pk). Ver exige `accounts.view_users`; salvar,
    `accounts.manage_users`."""

    permission_required = "accounts.view_users"
    audit_events = {"post": ("user/create/user", "user/update/user")}

    def get_target(self):
        pk = self.kwargs.get("pk")
        return get_object_or_404(User, pk=pk) if pk else None

    def get(self, request, pk=None):
        target = self.get_target()
        if target is None and not request.user.has_perm("accounts.manage_users"):
            raise PermissionDenied
        return render_user_page(request, target)

    def post(self, request, pk=None):
        if not request.user.has_perm("accounts.manage_users"):
            raise PermissionDenied
        target = self.get_target()
        # Guardar antes: a validação do ModelForm já copia os dados para a instância.
        was_active = target is not None and target.is_active
        form = UserForm(request.POST, instance=target or User())
        deactivating = form.is_valid() and was_active and not form.cleaned_data["is_active"]
        if deactivating:
            try:
                services.ensure_admin_remains(without_user=target)
            except AccessError as exc:
                form.add_error("is_active", exc.messages[0])
        if not form.is_valid():
            return render_user_page(request, target, form=form, status=400)
        password_changed = bool(form.cleaned_data.get("password"))
        user = form.save()
        if target is None:
            account_events.user_created(request.user, user)
            messages.success(request, _("Usuário cadastrado."))
        else:
            account_events.user_updated(
                request.user, user, fields=form.changed_data, password_changed=password_changed
            )
            messages.success(request, _("Usuário atualizado."))
        return redirect("access:user_edit", pk=user.pk)


class UserAssignView(ViewAuditCoverageMixin, Perm, View):
    permission_required = "access.assign_roles"
    audit_events = {"post": "access/assign/assignment"}

    def post(self, request, pk):
        target = get_object_or_404(User, pk=pk)
        form = AssignRoleForm(request.POST, user=target)
        if not form.is_valid():
            return render_user_page(request, target, assign_form=form, status=400)
        try:
            services.assign_role(target, form.cleaned_data["role"], actor=request.user)
        except AccessError as exc:
            messages.error(request, exc.messages[0])
            return render_user_page(request, target, status=409)
        messages.success(request, _("Papel atribuído."))
        return redirect("access:user_edit", pk=pk)


class UserUnassignView(ViewAuditCoverageMixin, Perm, View):
    permission_required = "access.assign_roles"
    audit_events = {"post": "access/unassign/assignment"}

    def post(self, request, pk, assignment_pk):
        assignment = get_object_or_404(RoleAssignment, pk=assignment_pk, user_id=pk)
        try:
            services.unassign(assignment, actor=request.user)
        except AccessError as exc:
            messages.error(request, exc.messages[0])
            return render_user_page(request, assignment.user, status=409)
        messages.success(request, _("Papel removido do usuário."))
        return redirect("access:user_edit", pk=pk)


class UserDeleteView(ViewAuditCoverageMixin, Perm, View):
    permission_required = "accounts.manage_users"
    audit_events = {"post": "user/delete/user"}

    def get(self, request, pk):
        target = get_object_or_404(User, pk=pk)
        context = {"target": target, "blockers": deletion_blockers(target)}
        return render(request, "access/user_delete.html", context)

    def post(self, request, pk):
        target = get_object_or_404(User, pk=pk)
        if target.pk == request.user.pk:
            messages.error(request, _("Para excluir a própria conta, use a tela do seu perfil."))
            context = {"target": target, "blockers": deletion_blockers(target)}
            return render(request, "access/user_delete.html", context, status=400)
        blockers = delete_user(target, actor=request.user)
        if blockers:
            context = {"target": target, "blockers": blockers}
            return render(request, "access/user_delete.html", context, status=409)
        messages.success(request, _("Usuário excluído."))
        return redirect("access:user_list")
