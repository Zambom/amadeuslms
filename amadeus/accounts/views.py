from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth import views as auth_views
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.translation import gettext_lazy as _
from django.views import View
from django.views.decorators.http import require_GET, require_POST
from django.views.generic import CreateView, DetailView, UpdateView

from amadeus.audit.coverage import ViewAuditCoverageMixin, audit_view
from amadeus.core import system_config

from . import events, session
from .forms import DeleteAccountForm, LoginForm, ProfileForm, SignupForm
from .services_deletion import delete_user, deletion_blockers


class LoginView(ViewAuditCoverageMixin, auth_views.LoginView):
    audit_events = {"post": "user/access/system"}  # sinal user_logged_in
    form_class = LoginForm
    template_name = "registration/login.html"
    redirect_authenticated_user = True


class LogoutView(ViewAuditCoverageMixin, auth_views.LogoutView):
    audit_events = {"post": "user/logout/system"}  # sinal user_logged_out


class PasswordResetView(ViewAuditCoverageMixin, auth_views.PasswordResetView):
    audit_exempt = {
        "post": "só envia o e-mail (e não revela se a conta existe); a troca é registrada "
        "em PasswordResetConfirmView"
    }


class SignupView(ViewAuditCoverageMixin, CreateView):
    audit_events = {"post": "user/signup/user"}
    form_class = SignupForm
    template_name = "accounts/signup.html"
    success_url = reverse_lazy("accounts:login")

    def dispatch(self, request, *args, **kwargs):
        if not system_config.get("accounts.allow_signup"):
            messages.warning(request, _("O auto-cadastro está desabilitado."))
            return redirect("accounts:login")
        if request.user.is_authenticated:
            return redirect("core:home")
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        response = super().form_valid(form)
        events.signed_up(self.object)
        messages.success(self.request, _("Usuário cadastrado com sucesso!"))
        return response


class ProfileView(LoginRequiredMixin, DetailView):
    template_name = "accounts/profile.html"
    context_object_name = "profile"

    def get_object(self, queryset=None):
        return self.request.user


class ProfileEditView(ViewAuditCoverageMixin, LoginRequiredMixin, UpdateView):
    audit_events = {"post": "user/edit_profile/user"}
    form_class = ProfileForm
    template_name = "accounts/profile_form.html"
    success_url = reverse_lazy("accounts:profile")

    def get_object(self, queryset=None):
        return self.request.user

    def form_valid(self, form):
        response = super().form_valid(form)
        events.profile_updated(self.request.user, channel="web", fields=form.changed_data)
        messages.success(self.request, _("Perfil atualizado com sucesso!"))
        return response


class PasswordChangeView(ViewAuditCoverageMixin, auth_views.PasswordChangeView):
    audit_events = {"post": "user/change_password/user"}
    template_name = "accounts/password_change.html"
    success_url = reverse_lazy("accounts:profile")

    def form_valid(self, form):
        response = super().form_valid(form)
        events.password_changed(self.request.user, channel="web")
        messages.success(self.request, _("Senha alterada com sucesso!"))
        return response


class PasswordResetConfirmView(ViewAuditCoverageMixin, auth_views.PasswordResetConfirmView):
    audit_events = {"post": "user/reset_password/user"}

    def form_valid(self, form):
        response = super().form_valid(form)
        events.password_reset(form.user, channel="web")
        return response


class DeleteAccountView(ViewAuditCoverageMixin, LoginRequiredMixin, View):
    audit_events = {"post": "user/remove_account/user"}
    template_name = "accounts/delete_account.html"

    def get(self, request):
        return self._render(DeleteAccountForm(request.user))

    def post(self, request):
        form = DeleteAccountForm(request.user, request.POST)
        if not form.is_valid():
            return self._render(form, status=400)
        blockers = delete_user(
            request.user, actor=request.user, before_delete=lambda: logout(request)
        )
        if blockers:
            return self._render(form, status=400)
        messages.success(request, _("Sua conta foi excluída."))
        return redirect("accounts:login")

    def _render(self, form, status=200):
        context = {"form": form, "blockers": deletion_blockers(self.request.user)}
        return render(self.request, self.template_name, context, status=status)


def _session_state(request, status=200):
    if not request.user.is_authenticated:
        return JsonResponse(
            {
                "authenticated": False,
                "expired": request.session_expired,
                "login_url": reverse("accounts:login"),
            },
            status=401,
        )
    return JsonResponse(
        {
            "authenticated": True,
            "remaining": session.remaining_seconds(request.session),
            "timeout": session.idle_timeout_seconds(),
            "warning": session.warning_seconds(),
        },
        status=status,
    )


@audit_view(safe_only=True)
@require_GET
def session_status(request):
    """Tempo restante da sessão. Não conta como atividade (ver `SessionIdleMiddleware`)."""
    return _session_state(request)


@audit_view(exempt={"post": "só renova a sessão; não altera dados"})
@require_POST
def session_renew(request):
    """Renova a sessão: botão "Continuar conectado" e atividade informada pela página.

    A renovação em si é feita pelo middleware, que registra a atividade em toda
    requisição autenticada (exceto a de consulta).
    """
    return _session_state(request)
