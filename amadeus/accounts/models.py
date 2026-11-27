from io import BytesIO

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.core.files.base import ContentFile
from django.db import models, transaction
from django.db.models.functions import Lower
from django.templatetags.static import static
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from PIL import Image, ImageOps

from .validators import validate_profile_image

AVATAR_SIZE = (200, 200)


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError("O e-mail é obrigatório.")
        user = self.model(email=self.normalize_email(email).lower(), **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields["is_staff"] = True
        extra_fields["is_superuser"] = True
        return self._create_user(email, password, **extra_fields)

    def get_by_natural_key(self, email):
        return self.get(email__iexact=email)


class User(AbstractBaseUser, PermissionsMixin):
    """Usuário do Amadeus. A autenticação é feita pelo e-mail.

    Papéis acadêmicos (coordenador, professor, estudante) NÃO são atributos do
    usuário: derivam dos vínculos com categorias e disciplinas, como no legado.
    `is_staff` representa o administrador do sistema.
    """

    class EmailVisibility(models.IntegerChoices):
        EVERYONE = 1, _("Todos")
        COLLEAGUES = 2, _("Somente colegas")
        NOBODY = 3, _("Ninguém")

    email = models.EmailField(_("e-mail"), unique=True)
    first_name = models.CharField(_("nome"), max_length=100)
    last_name = models.CharField(_("sobrenome"), max_length=100)
    social_name = models.CharField(_("nome social"), max_length=100, blank=True)
    description = models.TextField(_("descrição"), blank=True)
    image = models.ImageField(
        _("foto"), upload_to="users/", blank=True, validators=[validate_profile_image]
    )
    show_email = models.PositiveSmallIntegerField(
        _("visibilidade do e-mail"),
        choices=EmailVisibility.choices,
        default=EmailVisibility.EVERYONE,
    )
    is_support = models.BooleanField(
        _("suporte"),
        default=False,
        help_text=_("Usuário que atende o canal de suporte. Existe no máximo um."),
    )
    is_staff = models.BooleanField(_("administrador"), default=False)
    is_active = models.BooleanField(_("ativo"), default=True)
    date_joined = models.DateTimeField(_("data de cadastro"), default=timezone.now)
    updated_at = models.DateTimeField(_("última atualização"), auto_now=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["first_name", "last_name"]

    class Meta:
        verbose_name = _("usuário")
        verbose_name_plural = _("usuários")
        ordering = ["social_name", "first_name", "last_name"]
        constraints = [
            models.UniqueConstraint(Lower("email"), name="accounts_user_email_ci_unique"),
            models.UniqueConstraint(
                fields=["is_support"],
                condition=models.Q(is_support=True),
                name="accounts_user_single_support",
            ),
        ]

    def __str__(self):
        return self.display_name

    def clean(self):
        super().clean()
        self.email = self.__class__.objects.normalize_email(self.email).lower()

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def display_name(self) -> str:
        """Nome exibido: o nome social, quando preenchido; senão nome + sobrenome."""
        return self.social_name or self.full_name

    def get_full_name(self):
        return self.full_name

    def get_short_name(self):
        return self.first_name

    @property
    def image_url(self) -> str:
        if self.image and self.image.storage.exists(self.image.name):
            return self.image.url
        return static("img/no_image.svg")

    def set_avatar(self, uploaded_file) -> None:
        """Recorta a imagem ao centro e reduz para 200x200 px (JPEG)."""
        with Image.open(uploaded_file) as img:
            img = ImageOps.exif_transpose(img).convert("RGB")
            img = ImageOps.fit(img, AVATAR_SIZE, Image.Resampling.LANCZOS)
            buffer = BytesIO()
            img.save(buffer, format="JPEG", quality=85, optimize=True)
        old_name = self.image.name if self.image else None
        self.image.save(f"user_{self.pk or 'new'}.jpg", ContentFile(buffer.getvalue()), save=False)
        if old_name and old_name != self.image.name:
            self.image.storage.delete(old_name)

    @transaction.atomic
    def make_support(self) -> None:
        """Define este usuário como o único usuário de suporte."""
        type(self).objects.filter(is_support=True).exclude(pk=self.pk).update(is_support=False)
        self.is_support = True
        self.save(update_fields=["is_support", "updated_at"])
