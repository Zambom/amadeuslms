import pytest
from django.http import HttpResponse, HttpResponseNotFound
from django.test import RequestFactory
from django.views import View

from amadeus.audit.decorators import AuditedViewMixin, audited
from amadeus.audit.models import ActionLog

pytestmark = pytest.mark.django_db

factory = RequestFactory()


def get(user, path="/x/"):
    request = factory.get(path)
    request.user = user
    return request


@audited(
    "resources",
    "view",
    "pdf",
    scope={"subject_id": "subject_id", "resource_id": "pk", "topic_id": "topic"},
    context=lambda request, **kw: {"path": request.path},
    resource_type="pdf",
)
def pdf_view(request, **kwargs):
    return HttpResponse("ok")


@audited("resources", "view", "pdf")
def missing_view(request, **kwargs):
    return HttpResponseNotFound()


class PdfView(AuditedViewMixin, View):
    audit_event = ("resources", "view", "pdf")
    audit_scope = {"subject_id": "subject_id"}
    audit_resource_type = "pdf"
    audit_methods = ("GET",)

    def get(self, request, **kwargs):
        return HttpResponse("ok")

    def post(self, request, **kwargs):
        return HttpResponse("ok")


class TestDecorator:
    def test_records_event_with_scope_columns(self, user):
        pdf_view(get(user), subject_id="7", pk=42)
        entry = ActionLog.objects.get()
        assert entry.event == "resources/view/pdf"
        assert entry.actor == user
        assert (entry.subject_id, entry.resource_id, entry.resource_type) == (7, 42, "pdf")
        assert entry.topic_id is None  # argumento ausente é ignorado
        assert entry.context == {"path": "/x/"}

    def test_non_numeric_scope_is_ignored_not_fatal(self, user):
        response = pdf_view(get(user), subject_id="abc", pk=1)
        assert response.status_code == 200
        assert ActionLog.objects.get().subject_id is None

    def test_anonymous_is_not_recorded(self):
        from django.contrib.auth.models import AnonymousUser

        pdf_view(get(AnonymousUser()), subject_id=1)
        assert not ActionLog.objects.exists()

    def test_error_response_is_not_recorded(self, user):
        missing_view(get(user))
        assert not ActionLog.objects.exists()

    def test_view_keeps_working_if_logging_fails(self, user, monkeypatch):
        from django.db import DatabaseError

        monkeypatch.setattr(
            ActionLog, "save", lambda *a, **k: (_ for _ in ()).throw(DatabaseError())
        )
        assert pdf_view(get(user), subject_id=1).status_code == 200


class TestMixin:
    def test_records_on_declared_methods_only(self, user):
        view = PdfView.as_view()
        view(get(user), subject_id=3)
        post = factory.post("/x/")
        post.user = user
        view(post, subject_id=3)
        entry = ActionLog.objects.get()
        assert (entry.event, entry.subject_id, entry.resource_type) == (
            "resources/view/pdf",
            3,
            "pdf",
        )

    def test_view_without_event_does_nothing(self, user):
        class Plain(AuditedViewMixin, View):
            def get(self, request):
                return HttpResponse("ok")

        Plain.as_view()(get(user))
        assert not ActionLog.objects.exists()
