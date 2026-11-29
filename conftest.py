import io

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from rest_framework.test import APIClient

from amadeus.accounts.tests.factories import UserFactory

PASSWORD = "Senha-Forte-123"


@pytest.fixture(autouse=True)
def _isolated(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "media"
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
    settings.AUDIT_ENFORCE_COVERAGE = True
    settings.STORAGES = {
        **settings.STORAGES,
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def password():
    return PASSWORD


@pytest.fixture
def user(db):
    return UserFactory(password=PASSWORD)


@pytest.fixture
def admin_user(db):
    """Usuário com o papel Administrador (v1: is_staff)."""
    from amadeus.access.models import Role, RoleAssignment

    user = UserFactory(password=PASSWORD)
    RoleAssignment.objects.create(user=user, role=Role.objects.get(slug="admin"))
    return user


@pytest.fixture
def make_user_with_perms(db):
    """Cria um usuário com um papel de sistema contendo só as permissões dadas."""
    from amadeus.access.models import Role, RoleAssignment

    counter = {"n": 0}

    def _make(*keys, **user_kwargs):
        counter["n"] += 1
        role = Role.objects.create(
            name=f"Papel de teste {counter['n']}",
            slug=f"papel-teste-{counter['n']}",
            permissions=sorted(keys),
        )
        user_kwargs.setdefault("password", PASSWORD)
        user = UserFactory(**user_kwargs)
        RoleAssignment.objects.create(user=user, role=role)
        return user

    return _make


@pytest.fixture
def api_client():
    return APIClient()


def make_image(fmt="PNG", size=(400, 300), name=None):
    buffer = io.BytesIO()
    Image.new("RGB", size, "red").save(buffer, format=fmt)
    ext = {"PNG": "png", "JPEG": "jpg", "GIF": "gif"}[fmt]
    content_type = {"PNG": "image/png", "JPEG": "image/jpeg", "GIF": "image/gif"}[fmt]
    return SimpleUploadedFile(name or f"foto.{ext}", buffer.getvalue(), content_type=content_type)


@pytest.fixture
def image_factory():
    return make_image
