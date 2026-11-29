import pytest
from django.contrib.auth.models import AnonymousUser
from django.template import Context, Template
from django.test import RequestFactory
from django.urls import reverse

from amadeus.access import catalog, resolver, scopes, services
from amadeus.access.models import Role, RoleAssignment
from amadeus.access.services import AccessError
from amadeus.accounts.tests.factories import UserFactory
from amadeus.audit.models import ActionLog

pytestmark = pytest.mark.django_db


def events():
    return [e.event for e in ActionLog.objects.order_by("id")]


# Escopos de teste: usamos o próprio Role como "categoria" e RoleAssignment como
# "disciplina" só para exercitar a herança, sem depender da etapa acadêmica.
@pytest.fixture
def academic_scopes():
    scopes.register_scope("category", Role, label="Categoria")
    scopes.register_scope("subject", RoleAssignment, label="Disciplina", parent=lambda a: a.role)
    catalog.register("tests.edit", label="Editar", scopes=["system", "category", "subject"])
    catalog.register("tests.view", label="Ver", scopes=["subject"])
    yield
    scopes.unregister_scope("category")
    scopes.unregister_scope("subject")
    catalog._registry.pop("tests.edit")
    catalog._registry.pop("tests.view")


class TestCatalog:
    def test_apps_declare_permissions(self):
        keys = {d.key for d in catalog.definitions()}
        assert {
            "core.manage_settings",
            "core.access_maintenance",
            "accounts.view_users",
            "accounts.manage_users",
            "access.manage_roles",
            "access.assign_roles",
            "audit.view",
            "support.attend",
        } <= keys

    def test_rejects_bad_declarations(self):
        with pytest.raises(ValueError):
            catalog.register("semgrupo", label="x")
        with pytest.raises(ValueError):
            catalog.register("core.manage_settings", label="x")
        with pytest.raises(ValueError):
            catalog.register("x.y", label="x", scopes=[])

    def test_grouped_labels(self):
        groups = dict(catalog.grouped())
        assert "Suporte" in groups
        assert "Núcleo" in groups

    def test_unknown_permission_fails_loudly(self, user):
        with pytest.raises(KeyError):
            resolver.has_perm(user, "nao.existe")


class TestDefaultRoles:
    def test_admin_and_support_exist(self):
        admin = Role.objects.get(slug="admin")
        assert admin.grants_all and admin.is_protected and admin.scope == "system"
        support = Role.objects.get(slug="support")
        assert support.permissions == ["support.attend"]

    def test_createsuperuser_gets_admin_role(self):
        from amadeus.accounts.models import User

        su = User.objects.create_superuser(
            "root@example.com", "Senha-Forte-123", first_name="R", last_name="T"
        )
        assert RoleAssignment.objects.filter(user=su, role__slug="admin").exists()


