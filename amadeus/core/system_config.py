"""Configurações do sistema: catálogo tipado em código + valores no banco.

Cada app declara as suas configurações em `<app>/sysconfig.py`::

    from django import forms
    from amadeus.core.system_config import register

    register(
        "accounts.allow_signup",
        forms.BooleanField(required=False),
        default=True,
        label=_("Permitir auto-cadastro de usuários"),
    )

E lê/grava por este módulo::

    from amadeus.core import system_config
    system_config.get("accounts.allow_signup")
    system_config.set_value("accounts.allow_signup", False, user=request.user)

O banco (`core.Setting`) só tem registro das configurações já alteradas; as
demais usam o padrão do catálogo. Valores lidos do banco são revalidados: um
valor inválido (ex.: gravado por fora da aplicação) é ignorado e vale o padrão.
"""

import copy
import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from django import forms
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import transaction
from django.dispatch import Signal
from django.utils.translation import gettext_lazy as _

logger = logging.getLogger(__name__)

CACHE_KEY = "core:system-config:v1"
CACHE_TIMEOUT = 300

_FIELD_TYPES = {
    # Ordem importa: subclasses antes das classes-base (FloatField herda de IntegerField).
    forms.BooleanField: "boolean",
    forms.FloatField: "number",
    forms.IntegerField: "integer",
    forms.URLField: "url",
    forms.EmailField: "email",
    forms.ChoiceField: "choice",
    forms.CharField: "string",
}


@dataclass(frozen=True)
class SettingDefinition:
    key: str
    field: forms.Field
    default: Any
    label: str
    help_text: str = ""

    @property
    def group(self) -> str:
        return self.key.split(".", 1)[0]

    @property
    def type(self) -> str:
        for field_class, name in _FIELD_TYPES.items():
            if isinstance(self.field, field_class):
                return name
        return "string"

    @property
    def choices(self) -> list[list[Any]] | None:
        choices = getattr(self.field, "choices", None)
        return [[value, str(text)] for value, text in choices] if choices else None

    def clean(self, value: Any) -> Any:
        """Valida e converte o valor; levanta ValidationError se inválido."""
        field = copy.deepcopy(self.field)
        return field.clean(value)

    def form_field(self) -> forms.Field:
        field = copy.deepcopy(self.field)
        field.label = self.label
        field.help_text = self.help_text
        field.initial = self.default
        return field


_registry: dict[str, SettingDefinition] = {}

# Enviado por `set_many` dentro da transação, só com as chaves cujo valor mudou.
# Argumentos: `changes` = {chave: {"old": valor, "new": valor}} e `user`.
# Valores de campos com widget de senha chegam mascarados ("***").
settings_changed = Signal()

MASK = "***"


def _is_secret(key: str) -> bool:
    return isinstance(_registry[key].field.widget, forms.PasswordInput)


def group_label(group: str) -> str:
    """Nome legível do grupo: o verbose_name do app cujo label é `group`."""
    from django.apps import apps

    try:
        return str(apps.get_app_config(group).verbose_name)
    except LookupError:
        return group


def register(
    key: str, field: forms.Field, *, default: Any, label: str, help_text: str = ""
) -> None:
    """Declara uma configuração. A chave segue o formato `<app>.<nome>`."""
    if "." not in key:
        raise ValueError(f"Chave de configuração deve ser '<app>.<nome>': {key!r}")
    if key in _registry:
        raise ValueError(f"Configuração já registrada: {key!r}")
    definition = SettingDefinition(key, field, default, label, help_text)
    if definition.clean(default) != default:
        raise ValueError(f"Padrão de {key!r} muda ao ser validado; use o valor já normalizado.")
    _registry[key] = definition


def definitions(group: str | None = None) -> list[SettingDefinition]:
    items = sorted(_registry.values(), key=lambda d: d.key)
    return [d for d in items if group is None or d.group == group]


def definition(key: str) -> SettingDefinition:
    try:
        return _registry[key]
    except KeyError:
        raise KeyError(f"Configuração não registrada: {key!r}") from None


def all_values() -> dict[str, Any]:
    """Todas as configurações com o valor efetivo (banco ou padrão), em cache."""
    values = cache.get(CACHE_KEY)
    if values is None:
        values = _load_from_db()
        cache.set(CACHE_KEY, values, CACHE_TIMEOUT)
    return values


def get(key: str) -> Any:
    definition(key)  # falha cedo para chave inexistente
    return all_values()[key]


def grouped_values() -> dict[str, dict[str, Any]]:
    """Valores aninhados por app, para uso em templates: `config.accounts.allow_signup`."""
    grouped: dict[str, dict[str, Any]] = {}
    for key, value in all_values().items():
        group, name = key.split(".", 1)
        grouped.setdefault(group, {})[name] = value
    return grouped


def set_many(changes: Mapping[str, Any], *, user=None) -> dict[str, Any]:
    """Valida todas as alterações e grava de uma vez (tudo ou nada).

    Levanta ValidationError com `{chave: [mensagens]}` se alguma for inválida.
    """
    from .models import Setting

    errors: dict[str, list[str]] = {}
    cleaned: dict[str, Any] = {}
    for key, raw in changes.items():
        if key not in _registry:
            errors[key] = [str(_("Configuração inexistente."))]
            continue
        try:
            cleaned[key] = _registry[key].clean(raw)
        except ValidationError as exc:
            errors[key] = exc.messages
    if errors:
        raise ValidationError(errors)

    actor = user if getattr(user, "is_authenticated", False) else None
    previous = all_values()
    diff = {
        key: {
            "old": MASK if _is_secret(key) else previous[key],
            "new": MASK if _is_secret(key) else value,
        }
        for key, value in cleaned.items()
        if previous[key] != value
    }
    with transaction.atomic():
        for key, value in cleaned.items():
            Setting.objects.update_or_create(
                key=key, defaults={"value": value, "updated_by": actor}
            )
        transaction.on_commit(invalidate_cache)
        if diff:
            # Dentro da transação: quem grava o registro (auditoria) desfaz junto se
            # a alteração for desfeita.
            settings_changed.send(sender=Setting, changes=diff, user=actor)
    invalidate_cache()
    return cleaned


def set_value(key: str, value: Any, *, user=None) -> Any:
    return set_many({key: value}, user=user)[key]


def invalidate_cache() -> None:
    cache.delete(CACHE_KEY)


def _load_from_db() -> dict[str, Any]:
    from .models import Setting

    values = {key: d.default for key, d in _registry.items()}
    for key, stored in Setting.objects.filter(key__in=_registry).values_list("key", "value"):
        try:
            values[key] = _registry[key].clean(stored)
        except ValidationError:
            logger.warning("Valor inválido no banco para %s; usando o padrão.", key)
    return values
