from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import AdminUserCreationForm, UserChangeForm
from django.utils.translation import gettext_lazy as _

from .models import User


class UserAddForm(AdminUserCreationForm):
    class Meta:
        model = User
        fields = ["email"]


class UserEditForm(UserChangeForm):
    class Meta:
        model = User
        fields = "__all__"


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    add_form = UserAddForm
    form = UserEditForm
    ordering = ["social_name", "first_name", "last_name"]
    list_display = [
        "email",
        "first_name",
        "last_name",
        "social_name",
        "is_staff",
        "is_active",
        "is_support",
    ]
    list_filter = ["is_staff", "is_active", "is_support"]
    search_fields = ["email", "first_name", "last_name", "social_name"]
    readonly_fields = ["date_joined", "last_login", "updated_at", "is_support"]
    actions = ["make_support"]
    fieldsets = [
        (None, {"fields": ["email", "password"]}),
        (
            _("Dados pessoais"),
            {
                "fields": [
                    "first_name",
                    "last_name",
                    "social_name",
                    "description",
                    "image",
                    "show_email",
                ]
            },
        ),
        (
            _("Permissões"),
            {
                "fields": [
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "is_support",
                    "groups",
                    "user_permissions",
                ]
            },
        ),
        (_("Datas"), {"fields": ["last_login", "date_joined", "updated_at"]}),
    ]
    add_fieldsets = [
        (
            None,
            {
                "classes": ["wide"],
                "fields": [
                    "email",
                    "first_name",
                    "last_name",
                    "password1",
                    "password2",
                    "is_staff",
                    "is_active",
                ],
            },
        ),
    ]

    @admin.action(description=_("Definir como usuário de suporte"))
    def make_support(self, request, queryset):
        if queryset.count() != 1:
            self.message_user(request, _("Selecione exatamente um usuário."), messages.ERROR)
            return
        queryset.get().make_support()
        self.message_user(request, _("Usuário de suporte atualizado."), messages.SUCCESS)
