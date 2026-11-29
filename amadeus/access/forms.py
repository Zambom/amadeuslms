from django import forms
from django.contrib.auth import get_user_model, password_validation
from django.utils.translation import gettext_lazy as _

from . import catalog, scopes
from .catalog import SYSTEM
from .models import Role

User = get_user_model()


class RoleForm(forms.Form):
    """Papel: nome, descrição, escopo (só na criação) e permissões do catálogo."""

    name = forms.CharField(label=_("Nome"), max_length=100)
    description = forms.CharField(
        label=_("Descrição"), required=False, widget=forms.Textarea(attrs={"rows": 2})
    )
    scope = forms.ChoiceField(label=_("Vale em"), choices=())
    permissions = forms.MultipleChoiceField(
        label=_("Permissões"), required=False, widget=forms.CheckboxSelectMultiple, choices=()
    )

    def __init__(self, *args, role: Role | None = None, **kwargs):
        self.role = role
        if role is not None:
            kwargs.setdefault(
                "initial",
                {
                    "name": role.name,
                    "description": role.description,
                    "scope": role.scope,
                    "permissions": role.permissions,
                },
            )
        super().__init__(*args, **kwargs)
        self.fields["scope"].choices = scopes.choices()
        if role is not None:
            self.fields["scope"].disabled = True
            self.fields["scope"].help_text = _("O escopo não muda depois de criado.")
        scope = self.selected_scope()
        self.fields["permissions"].choices = [(d.key, d.label) for d in catalog.definitions(scope)]
        if role is not None and role.grants_all:
            self.fields["permissions"].disabled = True

    def selected_scope(self) -> str:
        if self.role is not None:
            return self.role.scope
        value = self.data.get(self.add_prefix("scope")) if self.is_bound else None
        value = value or self.initial.get("scope") or SYSTEM
        return value if scopes.exists(value) else SYSTEM

    def grouped_permissions(self):
        """[(grupo, [(subwidget, definição)])] para a tela."""
        by_key = {w.data["value"]: w for w in self["permissions"]}
        groups = []
        for label, items in catalog.grouped(self.selected_scope()):
            groups.append((label, [(by_key[d.key], d) for d in items if d.key in by_key]))
        return groups


class ReassignForm(forms.Form):
    target = forms.ModelChoiceField(label=_("Mover os vínculos para"), queryset=Role.objects.none())

    def __init__(self, *args, role: Role, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["target"].queryset = Role.objects.filter(scope=role.scope).exclude(pk=role.pk)


class AssignRoleForm(forms.Form):
    role = forms.ModelChoiceField(label=_("Papel"), queryset=Role.objects.none())

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        taken = user.role_assignments.filter(scope_type=SYSTEM).values_list("role_id", flat=True)
        self.fields["role"].queryset = Role.objects.filter(scope=SYSTEM).exclude(pk__in=taken)


class UserForm(forms.ModelForm):
    """Cadastro e edição de usuário pelo gestor (v1: users/forms.py, regras 26 e 27)."""

    password = forms.CharField(
        label=_("Senha"),
        required=False,
        strip=False,
        widget=forms.PasswordInput(render_value=False),
        help_text=_("Na edição, deixe em branco para manter a senha atual."),
    )

    class Meta:
        model = User
        fields = ["email", "first_name", "last_name", "social_name", "description", "is_active"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        qs = User.objects.filter(email__iexact=email)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError(_("Já existe um usuário com este e-mail."))
        return email

    def clean_password(self):
        password = self.cleaned_data.get("password")
        if not self.instance.pk and not password:
            raise forms.ValidationError(_("A senha é obrigatória no cadastro."))
        if password:
            password_validation.validate_password(password, self.instance)
        return password

    def save(self, commit=True):
        user = super().save(commit=False)
        if self.cleaned_data.get("password"):
            user.set_password(self.cleaned_data["password"])
        if commit:
            user.save()
        return user
