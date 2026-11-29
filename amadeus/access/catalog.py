"""Catálogo de permissões, declarado em código por cada app.

Cada app declara as suas em `<app>/perms.py`::

    from amadeus.access.catalog import register
    register(
        "subjects.edit",
        label=_("Editar disciplina"),
        scopes=["system", "category", "subject"],
    )

A permissão só existe no código: o administrador monta papéis com as permissões do
catálogo, mas não cria permissões (sem código que a verifique, ela não faria nada).
`scopes` diz em quais tipos de escopo a permissão pode ser concedida; um papel só
aceita permissões válidas para o seu escopo.

`designation=True` marca uma **permissão de designação**: ela não diz só o que a pessoa
pode fazer, mas também para quem o trabalho vai (ex.: `support.attend` coloca a pessoa
na fila do suporte). Permissão de designação só vale quando um papel a concede de forma
explícita: o Administrador ("concede todas") e o superusuário não a recebem
automaticamente. Ver docs/arquitetura.md, "Papéis e
permissões".
"""

from dataclasses import dataclass

from django.utils.translation import gettext_lazy as _

SYSTEM = "system"


@dataclass(frozen=True)
class PermissionDefinition:
    key: str
    label: str
    scopes: tuple[str, ...]
    help_text: str = ""
    designation: bool = False

    @property
    def group(self) -> str:
        return self.key.split(".", 1)[0]


_registry: dict[str, PermissionDefinition] = {}
_group_labels: dict[str, str] = {}


def register(
    key: str, *, label: str, scopes=(SYSTEM,), help_text: str = "", designation: bool = False
) -> None:
    """Declara uma permissão. A chave segue o formato `<grupo>.<ação>`."""
    if key.count(".") != 1 or not all(key.split(".")):
        raise ValueError(f"Chave de permissão deve ser '<grupo>.<ação>': {key!r}")
    if key in _registry:
        raise ValueError(f"Permissão já registrada: {key!r}")
    scopes = tuple(scopes)
    if not scopes:
        raise ValueError(f"Permissão {key!r} precisa de pelo menos um escopo")
    _registry[key] = PermissionDefinition(key, label, scopes, help_text, designation)


def register_group(group: str, label: str) -> None:
    """Nome legível de um grupo que não é o label de um app (ex.: `support`)."""
    _group_labels[group] = label


def is_designation(key: str) -> bool:
    return definition(key).designation


def exists(key: str) -> bool:
    return key in _registry


def definition(key: str) -> PermissionDefinition:
    try:
        return _registry[key]
    except KeyError:
        raise KeyError(f"Permissão não registrada: {key!r}") from None


def definitions(scope: str | None = None) -> list[PermissionDefinition]:
    """Permissões do catálogo, opcionalmente só as concedíveis no escopo dado."""
    items = sorted(_registry.values(), key=lambda d: d.key)
    return [d for d in items if scope is None or scope in d.scopes]


def group_label(group: str) -> str:
    if group in _group_labels:
        return str(_group_labels[group])
    from django.apps import apps

    try:
        return str(apps.get_app_config(group).verbose_name)
    except LookupError:
        return group


def grouped(scope: str | None = None) -> list[tuple[str, list[PermissionDefinition]]]:
    """Permissões agrupadas por grupo, para telas: [(rótulo, [definições])]."""
    groups: dict[str, list[PermissionDefinition]] = {}
    for d in definitions(scope):
        groups.setdefault(d.group, []).append(d)
    return [(group_label(g), items) for g, items in groups.items()]


register_group("support", _("Suporte"))
