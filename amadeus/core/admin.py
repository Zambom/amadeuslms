from django.contrib import admin

from .models import Setting


@admin.register(Setting)
class SettingAdmin(admin.ModelAdmin):
    """Somente consulta (auditoria). A edição é feita em /configuracoes/ ou pela API,
    que validam os valores pelo catálogo."""

    list_display = ["key", "value", "updated_at", "updated_by"]
    search_fields = ["key"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
