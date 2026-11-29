import pytest
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory

from amadeus.audit import registry
from amadeus.audit.context import current_actor
from amadeus.audit.middleware import AuditActorMiddleware
from amadeus.audit.models import ActionLog
from amadeus.core.models import Setting

pytestmark = pytest.mark.django_db


@pytest.fixture
def registered():
    registry.register_model(
        Setting, component="tests", resource="setting", fields=["key", "value"], values=True
    )
    yield
    registry.unregister_model(Setting)


def entries():
    return list(ActionLog.objects.order_by("id").values_list("action", "context"))


class TestRegistry:
    def test_not_registered_means_not_audited(self):
        Setting.objects.create(key="a.b", value=1)
        assert not ActionLog.objects.exists()

    def test_create_update_delete(self, registered):
        obj = Setting.objects.create(key="a.b", value=1)
        obj.value = 2
        obj.save()
        obj.save()  # sem mudança: não registra
        pk = obj.pk
        obj.delete()
        (create, c_ctx), (update, u_ctx), (delete, d_ctx) = entries()
        assert (create, update, delete) == ("create", "update", "delete")
        assert c_ctx == {"object_id": pk, "object": "a.b"}
        assert u_ctx["fields"] == ["value"]
        assert u_ctx["changes"] == {"value": {"old": 1, "new": 2}}
        assert d_ctx["object_id"] == pk
        assert set(ActionLog.objects.values_list("component", "resource")) == {("tests", "setting")}

    def test_values_are_omitted_by_default(self):
        registry.register_model(Setting, component="tests", resource="setting", fields=["value"])
        try:
            obj = Setting.objects.create(key="a.b", value=1)
            obj.value = 2
            obj.save()
            assert "changes" not in entries()[1][1]
        finally:
            registry.unregister_model(Setting)

    def test_unlisted_fields_do_not_count(self):
        registry.register_model(Setting, component="tests", resource="setting", fields=["value"])
        try:
            obj = Setting.objects.create(key="a.b", value=1)
            obj.key = "c.d"
            obj.save()
            assert [action for action, _ in entries()] == ["create"]
        finally:
            registry.unregister_model(Setting)

    def test_rejects_duplicates_and_unknown_fields(self, registered):
        with pytest.raises(ValueError):
            registry.register_model(Setting, component="x", resource="y", fields=["key"])
        registry.unregister_model(Setting)
        with pytest.raises(ValueError):
            registry.register_model(Setting, component="x", resource="y", fields=["nao_existe"])
        registry.register_model(Setting, component="tests", resource="setting", fields=["key"])

    def test_actor_comes_from_request_context(self, registered, user):
        request = RequestFactory().get("/")
        request.user = user

        def view(request):
            assert current_actor() == user
            Setting.objects.create(key="a.b", value=1)
            from django.http import HttpResponse

            return HttpResponse()

        AuditActorMiddleware(view)(request)
        assert ActionLog.objects.get().actor == user
        assert current_actor() is None  # contexto limpo ao fim da requisição

    def test_without_request_event_has_no_actor(self, registered):
        Setting.objects.create(key="a.b", value=1)
        assert ActionLog.objects.get().actor is None

    def test_anonymous_request_has_no_actor(self, registered):
        request = RequestFactory().get("/")
        request.user = AnonymousUser()
        AuditActorMiddleware(lambda r: Setting.objects.create(key="a.b", value=1))(request)
        assert ActionLog.objects.get().actor is None

    def test_queryset_update_is_not_recorded(self, registered):
        Setting.objects.create(key="a.b", value=1)
        Setting.objects.update(value=5)
        assert [action for action, _ in entries()] == ["create"]  # limite documentado