class TestResolver:
    def test_admin_has_everything_except_designations(self, admin_user):
        for d in catalog.definitions():
            assert resolver.has_perm(admin_user, d.key) is (not d.designation), d.key
        assert catalog.is_designation("support.attend")

    def test_plain_user_has_nothing(self, user):
        assert not any(resolver.has_perm(user, d.key) for d in catalog.definitions())

    def test_role_grants_only_its_permissions(self, make_user_with_perms):
        u = make_user_with_perms("audit.view")
        assert u.has_perm("audit.view")
        assert not u.has_perm("core.manage_settings")

    def test_inactive_and_anonymous_have_nothing(self, admin_user):
        admin_user.is_active = False
        assert not resolver.has_perm(admin_user, "audit.view")
        assert not resolver.has_perm(AnonymousUser(), "audit.view")

    def test_superuser_bypasses_except_designations(self):
        su = UserFactory(is_superuser=True)
        assert resolver.has_perm(su, "core.manage_settings")
        assert not resolver.has_perm(su, "support.attend")

    def test_cache_is_invalidated_on_change(self, user):
        assert not user.has_perm("audit.view")
        role = services.create_role(name="Auditor", permissions=["audit.view"])
        services.assign_role(user, role)
        assert user.has_perm("audit.view")  # mesmo objeto, mesma requisição
        services.update_role(role, permissions=[])
        assert not user.has_perm("audit.view")

    def test_scope_inheritance(self, academic_scopes, user):
        category = Role.objects.create(name="Cat A", slug="cat-a", scope="system")
        other_category = Role.objects.create(name="Cat B", slug="cat-b", scope="system")
        coord = Role.objects.create(
            name="Coord", slug="coord", scope="category", permissions=["tests.edit"]
        )
        RoleAssignment.objects.create(
            user=user, role=coord, scope_type="category", scope_id=category.pk
        )
        holder = UserFactory()
        subject_in_a = RoleAssignment.objects.create(user=holder, role=category)
        subject_in_b = RoleAssignment.objects.create(user=holder, role=other_category)

        assert resolver.has_perm(user, "tests.edit", category)
        assert resolver.has_perm(user, "tests.edit", subject_in_a)  # herda da categoria
        assert not resolver.has_perm(user, "tests.edit", subject_in_b)
        assert not resolver.has_perm(user, "tests.edit")  # não vale no sistema
        assert resolver.has_perm_anywhere(user, "tests.edit")
        assert resolver.scope_ids_with_perm(user, "tests.edit", "category") == {category.pk}

    def test_users_with_perm(self, admin_user, make_user_with_perms):
        viewer = make_user_with_perms("audit.view")
        assert set(resolver.users_with_perm("audit.view")) == {admin_user, viewer}

    def test_admin_is_not_a_support_attendant_by_default(self, admin_user, make_user_with_perms):
        """Mudança 26: designação só com concessão explícita (v1: só o suporte escolhido)."""
        from amadeus.accounts.services import support_attendants

        attendant = make_user_with_perms("support.attend")
        assert set(support_attendants()) == {attendant}
        assert not resolver.has_perm(admin_user, "support.attend")

    def test_admin_with_support_role_attends(self, admin_user):
        from amadeus.accounts.services import support_attendants

        services.assign_role(admin_user, Role.objects.get(slug="support"))
        assert set(support_attendants()) == {admin_user}
        assert resolver.has_perm(admin_user, "support.attend")

    def test_custom_role_with_designation_counts(self, user):
        from amadeus.accounts.services import support_attendants

        role = services.create_role(name="Atendimento N1", permissions=["support.attend"])
        services.assign_role(user, role)
        assert set(support_attendants()) == {user}


