import pytest
from django.core import mail
from django.urls import reverse

from amadeus.accounts.models import User
from amadeus.core.models import SystemSettings

from .factories import UserFactory

pytestmark = pytest.mark.django_db


def _set(**fields):
    s = SystemSettings.load()
    for k, v in fields.items():
        setattr(s, k, v)
    s.save()


class TestLogin:
    url = reverse("accounts:login")

    def test_login_with_email_case_insensitive(self, client, user, password):
        response = client.post(self.url, {"username": user.email.upper(), "password": password})
        assert response.status_code == 302
        assert response["Location"] == reverse("core:home")

    def test_invalid_credentials_message(self, client, user):
        response = client.post(self.url, {"username": user.email, "password": "errada"})
        assert response.status_code == 200
        assert "E-mail ou senha incorretos." in response.content.decode()

    def test_inactive_user_cannot_login(self, client, password):
        inactive = UserFactory(password=password, is_active=False)
        response = client.post(self.url, {"username": inactive.email, "password": password})
        assert response.status_code == 200
        assert "_auth_user_id" not in client.session

    def test_maintenance_blocks_non_admin(self, client, user, password):
        _set(maintenance_mode=True)
        response = client.post(self.url, {"username": user.email, "password": password})
        assert response.status_code == 200
        assert "Sistema em manutenção" in response.content.decode()

    def test_maintenance_allows_admin(self, client, admin_user, password):
        _set(maintenance_mode=True)
        response = client.post(self.url, {"username": admin_user.email, "password": password})
        assert response.status_code == 302

    def test_external_next_is_ignored(self, client, user, password):
        response = client.post(
            self.url,
            {"username": user.email, "password": password, "next": "https://malicioso.com/"},
        )
        assert response["Location"] == reverse("core:home")

    def test_authenticated_user_is_redirected(self, client, user):
        client.force_login(user)
        assert client.get(self.url).status_code == 302

    def test_logout_requires_post(self, client, user):
        client.force_login(user)
        assert client.get(reverse("accounts:logout")).status_code == 405
        assert client.post(reverse("accounts:logout")).status_code == 302
        assert "_auth_user_id" not in client.session


class TestSignup:
    url = reverse("accounts:signup")

    def _data(self, **extra):
        return {
            "email": "Nova@Exemplo.edu.br",
            "first_name": "Ana",
            "last_name": "Silva",
            "social_name": "",
            "show_email": 1,
            "password1": "Senha-Forte-123",
            "password2": "Senha-Forte-123",
            **extra,
        }

    def test_signup_creates_user_with_lowercase_email(self, client):
        response = client.post(self.url, self._data())
        assert response.status_code == 302
        assert User.objects.filter(email="nova@exemplo.edu.br").exists()

    def test_signup_disabled_redirects(self, client):
        _set(allow_signup=False)
        response = client.get(self.url)
        assert response.status_code == 302
        assert response["Location"] == reverse("accounts:login")
        assert client.post(self.url, self._data()).status_code == 302
        assert not User.objects.exists()

    def test_signup_rejects_weak_password(self, client):
        response = client.post(self.url, self._data(password1="12345678", password2="12345678"))
        assert response.status_code == 200
        assert not User.objects.exists()

    def test_signup_rejects_duplicate_email_ignoring_case(self, client, user):
        response = client.post(self.url, self._data(email=user.email.upper()))
        assert response.status_code == 200
        assert User.objects.count() == 1

    def test_signup_accepts_long_tld(self, client):
        response = client.post(self.url, self._data(email="ana@escola.digital"))
        assert response.status_code == 302

    def test_signup_with_image_resizes_to_200(self, client, image_factory):
        response = client.post(
            self.url, {**self._data(), "image": image_factory("PNG", (800, 600))}
        )
        assert response.status_code == 302
        user = User.objects.get()
        assert (user.image.width, user.image.height) == (200, 200)

    def test_signup_rejects_gif(self, client, image_factory):
        response = client.post(self.url, {**self._data(), "image": image_factory("GIF")})
        assert response.status_code == 200
        assert not User.objects.exists()


class TestProfile:
    def _post(self, client, user, **changes):
        data = {
            "email": user.email,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "social_name": user.social_name,
            "description": "",
            "show_email": user.show_email,
            **changes,
        }
        return client.post(reverse("accounts:profile_edit"), data)

    def test_locked_fields_are_ignored(self, client, user):
        client.force_login(user)
        original = (user.email, user.first_name, user.last_name)
        response = self._post(
            client,
            user,
            email="outro@x.com",
            first_name="X",
            last_name="Y",
            social_name="Z",
            description="Sobre mim",
        )
        assert response.status_code == 302
        user.refresh_from_db()
        assert (user.email, user.first_name, user.last_name) == original
        assert user.social_name == ""
        assert user.description == "Sobre mim"

    def test_email_and_social_name_editable_when_allowed(self, client, user):
        _set(allow_email_change=True, allow_social_name_change=True)
        client.force_login(user)
        assert (
            self._post(client, user, email="Novo@X.com", social_name="Nome Social").status_code
            == 302
        )
        user.refresh_from_db()
        assert user.email == "novo@x.com"
        assert user.display_name == "Nome Social"


class TestPasswordReset:
    def test_does_not_reveal_unknown_email(self, client):
        response = client.post(reverse("accounts:password_reset"), {"email": "ninguem@x.com"})
        assert response.status_code == 302
        assert len(mail.outbox) == 0

    def test_sends_email_with_link(self, client, user):
        response = client.post(reverse("accounts:password_reset"), {"email": user.email})
        assert response.status_code == 302
        assert len(mail.outbox) == 1
        assert "/contas/senha/redefinir/" in mail.outbox[0].body


class TestDeleteAccount:
    url = reverse("accounts:delete_account")

    def test_user_without_links_can_delete(self, client, user, password):
        client.force_login(user)
        response = client.post(self.url, {"password": password})
        assert response.status_code == 302
        assert not User.objects.filter(pk=user.pk).exists()

    def test_wrong_password_keeps_account(self, client, user):
        client.force_login(user)
        assert client.post(self.url, {"password": "errada"}).status_code == 400
        assert User.objects.filter(pk=user.pk).exists()

    def test_admin_cannot_delete_own_account(self, client, admin_user, password):
        client.force_login(admin_user)
        assert client.post(self.url, {"password": password}).status_code == 400
        assert User.objects.filter(pk=admin_user.pk).exists()
