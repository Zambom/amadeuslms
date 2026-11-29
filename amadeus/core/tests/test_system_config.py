import pytest
from django import forms
from django.core.exceptions import ValidationError
from django.urls import reverse

from amadeus.core import system_config
from amadeus.core.models import Setting

pytestmark = pytest.mark.django_db


@pytest.fixture
def temp_setting():
    """Registra configurações temporárias e as remove ao final do teste."""
    added = []

    def _register(key, field, default, **kwargs):
        system_config.register(key, field, default=default, label=key, **kwargs)
        added.append(key)
        system_config.invalidate_cache()

    yield _register
    for key in added:
        system_config._registry.pop(key, None)
    system_config.invalidate_cache()


class TestCatalog:
    def test_defaults_match_legacy(self):
        assert system_config.all_values() == {
            "core.maintenance_mode": False,  # v1: maintence=False
            "accounts.allow_signup": True,  # v1: allow_register=False
            "audit.retention_days": 0,  # v1: logs guardados para sempre
            "accounts.allow_email_change": False,  # v1: deny_email_change=True
            "accounts.allow_social_name_change": False,  # v1: deny_socialname_change=True
            "accounts.session_idle_timeout": 60,  # v1: SESSION_SECURITY_EXPIRE_AFTER=3600
            "accounts.session_warning_before": 5,  # v1: SESSION_SECURITY_WARN_AFTER=3300
        }

    def test_no_rows_until_changed(self):
        system_config.all_values()
        assert not Setting.objects.exists()

    def test_unknown_key_raises(self):
        with pytest.raises(KeyError):
            system_config.get("accounts.nao_existe")

    def test_register_rejects_bad_declarations(self, temp_setting):
        with pytest.raises(ValueError):
            system_config.register(
                "semgrupo", forms.BooleanField(required=False), default=False, label="x"
            )
        with pytest.raises(ValueError):
            system_config.register(
                "accounts.allow_signup", forms.BooleanField(required=False), default=True, label="x"
            )
        with pytest.raises(ValidationError):
            system_config.register(
                "test.ruim", forms.IntegerField(min_value=10), default=1, label="x"
            )

    def test_types_are_detected(self, temp_setting):
        temp_setting("test.inteiro", forms.IntegerField(), 1)
        temp_setting("test.real", forms.FloatField(), 1.5)
        temp_setting("test.url", forms.URLField(required=False, assume_scheme="https"), "")
        temp_setting("test.opcao", forms.ChoiceField(choices=[("a", "A"), ("b", "B")]), "a")
        types = {d.key: d.type for d in system_config.definitions("test")}
        assert types == {
            "test.inteiro": "integer",
            "test.real": "number",
            "test.url": "url",
            "test.opcao": "choice",
        }
        assert system_config.definition("test.opcao").choices == [["a", "A"], ["b", "B"]]


class TestReadWrite:
    def test_set_coerces_and_persists(self, admin_user):
        system_config.set_value("accounts.allow_signup", "false", user=admin_user)
        assert system_config.get("accounts.allow_signup") is False
        row = Setting.objects.get(key="accounts.allow_signup")
        assert row.value is False
        assert row.updated_by == admin_user

    def test_cache_is_invalidated_on_write(self):
        assert system_config.get("core.maintenance_mode") is False
        system_config.set_value("core.maintenance_mode", True)
        assert system_config.get("core.maintenance_mode") is True

    def test_set_many_is_all_or_nothing(self, temp_setting):
        temp_setting("test.limite", forms.IntegerField(min_value=1, max_value=10), 5)
        with pytest.raises(ValidationError) as exc:
            system_config.set_many({"core.maintenance_mode": True, "test.limite": 50})
        assert "test.limite" in exc.value.message_dict
        with pytest.raises(ValidationError) as exc:
            system_config.set_many({"core.maintenance_mode": True, "test.inexistente": 1})
        assert "test.inexistente" in exc.value.message_dict
        assert not Setting.objects.exists()
        assert system_config.get("core.maintenance_mode") is False

    def test_invalid_stored_value_falls_back_to_default(self, temp_setting):
        temp_setting("test.limite", forms.IntegerField(min_value=1, max_value=10), 5)
        Setting.objects.create(key="test.limite", value="abc")
        system_config.invalidate_cache()
        assert system_config.get("test.limite") == 5

    def test_rows_for_unregistered_keys_are_ignored(self):
        Setting.objects.create(key="modulo_removido.flag", value=True)
        system_config.invalidate_cache()
        assert "modulo_removido.flag" not in system_config.all_values()

    def test_grouped_values_for_templates(self):
        grouped = system_config.grouped_values()
        assert grouped["accounts"]["allow_signup"] is True
        assert grouped["core"]["maintenance_mode"] is False