class TestServices:
    def test_create_validates_permissions_and_scope(self):
        with pytest.raises(AccessError) as exc:
            services.create_role(name="X", permissions=["nao.existe"])
        assert exc.value.code == "invalid"
        with pytest.raises(AccessError) as exc:
            services.create_role(name="X", scope="planeta")
        assert exc.value.code == "scope"
        services.create_role(name="Auditor", permissions=["audit.view"])
        with pytest.raises(AccessError) as exc:
            services.create_role(name="auditor")
        assert exc.value.code == "duplicate"

    def test_permission_must_be_valid_for_scope(self, academic_scopes):
        with pytest.raises(AccessError) as exc:
            services.create_role(name="Prof", scope="subject", permissions=["audit.view"])
        assert exc.value.code == "scope"
        role = services.create_role(name="Prof", scope="subject", permissions=["tests.view"])
        assert role.permissions == ["tests.view"]

    def test_admin_role_is_protected(self, admin_user):
        admin = services.admin_role()
        with pytest.raises(AccessError) as exc:
            services.delete_role(admin)
        assert exc.value.code == "protected"
        with pytest.raises(AccessError):
            services.update_role(admin, permissions=["audit.view"])
        with pytest.raises(AccessError):
            services.reassign_role(admin, Role.objects.get(slug="support"))

    def test_role_in_use_needs_reassign(self, user):
        old = services.create_role(name="Antigo", permissions=["audit.view"])
        new = services.create_role(name="Novo", permissions=["audit.view"])
        services.assign_role(user, old)
        with pytest.raises(AccessError) as exc:
            services.delete_role(old)
        assert exc.value.code == "in_use"
        assert services.reassign_role(old, new) == 1
        services.delete_role(old)
        assert RoleAssignment.objects.get(user=user).role == new

    def test_last_admin_cannot_be_removed(self, admin_user):
        assignment = RoleAssignment.objects.get(user=admin_user)
        with pytest.raises(AccessError) as exc:
            services.unassign(assignment)
        assert exc.value.code == "last_admin"
        other = UserFactory()
        services.assign_role(other, services.admin_role())
        services.unassign(assignment)
        assert not RoleAssignment.objects.filter(user=admin_user).exists()

    def test_inactive_admin_does_not_count(self, admin_user):
        inactive = UserFactory(is_active=False)
        services.assign_role(inactive, services.admin_role())
        with pytest.raises(AccessError):
            services.unassign(RoleAssignment.objects.get(user=admin_user))

    def test_assign_checks_scope_and_duplicates(self, user, academic_scopes):
        support = Role.objects.get(slug="support")
        services.assign_role(user, support)
        with pytest.raises(AccessError) as exc:
            services.assign_role(user, support)
        assert exc.value.code == "duplicate"
        prof = services.create_role(name="Prof", scope="subject", permissions=["tests.view"])
        with pytest.raises(AccessError):
            services.assign_role(user, prof)  # falta o objeto
        with pytest.raises(AccessError):
            services.assign_role(user, support, obj=support)  # papel de sistema não tem objeto

    def test_everything_is_audited(self, admin_user, user):
        role = services.create_role(name="Auditor", permissions=["audit.view"], actor=admin_user)
        services.update_role(
            role, permissions=["audit.view", "accounts.view_users"], actor=admin_user
        )
        services.update_role(
            role, permissions=["audit.view", "accounts.view_users"], actor=admin_user
        )
        a = services.assign_role(user, role, actor=admin_user)
        services.unassign(a, actor=admin_user)
        services.delete_role(role, actor=admin_user)
        assert events() == [
            "access/create/role",
            "access/update/role",  # a segunda atualização não mudou nada
            "access/assign/assignment",
            "access/unassign/assignment",
            "access/delete/role",
        ]
        update = ActionLog.objects.get(action="update")
        assert update.context["changes"]["added"] == ["accounts.view_users"]


class TestIntegration:
    def test_maintenance_uses_permission(self, client, make_user_with_perms, password):
        from amadeus.core import system_config

        system_config.set_value("core.maintenance_mode", True)
        allowed = make_user_with_perms("core.access_maintenance", password=password)
        blocked = make_user_with_perms("audit.view", password=password)
        url = reverse("accounts:login")
        client.post(url, {"username": blocked.email, "password": password})
        assert "_auth_user_id" not in client.session
        client.post(url, {"username": allowed.email, "password": password})
        assert client.session["_auth_user_id"] == str(allowed.pk)

    def test_user_with_role_cannot_be_deleted(self, user):
        from amadeus.accounts.services_deletion import deletion_blockers

        services.assign_role(user, Role.objects.get(slug="support"))
        assert deletion_blockers(user) == ["possui papéis: Suporte"]

    def test_template_tags(self, admin_user, user):
        tpl = Template(
            "{% load access %}{% has_perm 'audit.view' as a %}{{ a }}"
            "{% if perms.core.manage_settings %}-S{% endif %}"
        )
        request = RequestFactory().get("/")
        from django.contrib.auth.context_processors import PermWrapper

        for u, expected in ((admin_user, "True-S"), (user, "False")):
            request.user = u
            assert tpl.render(Context({"request": request, "perms": PermWrapper(u)})) == expected


