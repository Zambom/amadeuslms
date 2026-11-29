from rest_framework import serializers

from amadeus.access import catalog, scopes
from amadeus.access.models import Role, RoleAssignment


class PermissionSerializer(serializers.Serializer):
    key = serializers.CharField()
    label = serializers.CharField()
    help_text = serializers.CharField()
    group = serializers.CharField()
    group_label = serializers.CharField()
    scopes = serializers.ListField(child=serializers.CharField())
    designation = serializers.BooleanField()

    def to_representation(self, d):
        return {
            "key": d.key,
            "label": str(d.label),
            "help_text": str(d.help_text),
            "group": d.group,
            "group_label": catalog.group_label(d.group),
            "scopes": list(d.scopes),
            "designation": d.designation,
        }


class RoleSerializer(serializers.ModelSerializer):
    assignment_count = serializers.IntegerField(read_only=True)
    scope = serializers.ChoiceField(choices=[], required=False)
    permissions = serializers.ListField(child=serializers.CharField(), required=False)

    class Meta:
        model = Role
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "scope",
            "permissions",
            "grants_all",
            "is_protected",
            "assignment_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["slug", "grants_all", "is_protected", "created_at", "updated_at"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["scope"].choices = scopes.choices()
        if self.instance is not None and not isinstance(self.instance, list | tuple):
            # O escopo não muda depois de criado.
            self.fields["scope"].read_only = True


class ReassignSerializer(serializers.Serializer):
    target = serializers.PrimaryKeyRelatedField(queryset=Role.objects.all())


class AssignmentSerializer(serializers.ModelSerializer):
    role_name = serializers.CharField(source="role.name", read_only=True)
    user_name = serializers.CharField(source="user.display_name", read_only=True)
    user_email = serializers.CharField(source="user.email", read_only=True)
    scope_type = serializers.CharField(read_only=True)

    class Meta:
        model = RoleAssignment
        fields = [
            "id",
            "user",
            "user_name",
            "user_email",
            "role",
            "role_name",
            "scope_type",
            "scope_id",
            "created_at",
            "created_by",
        ]
        read_only_fields = ["created_at", "created_by"]
        validators = []  # duplicidade tratada pelo serviço (409)
