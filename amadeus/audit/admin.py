from django.contrib import admin

from .models import ActionLog


@admin.register(ActionLog)
class ActionLogAdmin(admin.ModelAdmin):
    """Somente consulta: o registro de ações é somente inserção."""

    list_display = ["created_at", "actor_email", "component", "action", "resource", "subject_id"]
    list_filter = ["component", "action", "resource_type"]
    search_fields = ["actor_email", "actor_name", "component", "action", "resource"]
    date_hierarchy = "created_at"
    list_select_related = ["actor"]
    show_full_result_count = False  # evita COUNT(*) em tabelas grandes

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
