from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.exceptions import ValidationError
from django.db import connection
from django.http import JsonResponse
from django.urls import reverse_lazy
from django.utils.translation import gettext_lazy as _
from django.views.generic import FormView, TemplateView

from . import system_config
from .forms import SystemConfigForm


class HomeView(LoginRequiredMixin, TemplateView):
    template_name = "core/home.html"


class SystemConfigView(LoginRequiredMixin, UserPassesTestMixin, FormView):
    """Edição das configurações do sistema (somente administradores)."""

    template_name = "core/system_config.html"
    form_class = SystemConfigForm
    success_url = reverse_lazy("core:system_config")

    def test_func(self):
        return self.request.user.is_staff

    def form_valid(self, form):
        try:
            system_config.set_many(form.changed_settings(), user=self.request.user)
        except ValidationError as exc:
            for key, errors in exc.message_dict.items():
                form.add_error(key.replace(".", "__"), errors)
            return self.form_invalid(form)
        messages.success(self.request, _("Configurações salvas."))
        return super().form_valid(form)


def health(request):
    """Verificação de saúde usada pelo Docker/orquestrador."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception:
        return JsonResponse({"status": "error", "database": "unavailable"}, status=503)
    return JsonResponse({"status": "ok"})
