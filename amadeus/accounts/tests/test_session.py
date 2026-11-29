import time

import pytest
from django.urls import reverse

from amadeus.accounts import session
from amadeus.audit.models import ActionLog
from amadeus.core import system_config

pytestmark = pytest.mark.django_db

STATUS = reverse("accounts:session_status")
RENEW = reverse("accounts:session_renew")
HOME = reverse("core:home")


def login(client, user, password):
    client.post(reverse("accounts:login"), {"username": user.email, "password": password})


def age_session(client, seconds):
    """Recua a última atividade da sessão em `seconds`."""
    s = client.session
    s[session.LAST_ACTIVITY_KEY] = s[session.LAST_ACTIVITY_KEY] - seconds
    s.save()


def last_activity(client):
    return client.session[session.LAST_ACTIVITY_KEY]


class TestDefaults:
    def test_match_legacy(self, settings):
        # v1: aviso aos 3300 s e expiração aos 3600 s; encerra ao fechar o navegador.
        assert session.idle_timeout_seconds() == 3600
        assert session.warning_seconds() == 300
        assert settings.SESSION_EXPIRE_AT_BROWSER_CLOSE is True

    def test_timeout_is_capped_by_cookie_age(self, settings):
        settings.SESSION_COOKIE_AGE = 600
        assert session.idle_timeout_seconds() == 600

    def test_warning_longer_than_timeout_falls_back_to_one_minute(self):
        system_config.set_many(
            {"accounts.session_idle_timeout": 5, "accounts.session_warning_before": 10}
        )
        assert session.warning_seconds() == 60


class TestMiddleware:
    def test_login_starts_activity_clock(self, client, user, password):
        before = time.time()
        login(client, user, password)
        assert last_activity(client) >= before

    def test_request_refreshes_activity(self, client, user, password):
        login(client, user, password)
        age_session(client, 600)
        stale = last_activity(client)
        client.get(HOME)
        assert last_activity(client) > stale

    def test_status_does_not_refresh_activity(self, client, user, password):
        login(client, user, password)
        age_session(client, 600)
        stale = last_activity(client)
        data = client.get(STATUS).json()
        assert last_activity(client) == stale
        assert data["authenticated"] is True
        assert 2990 <= data["remaining"] <= 3000
        assert (data["timeout"], data["warning"]) == (3600, 300)

    def test_renew_refreshes_activity(self, client, user, password):
        login(client, user, password)
        age_session(client, 3400)
        data = client.post(RENEW).json()
        assert data["remaining"] >= 3599

    def test_renew_requires_post(self, client, user, password):
        login(client, user, password)
        assert client.get(RENEW).status_code == 405

    def test_expired_session_is_closed_and_recorded(self, client, user, password):
        login(client, user, password)
        age_session(client, 3601)
        response = client.get(HOME, follow=True)
        assert response.redirect_chain[-1][0].startswith(reverse("accounts:login"))
        assert "Sua sessão expirou por inatividade" in response.content.decode()
        assert "_auth_user_id" not in client.session

        entry = ActionLog.objects.get(action="session_expired")
        assert entry.event == "user/session_expired/system"
        assert entry.actor == user
        assert entry.context["idle_timeout_minutes"] == 60
        assert entry.context["expired_at"] > entry.context["last_activity"]
        # Expiração não é registrada também como logout voluntário.
        assert not ActionLog.objects.filter(action="logout").exists()

    def test_status_after_expiration(self, client, user, password):
        login(client, user, password)
        age_session(client, 3601)
        response = client.get(STATUS)
        assert response.status_code == 401
        assert response.json() == {
            "authenticated": False,
            "expired": True,
            "login_url": reverse("accounts:login"),
        }

    def test_anonymous_status(self, client):
        response = client.get(STATUS)
        assert response.status_code == 401
        assert response.json()["expired"] is False

    def test_configured_timeout_is_used(self, client, user, password):
        system_config.set_value("accounts.session_idle_timeout", 10)
        login(client, user, password)
        age_session(client, 601)
        client.get(HOME)
        assert ActionLog.objects.filter(action="session_expired").exists()

    def test_token_api_is_not_affected(self, api_client, user):
        api_client.force_authenticate(user)
        assert api_client.get(reverse("api:user-me")).status_code == 200
        assert not ActionLog.objects.filter(action="session_expired").exists()


class TestTemplate:
    def test_warning_markup_for_authenticated_users(self, client, user, password):
        login(client, user, password)
        html = client.get(HOME).content.decode()
        assert 'id="session-timeout"' in html
        assert 'data-timeout="3600"' in html
        assert 'data-warning="300"' in html
        assert "js/session-timeout.js" in html

    def test_no_warning_on_login_page(self, client):
        html = client.get(reverse("accounts:login")).content.decode()
        assert 'id="session-timeout"' not in html
