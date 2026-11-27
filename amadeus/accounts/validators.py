from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _
from PIL import Image

MAX_IMAGE_SIZE = 10 * 1024 * 1024  # 10 MB (regra herdada do legado)
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG"}


def validate_profile_image(file) -> None:
    """Aceita somente JPEG/PNG de até 10 MB, conferindo o conteúdo real do arquivo."""
    if file.size > MAX_IMAGE_SIZE:
        raise ValidationError(_("A imagem deve ter no máximo 10 MB."), code="file_too_large")
    try:
        position = file.tell() if hasattr(file, "tell") else 0
        with Image.open(file) as img:
            fmt = img.format
        file.seek(position)
    except Exception as exc:
        raise ValidationError(_("Arquivo de imagem inválido."), code="invalid_image") from exc
    if fmt not in ALLOWED_IMAGE_FORMATS:
        raise ValidationError(_("Envie uma imagem JPEG ou PNG."), code="invalid_format")
