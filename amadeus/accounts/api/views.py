from django.contrib.auth import authenticate
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status, viewsets
from rest_framework.authtoken.models import Token
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from amadeus.accounts import events
from amadeus.accounts.models import User
from amadeus.accounts.services import designate_support, ensure_can_login
from amadeus.accounts.services_deletion import delete_user
from amadeus.audit.coverage import AuditCoverageMixin
from amadeus.core.permissions import IsSystemAdmin

from .serializers import AdminUserSerializer, MeSerializer, TokenRequestSerializer


class ObtainTokenView(AuditCoverageMixin, APIView):
    """Troca e-mail e senha por um token de API.

    A identidade nas demais chamadas vem SEMPRE do token (no legado vinha de um
    campo `email` no corpo da requisição).
    """

    audit_events = {"post": "user/access/system"}
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    @extend_schema(request=TokenRequestSerializer, responses={200: {"type": "object"}})
    def post(self, request):
        serializer = TokenRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = authenticate(request, **serializer.validated_data)
        if user is None:
            raise serializers.ValidationError({"detail": _("E-mail ou senha incorretos.")})
        try:
            ensure_can_login(user)
        except DjangoValidationError as exc:
            return Response({"detail": exc.messages[0]}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        token, _created = Token.objects.get_or_create(user=user)
        events.token_issued(user)
        return Response({"token": token.key})


class UserViewSet(AuditCoverageMixin, viewsets.ModelViewSet):
    """Gestão de usuários (administradores) e do próprio perfil (`/users/me/`)."""

    audit_events = {
        "create": "user/create/user",
        "update": "user/update/user",
        "partial_update": "user/update/user",
        "destroy": "user/delete/user",
        "me": "user/edit_profile/user",
        "make_support": "user/make_support/user",
    }
    queryset = User.objects.all()
    serializer_class = AdminUserSerializer
    permission_classes = [IsSystemAdmin]
    search_fields = ["email", "first_name", "last_name", "social_name"]
    ordering_fields = ["first_name", "last_name", "social_name", "email", "date_joined"]
    filterset_fields = ["is_staff", "is_active", "is_support"]

    def perform_create(self, serializer):
        events.user_created(self.request.user, serializer.save())

    def perform_update(self, serializer):
        data = serializer.validated_data
        user = serializer.save()
        events.user_updated(
            self.request.user, user, fields=data, password_changed=bool(data.get("password"))
        )

    def destroy(self, request, *args, **kwargs):
        user = self.get_object()
        blockers = delete_user(user, actor=request.user)
        if blockers:
            return Response(
                {
                    "detail": _("O usuário possui vínculos e não pode ser excluído."),
                    "blockers": blockers,
                },
                status=status.HTTP_409_CONFLICT,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(responses=MeSerializer)
    @action(
        detail=False,
        methods=["get", "patch"],
        permission_classes=[IsAuthenticated],
        serializer_class=MeSerializer,
    )
    def me(self, request):
        if request.method == "GET":
            return Response(MeSerializer(request.user, context={"request": request}).data)
        serializer = MeSerializer(
            request.user,
            data=request.data,
            partial=True,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        events.profile_updated(request.user, channel="api", fields=serializer.validated_data)
        return Response(serializer.data)

    @action(detail=True, methods=["post"], url_path="make-support")
    def make_support(self, request, pk=None):
        user = self.get_object()
        designate_support(user, actor=request.user)
        return Response(self.get_serializer(user).data)
