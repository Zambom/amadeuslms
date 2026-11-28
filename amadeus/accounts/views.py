from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth import views as auth_views
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.utils.translation import gettext_lazy as _
from django.views import View
from django.views.generic import CreateView, DetailView, UpdateView

from amadeus.core import system_config

from .forms import DeleteAccountForm, LoginForm, ProfileForm, SignupForm
from .services_deletion import deletion_blockers


class LoginView(auth_views.LoginView):
    form_class = LoginForm
    template_name = "registration/login.html"
    redirect_authenticated_user = True


class SignupView(CreateView):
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
        messages.success(self.request, _("Usuário cadastrado com sucesso!"))
        return response


class ProfileView(LoginRequiredMixin, DetailView):
    template_name = "accounts/profile.html"
    context_object_name = "profile"

    def get_object(self, queryset=None):
        return self.request.user


class ProfileEditView(LoginRequiredMixin, UpdateView):
    form_class = ProfileForm
    template_name = "accounts/profile_form.html"
    success_url = reverse_lazy("accounts:profile")

    def get_object(self, queryset=None):
        return self.request.user

    def form_valid(self, form):
        messages.success(self.request, _("Perfil atualizado com sucesso!"))
        return super().form_valid(form)


class PasswordChangeView(auth_views.PasswordChangeView):
    template_name = "accounts/password_change.html"
    success_url = reverse_lazy("accounts:profile")

    def form_valid(self, form):
        messages.success(self.request, _("Senha alterada com sucesso!"))
        return super().form_valid(form)


class DeleteAccountView(LoginRequiredMixin, View):
    template_name = "accounts/delete_account.html"

    def get(self, request):
        return self._render(DeleteAccountForm(request.user))

    def post(self, request):
        form = DeleteAccountForm(request.user, request.POST)
        blockers = deletion_blockers(request.user)
        if blockers or not form.is_valid():
            return self._render(form, status=400)
        user = request.user
        logout(request)
        if user.image:
            user.image.delete(save=False)
        user.delete()
        messages.success(request, _("Sua conta foi excluída."))
        return redirect("accounts:login")

    def _render(self, form, status=200):
        context = {"form": form, "blockers": deletion_blockers(self.request.user)}
        return render(self.request, self.template_name, context, status=status)
