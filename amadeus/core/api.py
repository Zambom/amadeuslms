from rest_framework import generics, serializers

from .models import SystemSettings
from .permissions import IsSystemAdmin


class SystemSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = SystemSettings
        fields = [
            "allow_signup",
            "maintenance_mode",
            "allow_email_change",
            "allow_social_name_change",
        ]


class SystemSettingsView(generics.RetrieveUpdateAPIView):
    """Leitura e alteração das configurações globais (somente administradores)."""

    serializer_class = SystemSettingsSerializer
    permission_classes = [IsSystemAdmin]

    def get_object(self):
        return SystemSettings.load()
