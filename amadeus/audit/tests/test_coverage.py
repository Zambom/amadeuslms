"""Toda rota mutável da API é auditada ou isenta, com motivo (amadeus/audit/coverage.py)."""

import pytest
from django.urls import URLPattern, URLResolver, get_resolver, reverse
from rest_framework.permissions import SAFE_METHODS

from amadeus.audit.coverage import (
    MUTATING,
    AuditCoverageError,
    AuditCoverageMixin,
    ViewAuditCoverageMixin,
)
from amadeus.audit.models import ActionLog

API_PREFIX = "api/v1/"


def iter_routes(patterns=None, prefix=""):
    for pattern in patterns if patterns is not None else get_resolver().url_patterns:
        if isinstance(pattern, URLResolver):
            yield from iter_routes(pattern.url_patterns, prefix + str(pattern.pattern))
        elif isinstance(pattern, URLPattern):
            yield prefix + str(pattern.pattern), pattern.callback


def mutable_actions():
    """(rota, classe da view, chave da ação) de cada método que altera dados na API."""
    found = []
    for route, callback in iter_routes():
        if not route.startswith(API_PREFIX):
            continue
        cls = getattr(callback, "cls", None) or getattr(callback, "view_class", None)
        if cls is None:
            continue
        actions = getattr(callback, "actions", None)
        if actions:  # ViewSet: método HTTP -> ação
            pairs = [(m, a) for m, a in actions.items()]
        else:  # APIView: o método HTTP é a chave
            pairs = [(m, m) for m in cls.http_method_names if hasattr(cls, m)]
        for method, key in pairs:
            if method.upper() not in SAFE_METHODS and method != "options":
                found.append((route, cls, key))
    return found


def test_the_api_has_mutable_routes_to_check():
    keys = {(cls.__name__, key) for _, cls, key in mutable_actions()}
    assert ("UserViewSet", "create") in keys
    assert ("SystemConfigView", "patch") in keys
    assert ("ObtainTokenView", "post") in keys


@pytest.mark.parametrize(
    "route,cls,key", mutable_actions(), ids=lambda v: getattr(v, "__name__", v)
)
def test_every_mutable_route_declares_an_event_or_an_exemption(route, cls, key):
    assert issubclass(cls, AuditCoverageMixin), (
        f"{cls.__name__} ({route}) altera dados mas não herda AuditCoverageMixin"
    )
    events = getattr(cls, "audit_events", {})
    exempt = getattr(cls, "audit_exempt", {})
    assert key in events or key in exempt, (
        f"{cls.__name__}.{key} ({route}): declare o evento em audit_events "
        "ou o motivo da isenção em audit_exempt"
    )
    if key in exempt:
        assert exempt[key].strip(), f"{cls.__name__}.{key}: a isenção precisa de um motivo"
        assert key not in events, f"{cls.__name__}.{key} não pode estar nos dois"
    else:
        assert events[key].count("/") == 2, f"{cls.__name__}.{key}: use 'componente/ação/recurso'"


@pytest.mark.django_db
class TestEnforcement:
    def test_missing_event_is_detected(self, api_client, admin_user, monkeypatch):
        """Se uma ação declara o evento e deixa de gravá-lo, o teste da rota falha."""
        from amadeus.accounts.api.views import UserViewSet

        monkeypatch.setattr("amadeus.accounts.events.user_created", lambda actor, user: None)
        api_client.force_authenticate(admin_user)
        payload = {
            "email": "novo@example.com",
            "first_name": "No",
            "last_name": "Vo",
            "password": "Senha-Forte-123",
        }
        assert "create" in UserViewSet.audit_events
        with pytest.raises(AuditCoverageError, match="user/create/user"):
            api_client.post(reverse("api:user-list"), payload)

    def test_enforcement_is_off_when_disabled(self, api_client, admin_user, monkeypatch, settings):
        settings.AUDIT_ENFORCE_COVERAGE = False
        monkeypatch.setattr("amadeus.accounts.events.user_created", lambda actor, user: None)
        api_client.force_authenticate(admin_user)
        response = api_client.post(
            reverse("api:user-list"),
            {
                "email": "novo@example.com",
                "first_name": "No",
                "last_name": "Vo",
                "password": "Senha-Forte-123",
            },
        )
        assert response.status_code == 201

    def test_failed_request_is_not_checked(self, api_client, admin_user):
        api_client.force_authenticate(admin_user)
        response = api_client.post(reverse("api:user-list"), {})
        assert response.status_code == 400
        assert not ActionLog.objects.exists()

    def test_noop_patch_is_allowed(self, api_client, admin_user):
        api_client.force_authenticate(admin_user)
        response = api_client.patch(reverse("api:settings"), {"accounts.allow_signup": True})
        assert response.status_code == 200
        assert not ActionLog.objects.exists()


# Views de tela ------------------------------------------------------------------

SKIP_PREFIXES = ("api/", "admin/", "static/", "media/", "uploads/")


def screen_routes():
    """(rota, view, chaves mutáveis ou None) das telas: classes pelo método
    implementado; funções exigem a declaração de `@audit_view`."""
    found = []
    for route, callback in iter_routes():
        if route.startswith(SKIP_PREFIXES) or route.startswith("^"):
            continue
        cls = getattr(callback, "view_class", None)
        if cls is not None:
            keys = [m for m in MUTATING if hasattr(cls, m)]
            if keys:
                found.append((route, cls, keys))
        else:
            found.append((route, callback, None))
    return found


@pytest.mark.parametrize(
    "route,view,keys", screen_routes(), ids=lambda v: getattr(v, "__name__", v)
)
def test_every_screen_route_declares_audit(route, view, keys):
    name = view.__name__
    if keys is None:  # view de função
        assert hasattr(view, "audit_safe_only"), (
            f"{name} ({route}): decore com @audit_view(...) declarando eventos, isenções "
            "ou safe_only=True"
        )
        if view.audit_safe_only:
            return
        keys = sorted(set(view.audit_events) | set(view.audit_exempt))
        assert keys, f"{name}: declare ao menos um método"
    else:
        assert issubclass(view, ViewAuditCoverageMixin), (
            f"{name} ({route}) aceita {keys} mas não herda ViewAuditCoverageMixin"
        )
    for key in keys:
        if hasattr(view, "audit_declaration"):
            events, exempt = view.audit_declaration(key), view.audit_exemption(key)
        else:
            events, exempt = view.audit_events.get(key), view.audit_exempt.get(key)
        assert events or exempt, f"{name}.{key} ({route}): declare evento ou isenção"
        if exempt:
            assert exempt.strip(), f"{name}.{key}: a isenção precisa de motivo"
