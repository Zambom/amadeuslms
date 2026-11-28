from datetime import timedelta

import pytest
from django.core.management import call_command
from django.db import DatabaseError
from django.urls import reverse
from django.utils import timezone

from amadeus.accounts.tests.factories import UserFactory
from amadeus.audit import services
from amadeus.audit.models import ActionLog, ImmutableLogError
from amadeus.core import system_config

pytestmark = pytest.mark.django_db


def events():
    return [entry.event for entry in ActionLog.objects.order_by("id")]


def last():
    return ActionLog.objects.order_by("-id").first()


class TestRecord:
    def test_records_actor_snapshot_and_promoted_columns(self, user):
        entry = services.record(
            "resources",
            "view",
            "pdf",
            actor=user,
            subject_id=7,
            category_id=3,
            topic_id=11,
            resource_id=42,
            resource_type="pdf",
            context={"when": timezone.now(), "pdf_name": "Aula 1"},
        )
        entry.refresh_from_db()
        assert entry.actor == user
        assert entry.actor_email == user.email
        assert entry.actor_name == user.display_name
        assert (entry.category_id, entry.subject_id, entry.topic_id) == (3, 7, 11)
        assert (entry.resource_type, entry.resource_id) == ("pdf", 42)
        assert isinstance(entry.context["when"], str)  # datas viram texto ISO

    def test_anonymous_or_none_is_system_event(self, client):
        from django.contrib.auth.models import AnonymousUser

        services.record("notifications", "cron", "notifications", actor=AnonymousUser())
        services.record("notifications", "cron", "notifications")
        assert ActionLog.objects.filter(actor__isnull=True, actor_email="").count() == 2

    def test_rejects_invalid_taxonomy(self):
        with pytest.raises(ValueError):
            services.record("", "view", "x")
        with pytest.raises(ValueError):
            services.record("a" * 51, "view", "x")

    def test_is_append_only(self, user):
        entry = services.record("user", "access", "system", actor=user)
        entry.action = "outra"
        with pytest.raises(ImmutableLogError):
            entry.save()
        with pytest.raises(ImmutableLogError):
            entry.delete()

    def test_history_survives_user_deletion(self):
        doomed = UserFactory()
        services.record("user", "access", "system", actor=doomed)
        email = doomed.email
        doomed.delete()
        entry = last()
        assert entry.actor is None
        assert entry.actor_email == email

    def test_database_error_does_not_break_caller(self, user, monkeypatch, caplog):
        def boom(*args, **kwargs):
            raise DatabaseError("falhou")

        monkeypatch.setattr(ActionLog, "save", boom)
        assert services.record("user", "access", "system", actor=user) is None
        assert "Falha ao gravar registro de auditoria" in caplog.text


class TestWebEvents:
    def test_login_and_logout(self, client, user, password):
        client.post(reverse("accounts:login"), {"username": user.email, "password": password})
        client.post(reverse("accounts:logout"))
        assert events() == ["user/access/system", "user/logout/system"]
        assert last().context == {"channel": "web"}

    def test_failed_login_is_not_recorded(self, client, user):
        client.post(reverse("accounts:login"), {"username": user.email, "password": "errada"})
        assert events() == []

    def test_signup(self, client):
        client.post(
            reverse("accounts:signup"),
            {
                "email": "nova@example.com",
                "first_name": "Nova",
                "last_name": "Pessoa",
                "show_email": 1,
                "password1": "Senha-Forte-123",
                "password2": "Senha-Forte-123",
            },
        )
        entry = last()
        assert entry.event == "user/signup/user"
        assert entry.actor_email == "nova@example.com"

    def test_edit_profile(self, client, user):
        client.force_login(user)
        client.post(
            reverse("accounts:profile_edit"),
            {
                "first_name": user.first_name,
                "last_name": user.last_name,
                "description": "Olá",
                "show_email": 1,
            },
        )
        entry = last()
        assert entry.event == "user/edit_profile/user"
        assert "description" in entry.context["fields"]

    def test_change_password(self, client, user, password):
        client.force_login(user)
        client.post(
            reverse("accounts:password_change"),
            {
                "old_password": password,
                "new_password1": "Outra-Senha-456",
                "new_password2": "Outra-Senha-456",
            },
        )
        assert last().event == "user/change_password/user"

    def test_reset_password(self, client, user):
        from django.contrib.auth.tokens import default_token_generator
        from django.utils.encoding import force_bytes
        from django.utils.http import urlsafe_base64_encode

        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)
        url = reverse("accounts:password_reset_confirm", args=[uid, token])
        form_url = client.get(url)["Location"]  # troca o token por "set-password"
        client.post(
            form_url, {"new_password1": "Outra-Senha-456", "new_password2": "Outra-Senha-456"}
        )
        entry = last()
        assert entry.event == "user/reset_password/user"
        assert entry.actor == user

    def test_remove_account_records_dependencies(self, client, user, admin_user, password):
        client.force_login(admin_user)
        client.post(reverse("accounts:delete_account"), {"password": password})
        blocked = last()
        assert blocked.event == "user/remove_account/user"
        assert blocked.context["dependencies"] is True

        client.force_login(user)
        client.post(reverse("accounts:delete_account"), {"password": password})
        done = ActionLog.objects.filter(action="remove_account").order_by("-id").first()
        assert done.context["dependencies"] is False
        assert done.context["user_email"] == done.actor_email
        assert done.actor is None  # usuário excluído; e-mail preservado

    def test_wrong_password_on_remove_account_is_not_recorded(self, client, user):
        client.force_login(user)
        client.post(reverse("accounts:delete_account"), {"password": "errada"})
        assert "user/remove_account/user" not in events()


