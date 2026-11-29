import pytest
from django.db import IntegrityError
from django.urls import reverse

from amadeus.accounts.models import User
from amadeus.core import system_config

from .factories import UserFactory

pytestmark = pytest.mark.django_db


class TestUserModel:
    def test_display_name_prefers_social_name(self):
        user = UserFactory.build(first_name="Ana", last_name="Silva", social_name="")
        assert user.display_name == "Ana Silva"
        user.social_name = "Bia"
        assert user.display_name == "Bia"

    def test_email_unique_case_insensitive(self):
        UserFactory(email="a@x.com")
        with pytest.raises(IntegrityError):
            User.objects.create(email="A@X.com", first_name="a", last_name="b")

    def test_manager_lowercases_email(self):
        user = User.objects.create_user(
            "Maria@X.COM", "Senha-Forte-123", first_name="M", last_name="S"
        )
        assert user.email == "maria@x.com"

    def test_support_attendants_come_from_roles(self):
        """Mudança 15: vários atendentes, por quem tem `support.attend`."""
        from amadeus.access.models import Role, RoleAssignment
        from amadeus.accounts.services import support_attendants

        a, b, inactive = UserFactory(), UserFactory(), UserFactory(is_active=False)
        admin = UserFactory()
        RoleAssignment.objects.create(user=admin, role=Role.objects.get(slug="admin"))
        support = Role.objects.get(slug="support")
        for u in (a, b, inactive):
            RoleAssignment.objects.create(user=u, role=support)
        UserFactory()  # sem papel
        assert set(support_attendants()) == {a, b}  # o administrador não entra (mudança 26)

    def test_image_url_falls_back_to_default(self):
        assert UserFactory.build().image_url.endswith("img/no_image.svg")


class TestTokenAPI:
    url = reverse("api:token")

    def test_obtain_token(self, api_client, user, password):
        response = api_client.post(
            self.url, {"email": user.email, "password": password}, format="json"
        )
        assert response.status_code == 200
        token = response.json()["token"]
        api_client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        me = api_client.get(reverse("api:user-me"))
        assert me.json()["email"] == user.email

    def test_wrong_password(self, api_client, user):
        response = api_client.post(self.url, {"email": user.email, "password": "x"}, format="json")
        assert response.status_code == 400

    def test_maintenance_blocks_non_admin(self, api_client, user, password):
        system_config.set_value("core.maintenance_mode", True)
        response = api_client.post(
            self.url, {"email": user.email, "password": password}, format="json"
        )
        assert response.status_code == 503


class TestUserAPI:
    list_url = reverse("api:user-list")

    def test_anonymous_is_rejected(self, api_client):
        assert api_client.get(self.list_url).status_code in (401, 403)

    def test_non_admin_cannot_list_users(self, api_client, user):
        api_client.force_authenticate(user)
        assert api_client.get(self.list_url).status_code == 403

    def test_admin_crud(self, api_client, admin_user):
        api_client.force_authenticate(admin_user)
        payload = {
            "email": "Prof@X.com",
            "first_name": "Prof",
            "last_name": "Teste",
            "password": "Senha-Forte-123",
        }
        created = api_client.post(self.list_url, payload, format="json")
        assert created.status_code == 201, created.json()
        assert "password" not in created.json()
        user_id = created.json()["id"]
        detail = reverse("api:user-detail", args=[user_id])
        assert api_client.patch(detail, {"password": ""}, format="json").status_code == 200
        assert User.objects.get(pk=user_id).check_password("Senha-Forte-123")
        assert api_client.delete(detail).status_code == 204

    def test_admin_create_requires_password(self, api_client, admin_user):
        api_client.force_authenticate(admin_user)
        response = api_client.post(
            self.list_url, {"email": "a@x.com", "first_name": "a", "last_name": "b"}, format="json"
        )
        assert response.status_code == 400

    def test_cannot_delete_user_with_roles(self, api_client, admin_user):
        from amadeus.access.models import Role, RoleAssignment

        other_admin = UserFactory()
        RoleAssignment.objects.create(user=other_admin, role=Role.objects.get(slug="support"))
        api_client.force_authenticate(admin_user)
        response = api_client.delete(reverse("api:user-detail", args=[other_admin.pk]))
        assert response.status_code == 409

    def test_search(self, api_client, admin_user):
        UserFactory(first_name="Zuleica")
        api_client.force_authenticate(admin_user)
        results = api_client.get(self.list_url, {"search": "zuleica"}).json()["results"]
        assert [r["first_name"] for r in results] == ["Zuleica"]

    def test_user_shows_roles(self, api_client, admin_user):
        api_client.force_authenticate(admin_user)
        data = api_client.get(reverse("api:user-detail", args=[admin_user.pk])).json()
        assert [r["role"] for r in data["roles"]] == ["admin"]
        assert "is_support" not in data

    def test_view_users_is_read_only(self, api_client, make_user_with_perms, user):
        viewer = make_user_with_perms("accounts.view_users")
        api_client.force_authenticate(viewer)
        assert api_client.get(self.list_url).status_code == 200
        detail = reverse("api:user-detail", args=[user.pk])
        assert api_client.patch(detail, {"last_name": "X"}).status_code == 403

    def test_cannot_deactivate_last_admin(self, api_client, admin_user):
        api_client.force_authenticate(admin_user)
        detail = reverse("api:user-detail", args=[admin_user.pk])
        response = api_client.patch(detail, {"is_active": False})
        assert response.status_code == 409
        assert response.json()["code"] == "last_admin"


class TestMeAPI:
    url = reverse("api:user-me")

    def test_me_cannot_change_name_or_staff(self, api_client, user):
        api_client.force_authenticate(user)
        response = api_client.patch(
            self.url, {"first_name": "Hacker", "is_staff": True, "description": "oi"}, format="json"
        )
        assert response.status_code == 200
        user.refresh_from_db()
        assert user.first_name != "Hacker"
        assert user.is_staff is False
        assert user.description == "oi"

    def test_me_email_change_respects_settings(self, api_client, user):
        api_client.force_authenticate(user)
        assert api_client.patch(self.url, {"email": "n@x.com"}, format="json").status_code == 400
        system_config.set_value("accounts.allow_email_change", True)
        assert api_client.patch(self.url, {"email": "n@x.com"}, format="json").status_code == 200

    def test_me_upload_image(self, api_client, user, image_factory):
        api_client.force_authenticate(user)
        response = api_client.patch(self.url, {"image": image_factory("JPEG")}, format="multipart")
        assert response.status_code == 200
        user.refresh_from_db()
        assert (user.image.width, user.image.height) == (200, 200)
