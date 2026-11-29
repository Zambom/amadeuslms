from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from amadeus.access.services import AccessError

CONFLICT_CODES = {"protected", "in_use", "last_admin", "duplicate"}


def exception_handler(exc, context):
    """Converte `AccessError` (regras de papéis) em resposta da API.

    Conflitos de estado (papel protegido, em uso, último administrador, duplicado)
    viram 409; o resto, 400. Formato: {"detail": "...", "code": "..."}.
    """
    if isinstance(exc, AccessError):
        code = getattr(exc, "code", None) or "invalid"
        http = status.HTTP_409_CONFLICT if code in CONFLICT_CODES else status.HTTP_400_BAD_REQUEST
        return Response({"detail": exc.messages[0], "code": code}, status=http)
    if isinstance(exc, DjangoValidationError):
        return Response({"detail": exc.messages}, status=status.HTTP_400_BAD_REQUEST)
    return drf_exception_handler(exc, context)