def _numeric_fields():
    """Campos numéricos com o valor atual: são obrigatórios no POST da tela."""
    return {
        d.key.replace(".", "__"): str(system_config.get(d.key))
        for d in system_config.definitions()
        if d.type == "integer"
    }


class TestWebPage:
    url = reverse("core:system_config")

    def test_non_admin_forbidden(self, client, user):
        client.force_login(user)
        assert client.get(self.url).status_code == 403

    def test_admin_edits(self, client, admin_user):
        client.force_login(admin_user)
        page = client.get(self.url)
        assert page.status_code == 200
        assert "Permitir auto-cadastro de usuários" in page.content.decode()
        # Checkbox desmarcado = ausente no POST; mantém os outros como estão.
        response = client.post(self.url, {"core__maintenance_mode": "on", **_numeric_fields()})
        assert response.status_code == 302
        assert system_config.get("core.maintenance_mode") is True
        assert system_config.get("accounts.allow_signup") is False
        assert Setting.objects.get(key="core.maintenance_mode").updated_by == admin_user

    def test_unchanged_values_are_not_written(self, client, admin_user):
        client.force_login(admin_user)
        response = client.post(self.url, {"accounts__allow_signup": "on", **_numeric_fields()})
        assert response.status_code == 302
        assert not Setting.objects.exists()

    def test_login_page_hides_signup_link_when_disabled(self, client):
        assert reverse("accounts:signup") in client.get(reverse("accounts:login")).content.decode()
        system_config.set_value("accounts.allow_signup", False)
        assert (
            reverse("accounts:signup") not in client.get(reverse("accounts:login")).content.decode()
        )


class TestAPI:
    url = reverse("api:settings")

    def test_non_admin_forbidden(self, api_client, user):
        api_client.force_authenticate(user)
        assert api_client.get(self.url).status_code == 403
        assert (
            api_client.patch(self.url, {"core.maintenance_mode": True}, format="json").status_code
            == 403
        )

    def test_list_and_filter(self, api_client, admin_user):
        api_client.force_authenticate(admin_user)
        data = api_client.get(self.url).json()
        assert {item["key"] for item in data} == set(system_config.all_values())
        signup = next(item for item in data if item["key"] == "accounts.allow_signup")
        assert signup == {
            "key": "accounts.allow_signup",
            "group": "accounts",
            "type": "boolean",
            "label": "Permitir auto-cadastro de usuários",
            "help_text": "",
            "choices": None,
            "default": True,
            "value": True,
        }
        filtered = api_client.get(self.url, {"group": "core"}).json()
        assert [item["key"] for item in filtered] == ["core.maintenance_mode"]

    def test_patch(self, api_client, admin_user):
        api_client.force_authenticate(admin_user)
        response = api_client.patch(
            self.url,
            {"core.maintenance_mode": True, "accounts.allow_signup": False},
            format="json",
        )
        assert response.status_code == 200
        assert {item["key"]: item["value"] for item in response.json()} == {
            "accounts.allow_signup": False,
            "core.maintenance_mode": True,
        }
        assert Setting.objects.get(key="core.maintenance_mode").updated_by == admin_user

    def test_patch_invalid_saves_nothing(self, api_client, admin_user):
        api_client.force_authenticate(admin_user)
        response = api_client.patch(
            self.url, {"core.maintenance_mode": True, "x.y": 1}, format="json"
        )
        assert response.status_code == 400
        assert "x.y" in response.json()
        assert not Setting.objects.exists()

    def test_patch_requires_object(self, api_client, admin_user):
        api_client.force_authenticate(admin_user)
        assert api_client.patch(self.url, [], format="json").status_code == 400
        assert api_client.patch(self.url, {}, format="json").status_code == 400
