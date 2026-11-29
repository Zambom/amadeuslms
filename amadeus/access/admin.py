from django.contrib import admin

from .models import Role, RoleAssignment


class ReadOnlyAdmin(admin.ModelAdmin):
    """Somente consulta: papéis e vínculos são alterados pelas telas e pela API, que
    aplicam as proteções e registram a auditoria."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Role)
class RoleAdmin(ReadOnlyAdmin):
    list_display = ["name", "slug", "scope", "grants_all", "is_protected", "updated_at"]
    list_filter = ["scope", "is_protected"]
    search_fields = ["name", "slug"]


@admin.register(RoleAssignment)
class RoleAssignmentAdmin(ReadOnlyAdmin):
    list_display = ["user", "role", "scope_type", "scope_id", "created_at", "created_by"]
    list_filter = ["role", "scope_type"]
    search_fields = ["user__email", "user__first_name", "user__last_name"]
    list_select_related = ["user", "role", "created_by"]
