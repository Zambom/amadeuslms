from django.db.models import Count
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from amadeus.access import catalog, scopes, services
from amadeus.access.models import Role, RoleAssignment
from amadeus.access.permissions import HasPerm
from amadeus.audit.coverage import AuditCoverageMixin

from .serializers import (
    AssignmentSerializer,
    PermissionSerializer,
    ReassignSerializer,
    RoleSerializer,
)


class PermissionCatalogView(APIView):
    """Catálogo de permissões declarado pelos apps (somente leitura).

    Filtro `?scope=` lista só as que podem ser concedidas naquele escopo.
    """

    permission_classes = [HasPerm("access.manage_roles")]

    @extend_schema(
        parameters=[OpenApiParameter("scope", str, description="Ex.: system")],
        responses=PermissionSerializer(many=True),
    )
    def get(self, request):
        scope = request.query_params.get("scope") or None
        return Response(PermissionSerializer(catalog.definitions(scope), many=True).data)


class RoleViewSet(AuditCoverageMixin, viewsets.ModelViewSet):
    """Papéis configuráveis.

    Regras (respostas 409): papel do sistema não é removido; papel em uso só é
    removido depois de mover os vínculos (`POST /roles/{id}/reassign/`); o
    Administrador não tem permissões editáveis. O escopo não muda depois de criado.
    """

    audit_events = {
        "create": "access/create/role",
        "update": "access/update/role",
        "partial_update": "access/update/role",
        "destroy": "access/delete/role",
        "reassign": "access/reassign/role",
    }
    serializer_class = RoleSerializer
    permission_classes = [HasPerm("access.manage_roles", read="access.assign_roles")]
    filterset_fields = ["scope", "is_protected"]
    search_fields = ["name", "slug"]
    ordering_fields = ["name", "scope"]

    def get_queryset(self):
        return Role.objects.annotate(assignment_count=Count("assignments")).order_by(
            "scope", "name"
        )

    def get_permissions(self):
        # Quem gerencia papéis também pode lê-los, mesmo sem `assign_roles`.
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            from amadeus.access import resolver

            if resolver.has_perm(self.request.user, "access.manage_roles"):
                return [HasPerm("access.manage_roles")()]
        return super().get_permissions()

    def perform_create(self, serializer):
        data = serializer.validated_data
        serializer.instance = services.create_role(
            name=data["name"],
            scope=data.get("scope", "system"),
            permissions=data.get("permissions", []),
            description=data.get("description", ""),
            actor=self.request.user,
        )

    def perform_update(self, serializer):
        role = serializer.instance
        before = role.updated_at
        data = serializer.validated_data
        role = services.update_role(
            role,
            name=data.get("name"),
            description=data.get("description"),
            permissions=data.get("permissions"),
            actor=self.request.user,
        )
        if role.updated_at == before:
            self.audit_noop()
        serializer.instance = self.get_queryset().get(pk=role.pk)

    def perform_destroy(self, instance):
        services.delete_role(instance, actor=self.request.user)

    @extend_schema(request=ReassignSerializer, responses={200: {"type": "object"}})
    @action(detail=True, methods=["post"])
    def reassign(self, request, pk=None):
        """Move todos os vínculos deste papel para outro do mesmo escopo."""
        role = self.get_object()
        serializer = ReassignSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        moved = services.reassign_role(
            role, serializer.validated_data["target"], actor=request.user
        )
        return Response({"moved": moved})


class AssignmentViewSet(
    AuditCoverageMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Vínculos de usuários com papéis.

    POST `{"user": id, "role": id, "scope_id": id?}`: `scope_id` só para papéis de
    categoria ou disciplina. DELETE desfaz o vínculo; o último Administrador ativo não
    pode ser desvinculado (409).
    """

    audit_events = {"create": "access/assign/assignment", "destroy": "access/unassign/assignment"}
    serializer_class = AssignmentSerializer
    permission_classes = [HasPerm("access.assign_roles")]
    filterset_fields = ["user", "role", "scope_type", "scope_id"]
    queryset = RoleAssignment.objects.select_related("user", "role")

    def perform_create(self, serializer):
        data = serializer.validated_data
        role = data["role"]
        obj = None
        if data.get("scope_id") is not None:
            if role.scope == "system":
                raise ValidationError({"scope_id": "Papel de sistema não recebe scope_id."})
            model = scopes.get(role.scope).model
            obj = model._default_manager.filter(pk=data["scope_id"]).first()
            if obj is None:
                raise ValidationError({"scope_id": "Escopo não encontrado."})
        serializer.instance = services.assign_role(data["user"], role, obj, actor=self.request.user)

    def perform_destroy(self, instance):
        services.unassign(instance, actor=self.request.user)

    def create(self, request, *args, **kwargs):
        response = super().create(request, *args, **kwargs)
        response.status_code = status.HTTP_201_CREATED
        return response