class TestApi:
    def test_permission_catalog(self, api_client, admin_user, user):
        url = reverse("api:permissions")
        api_client.force_authenticate(user)
        assert api_client.get(url).status_code == 403
        api_client.force_authenticate(admin_user)
        data = api_client.get(url, {"scope": "system"}).json()
        support = next(p for p in data if p["key"] == "support.attend")
        assert support["group_label"] == "Suporte"
        assert support["designation"] is True

    def test_role_crud_and_conflicts(self, api_client, admin_user, user):
        api_client.force_authenticate(admin_user)
        url = reverse("api:role-list")
        created = api_client.post(
            url, {"name": "Monitor", "permissions": ["audit.view"]}, format="json"
        )
        assert created.status_code == 201, created.json()
        role_id = created.json()["id"]
        detail = reverse("api:role-detail", args=[role_id])
        patched = api_client.patch(
            detail, {"permissions": ["audit.view", "accounts.view_users"]}, format="json"
        )
        assert patched.json()["permissions"] == ["accounts.view_users", "audit.view"]
        assert (
            api_client.patch(detail, {"scope": "category"}, format="json").json()["scope"]
            == "system"
        )

        assign = api_client.post(
            reverse("api:role-assignment-list"), {"user": user.pk, "role": role_id}
        )
        assert assign.status_code == 201
        again = api_client.post(
            reverse("api:role-assignment-list"), {"user": user.pk, "role": role_id}
        )
        assert again.status_code == 409

        in_use = api_client.delete(detail)
        assert in_use.status_code == 409 and in_use.json()["code"] == "in_use"
        support = Role.objects.get(slug="support")
        moved = api_client.post(
            reverse("api:role-reassign", args=[role_id]), {"target": support.pk}
        )
        assert moved.json() == {"moved": 1}
        assert api_client.delete(detail).status_code == 204

        admin_role = Role.objects.get(slug="admin")
        protected = api_client.delete(reverse("api:role-detail", args=[admin_role.pk]))
        assert protected.status_code == 409 and protected.json()["code"] == "protected"

    def test_last_admin_cannot_be_unassigned(self, api_client, admin_user):
        api_client.force_authenticate(admin_user)
        a = RoleAssignment.objects.get(user=admin_user)
        response = api_client.delete(reverse("api:role-assignment-detail", args=[a.pk]))
        assert response.status_code == 409

    def test_assign_requires_permission(self, api_client, make_user_with_perms, user):
        manager = make_user_with_perms("access.manage_roles")
        api_client.force_authenticate(manager)
        support = Role.objects.get(slug="support")
        response = api_client.post(
            reverse("api:role-assignment-list"), {"user": user.pk, "role": support.pk}
        )
        assert response.status_code == 403
        assert api_client.get(reverse("api:role-list")).status_code == 200

    def test_me_lists_permissions(self, api_client, make_user_with_perms, admin_user):
        u = make_user_with_perms("audit.view")
        api_client.force_authenticate(u)
        data = api_client.get(reverse("api:user-me")).json()
        assert data["permissions"] == ["audit.view"]
        api_client.force_authenticate(admin_user)
        admin_perms = api_client.get(reverse("api:user-me")).json()["permissions"]
        assert "support.attend" not in admin_perms and "core.manage_settings" in admin_perms


