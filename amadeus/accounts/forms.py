from django import forms
from django.contrib.auth.forms import AuthenticationForm, BaseUserCreationForm
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from amadeus.core.models import SystemSettings

from .models import User
from .services import ensure_can_login


class LoginForm(AuthenticationForm):
    username = forms.EmailField(
        label=_("E-mail"),
        widget=forms.EmailInput(attrs={"autofocus": True, "autocomplete": "email"}),
    )
    error_messages = {
        **AuthenticationForm.error_messages,
        "invalid_login": _("E-mail ou senha incorretos."),
    }

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        ensure_can_login(user)


class AvatarFormMixin:
    """Processa a foto enviada: recorta e reduz para 200x200 ao salvar."""

    def save(self, commit=True):
        user = super().save(commit=False)
        uploaded = self.cleaned_data.get("image")
        if uploaded and "image" in self.changed_data:
            user.set_avatar(uploaded)
        if commit:
            user.save()
            if hasattr(self, "save_m2m"):
                self.save_m2m()
        return user


class SignupForm(AvatarFormMixin, BaseUserCreationForm):
    class Meta:
        model = User
        fields = ["email", "first_name", "last_name", "social_name", "show_email", "image"]

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError(_("Já existe um usuário com este e-mail."), code="unique")
        return email


class ProfileForm(AvatarFormMixin, forms.ModelForm):
    """Edição do próprio perfil.

    Nome e sobrenome não são editáveis pelo usuário (regra do legado). E-mail e
    nome social só são editáveis quando as configurações do sistema permitem;
    caso contrário os campos são desabilitados e o servidor ignora valores
    enviados para eles.
    """

    class Meta:
        model = User
        fields = [
            "email",
            "first_name",
            "last_name",
            "social_name",
            "description",
            "show_email",
            "image",
        ]
        widgets = {"description": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        settings = SystemSettings.load()
        locked = {"first_name", "last_name"}
        if not settings.allow_email_change:
            locked.add("email")
        if not settings.allow_social_name_change:
            locked.add("social_name")
        for name in locked:
            self.fields[name].disabled = True

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise ValidationError(_("Já existe um usuário com este e-mail."), code="unique")
        return email


class DeleteAccountForm(forms.Form):
    password = forms.CharField(label=_("Confirme sua senha"), widget=forms.PasswordInput)

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_password(self):
        password = self.cleaned_data["password"]
        if not self.user.check_password(password):
            raise ValidationError(_("Senha incorreta."), code="password_incorrect")
        return password
