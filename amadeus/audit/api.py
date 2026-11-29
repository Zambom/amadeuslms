import django_filters
import django_filters.rest_framework
from rest_framework import pagination, serializers, viewsets

from amadeus.access.permissions import HasPerm

from .models import ActionLog


class ActionLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = ActionLog
        fields = [
            "id",
            "created_at",
            "actor",
            "actor_email",
            "actor_name",
            "component",
            "action",
            "resource",
            "category_id",
            "subject_id",
            "topic_id",
            "resource_id",
            "resource_type",
            "context",
        ]
        read_only_fields = fields


class ActionLogFilter(django_filters.FilterSet):
    created_after = django_filters.IsoDateTimeFilter(field_name="created_at", lookup_expr="gte")
    created_before = django_filters.IsoDateTimeFilter(field_name="created_at", lookup_expr="lt")

    class Meta:
        model = ActionLog
        fields = [
            "actor",
            "component",
            "action",
            "resource",
            "category_id",
            "subject_id",
            "topic_id",
            "resource_id",
            "resource_type",
        ]


class ActionLogPagination(pagination.CursorPagination):
    """Paginação por cursor: não faz COUNT(*) e não degrada em páginas distantes."""

    ordering = ("-created_at", "-id")
    page_size = 50
    max_page_size = 500
    page_size_query_param = "page_size"


class ActionLogViewSet(viewsets.ReadOnlyModelViewSet):
    """Registro de ações (somente leitura; permissão `audit.view`).

    Filtros: `actor`, `component`, `action`, `resource`, `category_id`, `subject_id`,
    `topic_id`, `resource_id`, `resource_type`, `created_after` e `created_before`
    (ISO 8601; o intervalo é [created_after, created_before)).
    Na v1 qualquer usuário autenticado podia criar, alterar e apagar logs.
    """

    queryset = ActionLog.objects.all()
    serializer_class = ActionLogSerializer
    permission_classes = [HasPerm("audit.view")]
    filterset_class = ActionLogFilter
    pagination_class = ActionLogPagination
    filter_backends = [django_filters.rest_framework.DjangoFilterBackend]