class TestApiEvents:
    def test_token(self, api_client, user, password):
        api_client.post(reverse("api:token"), {"email": user.email, "password": password})
        assert last().event == "user/access/system"
        assert last().context == {"channel": "api"}

    def test_admin_user_lifecycle(self, api_client, admin_user):
        api_client.force_authenticate(admin_user)
        response = api_client.post(
            reverse("api:user-list"),
            {
                "email": "alvo@example.com",
                "first_name": "Alvo",
                "last_name": "Teste",
                "password": "Senha-Forte-123",
            },
        )
        target_id = response.json()["id"]
        detail = reverse("api:user-detail", args=[target_id])
        api_client.patch(detail, {"last_name": "Novo", "password": "Outra-Senha-456"})
        api_client.post(reverse("api:user-make-support", args=[target_id]))
        api_client.delete(detail)
        assert events() == [
            "user/create/user",
            "user/update/user",
            "user/make_support/user",
            "user/delete/user",
        ]
        update = ActionLog.objects.get(action="update")
        assert update.context["fields"] == ["last_name"]
        assert update.context["password_changed"] is True
        assert "Outra-Senha-456" not in str(update.context)
        assert last().context["dependencies"] is False
        assert all(e.actor == admin_user for e in ActionLog.objects.all())

    def test_me_patch(self, api_client, user):
        api_client.force_authenticate(user)
        api_client.patch(reverse("api:user-me"), {"description": "Oi"}, format="json")
        assert last().event == "user/edit_profile/user"
        assert last().context == {"channel": "api", "fields": ["description"]}


class TestSettingsEvents:
    def test_only_changed_values_are_recorded(self, admin_user, django_capture_on_commit_callbacks):
        with django_capture_on_commit_callbacks(execute=True):
            system_config.set_many(
                {"core.maintenance_mode": True, "accounts.allow_signup": True}, user=admin_user
            )
        entry = last()
        assert entry.event == "core/update/settings"
        assert entry.actor == admin_user
        assert entry.context == {"changes": {"core.maintenance_mode": {"old": False, "new": True}}}

    def test_nothing_changed_records_nothing(self, admin_user, django_capture_on_commit_callbacks):
        with django_capture_on_commit_callbacks(execute=True):
            system_config.set_many({"accounts.allow_signup": True}, user=admin_user)
        assert events() == []

    def test_rolled_back_change_records_nothing(self, admin_user):
        # Sem commit (transação do teste), o sinal não é enviado.
        system_config.set_value("core.maintenance_mode", True, user=admin_user)
        assert events() == []

    def test_secret_values_are_masked(self, admin_user, django_capture_on_commit_callbacks):
        from django import forms

        system_config.register(
            "core.test_secret",
            forms.CharField(required=False, widget=forms.PasswordInput),
            default="",
            label="segredo",
        )
        try:
            system_config.invalidate_cache()
            with django_capture_on_commit_callbacks(execute=True):
                system_config.set_value("core.test_secret", "s3nh4", user=admin_user)
            assert last().context["changes"]["core.test_secret"] == {"old": "***", "new": "***"}
        finally:
            system_config._registry.pop("core.test_secret")
            system_config.invalidate_cache()


class TestApi:
    url = reverse("api:audit-log-list")

    def test_requires_admin(self, api_client, user):
        assert api_client.get(self.url).status_code in (401, 403)
        api_client.force_authenticate(user)
        assert api_client.get(self.url).status_code == 403

    def test_is_read_only(self, api_client, admin_user):
        api_client.force_authenticate(admin_user)
        assert api_client.post(self.url, {"component": "x"}).status_code == 405
        entry = services.record("user", "access", "system", actor=admin_user)
        detail = reverse("api:audit-log-detail", args=[entry.pk])
        assert api_client.delete(detail).status_code == 405
        assert api_client.patch(detail, {"action": "y"}).status_code == 405

    def test_filters_and_cursor_pagination(self, api_client, admin_user, user):
        old = services.record("user", "access", "system", actor=user, subject_id=1)
        ActionLog.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=10))
        services.record("user", "access", "system", actor=user, subject_id=2)
        services.record("resources", "view", "pdf", actor=admin_user, subject_id=2)
        api_client.force_authenticate(admin_user)

        data = api_client.get(self.url, {"subject_id": 2}).json()
        assert [r["component"] for r in data["results"]] == ["resources", "user"]
        assert "next" in data and "count" not in data

        recent = (timezone.now() - timedelta(days=1)).isoformat()
        data = api_client.get(self.url, {"actor": user.pk, "created_after": recent}).json()
        assert len(data["results"]) == 1

        data = api_client.get(self.url, {"page_size": 1}).json()
        assert len(data["results"]) == 1 and data["next"]


class TestPurge:
    def test_disabled_by_default(self, user, capsys):
        services.record("user", "access", "system", actor=user)
        call_command("purge_audit_logs")
        assert ActionLog.objects.count() == 1
        assert "Retenção desativada" in capsys.readouterr().out

    def test_purges_older_than_retention(self, user, capsys):
        old = services.record("user", "access", "system", actor=user)
        ActionLog.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=40))
        services.record("user", "access", "system", actor=user)
        system_config.set_value("audit.retention_days", 30)

        call_command("purge_audit_logs", "--dry-run")
        assert "1 registro(s)" in capsys.readouterr().out
        assert ActionLog.objects.filter(action="access").count() == 2

        call_command("purge_audit_logs")
        assert ActionLog.objects.filter(action="access").count() == 1