class TestScreens:
    def test_menu_follows_permissions(self, client, make_user_with_perms, user):
        client.force_login(user)
        html = client.get(reverse("core:home")).content.decode()
        assert reverse("access:role_list") not in html
        viewer = make_user_with_perms("accounts.view_users", "access.manage_roles")
        client.force_login(viewer)
        html = client.get(reverse("core:home")).content.decode()
        assert reverse("access:role_list") in html and reverse("access:user_list") in html
        assert reverse("core:system_config") not in html

    def test_screens_require_permission(self, client, user):
        client.force_login(user)
        for name in (
            "access:role_list",
            "access:role_create",
            "access:user_list",
            "access:user_create",
        ):
            assert client.get(reverse(name)).status_code == 403

    def test_role_lifecycle(self, client, admin_user, user):
        client.force_login(admin_user)
        response = client.post(
            reverse("access:role_create"),
            {"name": "Monitor", "scope": "system", "permissions": ["audit.view"]},
        )
        assert response.status_code == 302
        role = Role.objects.get(name="Monitor")
        page = client.get(reverse("access:role_edit", args=[role.pk])).content.decode()
        assert "Consultar o registro de ações" in page
        RoleAssignment.objects.create(user=user, role=role)
        page = client.get(reverse("access:role_delete", args=[role.pk])).content.decode()
        assert "Mover vínculos e remover" in page
        support = Role.objects.get(slug="support")
        response = client.post(
            reverse("access:role_delete", args=[role.pk]), {"target": support.pk}
        )
        assert response.status_code == 302
        assert not Role.objects.filter(pk=role.pk).exists()
        assert RoleAssignment.objects.get(user=user).role == support

    def test_scope_change_reloads_permissions(self, client, admin_user, academic_scopes):
        client.force_login(admin_user)
        response = client.get(
            reverse("access:role_create"), {"scope": "subject"}, HTTP_HX_REQUEST="true"
        )
        html = response.content.decode()
        assert 'id="role-permissions"' in html and "<html" not in html
        assert 'value="tests.view"' in html and 'value="audit.view"' not in html

    def test_user_management(self, client, admin_user):
        client.force_login(admin_user)
        response = client.post(
            reverse("access:user_create"),
            {
                "email": "Novo@Example.com",
                "first_name": "Novo",
                "last_name": "Usuário",
                "password": "Senha-Forte-123",
                "is_active": "on",
            },
        )
        assert response.status_code == 302
        from amadeus.accounts.models import User

        new = User.objects.get(email="novo@example.com")
        support = Role.objects.get(slug="support")
        client.post(reverse("access:user_assign", args=[new.pk]), {"role": support.pk})
        assert new.has_perm("support.attend")
        blocked = client.post(reverse("access:user_delete", args=[new.pk]))
        assert blocked.status_code == 409
        a = RoleAssignment.objects.get(user=new)
        client.post(reverse("access:user_unassign", args=[new.pk, a.pk]))
        assert client.post(reverse("access:user_delete", args=[new.pk])).status_code == 302
        assert not User.objects.filter(pk=new.pk).exists()
        assert events()[-5:] == [
            "user/create/user",
            "access/assign/assignment",
            "user/delete/user",  # tentativa bloqueada (dependencies=True)
            "access/unassign/assignment",
            "user/delete/user",
        ]

    def test_last_admin_protections_on_screen(self, client, admin_user):
        client.force_login(admin_user)
        a = RoleAssignment.objects.get(user=admin_user)
        response = client.post(reverse("access:user_unassign", args=[admin_user.pk, a.pk]))
        assert response.status_code == 409
        response = client.post(
            reverse("access:user_edit", args=[admin_user.pk]),
            {
                "email": admin_user.email,
                "first_name": admin_user.first_name,
                "last_name": admin_user.last_name,
            },  # is_active desmarcado
        )
        assert response.status_code == 400
        admin_user.refresh_from_db()
        assert admin_user.is_active

    def test_search_with_htmx_returns_rows_only(self, client, admin_user):
        UserFactory(first_name="Zuleica")
        client.force_login(admin_user)
        response = client.get(reverse("access:user_list"), {"q": "zule"}, HTTP_HX_REQUEST="true")
        html = response.content.decode()
        assert "Zuleica" in html and "<html" not in html


def test_role_form_marks_designations(client, admin_user):
    client.force_login(admin_user)
    html = client.get(reverse("access:role_create")).content.decode()
    assert "designação" in html
    admin = Role.objects.get(slug="admin")
    html = client.get(reverse("access:role_edit", args=[admin.pk])).content.decode()
    assert "exceto as de designação" in html
