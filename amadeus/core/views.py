from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.exceptions import ValidationError
from django.db import connection
from django.http import JsonResponse
from django.urls import reverse_lazy
from django.utils.translation import gettext_lazy as _
from django.views.generic import FormView, TemplateView

from amadeus.audit.coverage import ViewAuditCoverageMixin, audit_view

from . import system_config
from .forms import SystemConfigForm


class HomeView(LoginRequiredMixin, TemplateView):
    template_name = "core/home.html"


class SystemConfigView(ViewAuditCoverageMixin, LoginRequiredMixin, UserPassesTestMixin, FormView):
    """Edição das configurações do sistema (permissão `core.manage_settings`)."""

    audit_events = {"post": "core/update/settings"}

    template_name = "core/system_config.html"
    form_class = SystemConfigForm
    success_url = reverse_lazy("core:system_config")

    def test_func(self):
        return self.request.user.has_perm("core.manage_settings")

    def form_valid(self, form):
        changes = form.changed_settings()
        before = system_config.all_values()
        if all(before[key] == value for key, value in changes.items()):
            self.audit_noop()  # nada mudou
        try:
            system_config.set_many(changes, user=self.request.user)
        except ValidationError as exc:
            for key, errors in exc.message_dict.items():
                form.add_error(key.replace(".", "__"), errors)
            return self.form_invalid(form)
        messages.success(self.request, _("Configurações salvas."))
        return super().form_valid(form)


@audit_view(safe_only=True)
def health(request):
    """Verificação de saúde usada pelo Docker/orquestrador."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception:
        return JsonResponse({"status": "error", "database": "unavailable"}, status=503)
    return JsonResponse({"status": "ok"})
