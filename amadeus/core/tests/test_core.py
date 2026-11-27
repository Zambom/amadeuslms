import pytest
from django.urls import reverse

from amadeus.core.models import SystemSettings

pytestmark = pytest.mark.django_db


def test_system_settings_is_singleton():
    first = SystemSettings.load()
    first.maintenance_mode = True
    first.save()
    other = SystemSettings(allow_signup=False)
    other.save()
    assert SystemSettings.objects.count() == 1
    assert SystemSettings.load().allow_signup is False


def test_system_settings_defaults_match_legacy():
    s = SystemSettings.load()
    assert s.allow_signup is True  # legado: allow_register=False (cadastro permitido)
    assert s.maintenance_mode is False
    assert s.allow_email_change is False  # legado: deny_email_change=True
    assert s.allow_social_name_change is False


def test_system_settings_cannot_be_deleted():
    s = SystemSettings.load()
    s.delete()
    assert SystemSettings.objects.filter(pk=1).exists()


def test_health(client):
    response = client.get(reverse("core:health"))
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_home_requires_login(client):
    response = client.get(reverse("core:home"))
    assert response.status_code == 302
    assert reverse("accounts:login") in response["Location"]


def test_system_settings_api_admin_only(api_client, user, admin_user):
    url = reverse("api:system-settings")
    api_client.force_authenticate(user)
    assert api_client.get(url).status_code == 403
    api_client.force_authenticate(admin_user)
    response = api_client.patch(url, {"maintenance_mode": True}, format="json")
    assert response.status_code == 200
    assert SystemSettings.load().maintenance_mode is True
