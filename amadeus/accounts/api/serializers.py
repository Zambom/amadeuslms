from django.contrib.auth import password_validation
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from amadeus.accounts.models import User
from amadeus.accounts.validators import validate_profile_image
from amadeus.core import system_config


class TokenRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)


class BaseUserSerializer(serializers.ModelSerializer):
    display_name = serializers.CharField(read_only=True)
    image = serializers.ImageField(
        required=False, allow_null=True, write_only=True, validators=[validate_profile_image]
    )
    image_url = serializers.SerializerMethodField()

    def get_image_url(self, obj) -> str:
        request = self.context.get("request")
        url = obj.image_url
        return request.build_absolute_uri(url) if request else url

    def _apply_image(self, user, image):
        if image:
            user.set_avatar(image)
        elif image is None and user.image:
            user.image.delete(save=False)


class RoleSummarySerializer(serializers.Serializer):
    """Vínculo resumido, para exibir junto do usuário."""

    id = serializers.IntegerField()
    role = serializers.CharField(source="role.slug")
    role_name = serializers.CharField(source="role.name")
    scope_type = serializers.CharField()
    scope_id = serializers.IntegerField(allow_null=True)


class AdminUserSerializer(BaseUserSerializer):
    roles = RoleSummarySerializer(source="role_assignments", many=True, read_only=True)
    password = serializers.CharField(
        write_only=True,
        required=False,
        allow_blank=True,
        trim_whitespace=False,
        style={"input_type": "password"},
    )

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "first_name",
            "last_name",
            "social_name",
            "display_name",
            "description",
            "show_email",
            "image",
            "image_url",
            "is_staff",
            "is_active",
            "roles",
            "date_joined",
            "last_login",
            "password",
        ]
        read_only_fields = ["roles", "date_joined", "last_login"]

    def validate_email(self, value):
        value = value.lower()
        qs = User.objects.filter(email__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(_("Já existe um usuário com este e-mail."))
        return value

    def validate(self, attrs):
        password = attrs.get("password")
        if not self.instance and not password:
            raise serializers.ValidationError({"password": _("A senha é obrigatória na criação.")})
        if password:
            candidate = self.instance or User(
                **{k: v for k, v in attrs.items() if k not in {"password", "image"}}
            )
            password_validation.validate_password(password, candidate)
        return attrs

    def create(self, validated_data):
        image = validated_data.pop("image", None)
        password = validated_data.pop("password")
        user = User(**validated_data)
        user.set_password(password)
        user.save()
        if image:
            self._apply_image(user, image)
            user.save(update_fields=["image"])
        return user

    def update(self, instance, validated_data):
        has_image = "image" in validated_data
        image = validated_data.pop("image", None)
        password = validated_data.pop("password", None)  # em branco mantém a senha atual
        for field, value in validated_data.items():
            setattr(instance, field, value)
        if password:
            instance.set_password(password)
        if has_image:
            self._apply_image(instance, image)
        instance.save()
        return instance


class MeSerializer(BaseUserSerializer):
    """Perfil do próprio usuário: respeita as mesmas travas da tela de perfil.

    `permissions` lista as permissões que o usuário tem no sistema (para o app
    decidir o que mostrar); permissões em categorias e disciplinas vêm em `roles`.
    """

    roles = RoleSummarySerializer(source="role_assignments", many=True, read_only=True)
    permissions = serializers.SerializerMethodField()

    def get_permissions(self, obj) -> list[str]:
        from amadeus.access import catalog, resolver

        return [d.key for d in catalog.definitions() if resolver.has_perm(obj, d.key)]

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "first_name",
            "last_name",
            "social_name",
            "display_name",
            "description",
            "show_email",
            "image",
            "image_url",
            "roles",
            "permissions",
            "date_joined",
        ]
        read_only_fields = ["first_name", "last_name", "roles", "permissions", "date_joined"]

    def validate(self, attrs):
        if "email" in attrs and not system_config.get("accounts.allow_email_change"):
            raise serializers.ValidationError(
                {"email": _("A alteração de e-mail está desabilitada.")}
            )
        if "social_name" in attrs and not system_config.get("accounts.allow_social_name_change"):
            raise serializers.ValidationError(
                {"social_name": _("A alteração do nome social está desabilitada.")}
            )
        if "email" in attrs:
            attrs["email"] = attrs["email"].lower()
            if (
                User.objects.filter(email__iexact=attrs["email"])
                .exclude(pk=self.instance.pk)
                .exists()
            ):
                raise serializers.ValidationError(
                    {"email": _("Já existe um usuário com este e-mail.")}
                )
        return attrs

    def update(self, instance, validated_data):
        has_image = "image" in validated_data
        image = validated_data.pop("image", None)
        for field, value in validated_data.items():
            setattr(instance, field, value)
        if has_image:
            self._apply_image(instance, image)
        instance.save()
        return instance
