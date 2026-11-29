"""Papéis padrão do sistema (docs/arquitetura.md, "Papéis padrão").

Coordenador, Professor e Estudante dependem dos escopos de categoria e disciplina e
são criados pela migração da estrutura acadêmica (etapa 4).
"""

from django.db import migrations

ROLES = [
    {
        "slug": "admin",
        "name": "Administrador",
        "description": (
            "Todas as permissões do sistema, exceto as de designação, como atender o "
            "suporte (v1: is_staff)."
        ),
        "scope": "system",
        "permissions": [],
        "grants_all": True,
        "is_protected": True,
    },
    {
        "slug": "support",
        "name": "Suporte",
        "description": "Atende os pedidos de suporte (v1: is_support, agora com vários atendentes).",
        "scope": "system",
        "permissions": ["support.attend"],
        "grants_all": False,
        "is_protected": False,
    },
]


def create_roles(apps, schema_editor):
    Role = apps.get_model("access", "Role")
    for data in ROLES:
        Role.objects.update_or_create(slug=data["slug"], defaults=data)


def remove_roles(apps, schema_editor):
    Role = apps.get_model("access", "Role")
    Role.objects.filter(slug__in=[r["slug"] for r in ROLES], assignments__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [("access", "0001_initial")]

    operations = [migrations.RunPython(create_roles, remove_roles)]
