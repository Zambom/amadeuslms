from django.core.exceptions import ValidationError
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from amadeus.access.permissions import HasPerm
from amadeus.audit.coverage import AuditCoverageMixin

from . import system_config


class SettingSerializer(serializers.Serializer):
    key = serializers.CharField()
    group = serializers.CharField()
    type = serializers.CharField()
    label = serializers.CharField()
    help_text = serializers.CharField()
    choices = serializers.ListField(allow_null=True)
    default = serializers.JSONField()
    value = serializers.JSONField()


def _serialize(definitions):
    values = system_config.all_values()
    return [
        {
            "key": d.key,
            "group": d.group,
            "type": d.type,
            "label": str(d.label),
            "help_text": str(d.help_text),
            "choices": d.choices,
            "default": d.default,
            "value": values[d.key],
        }
        for d in definitions
    ]


class SystemConfigView(AuditCoverageMixin, APIView):
    """Configurações do sistema (somente administradores).

    GET lista o catálogo com os valores atuais (filtro opcional `?group=`).
    PATCH recebe `{"chave": valor, ...}`; tudo é validado antes de gravar
    e nada é gravado se alguma chave ou valor for inválido.
    """

    audit_events = {"patch": "core/update/settings"}
    permission_classes = [HasPerm("core.manage_settings")]

    @extend_schema(
        parameters=[OpenApiParameter("group", str, description="Filtra por app (ex.: accounts)")],
        responses=SettingSerializer(many=True),
    )
    def get(self, request):
        group = request.query_params.get("group") or None
        return Response(_serialize(system_config.definitions(group)))

    @extend_schema(
        request={"application/json": {"type": "object", "additionalProperties": True}},
        responses=SettingSerializer(many=True),
    )
    def patch(self, request):
        if not isinstance(request.data, dict) or not request.data:
            return Response(
                {"detail": "Envie um objeto {chave: valor}."}, status=status.HTTP_400_BAD_REQUEST
            )
        before = system_config.all_values()
        try:
            changed = system_config.set_many(request.data, user=request.user)
        except ValidationError as exc:
            return Response(exc.message_dict, status=status.HTTP_400_BAD_REQUEST)
        if all(before[key] == value for key, value in changed.items()):
            self.audit_noop()  # nada mudou, então não há o que registrar
        definitions = [system_config.definition(key) for key in sorted(changed)]
        return Response(_serialize(definitions))
