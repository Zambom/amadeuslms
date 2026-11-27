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

from amadeus.accounts.models import User
from amadeus.accounts.services import ensure_can_login
from amadeus.accounts.services_deletion import deletion_blockers
from amadeus.core.models import SystemSettings
from amadeus.core.permissions import IsSystemAdmin

from .serializers import AdminUserSerializer, MeSerializer, TokenRequestSerializer


class ObtainTokenView(APIView):
    """Troca e-mail e senha por um token de API.

    A identidade nas demais chamadas vem SEMPRE do token (no legado vinha de um
    campo `email` no corpo da requisição).
    """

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
        return Response({"token": token.key})


class UserViewSet(viewsets.ModelViewSet):
    """Gestão de usuários (administradores) e do próprio perfil (`/users/me/`)."""

    queryset = User.objects.all()
    serializer_class = AdminUserSerializer
    permission_classes = [IsSystemAdmin]
    search_fields = ["email", "first_name", "last_name", "social_name"]
    ordering_fields = ["first_name", "last_name", "social_name", "email", "date_joined"]
    filterset_fields = ["is_staff", "is_active", "is_support"]

    def destroy(self, request, *args, **kwargs):
        user = self.get_object()
        blockers = deletion_blockers(user)
        if blockers:
            return Response(
                {
                    "detail": _("O usuário possui vínculos e não pode ser excluído."),
                    "blockers": blockers,
                },
                status=status.HTTP_409_CONFLICT,
            )
        if user.image:
            user.image.delete(save=False)
        user.delete()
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
            context={"request": request, "settings": SystemSettings.load()},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    @action(detail=True, methods=["post"], url_path="make-support")
    def make_support(self, request, pk=None):
        user = self.get_object()
        user.make_support()
        return Response(self.get_serializer(user).data)
