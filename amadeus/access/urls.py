from django.urls import path

from . import views

app_name = "access"
urlpatterns = [
    path("papeis/", views.RoleListView.as_view(), name="role_list"),
    path("papeis/novo/", views.RoleFormView.as_view(), name="role_create"),
    path("papeis/<int:pk>/", views.RoleFormView.as_view(), name="role_edit"),
    path("papeis/<int:pk>/remover/", views.RoleDeleteView.as_view(), name="role_delete"),
    path("usuarios/", views.UserListView.as_view(), name="user_list"),
    path("usuarios/novo/", views.UserFormView.as_view(), name="user_create"),
    path("usuarios/<int:pk>/", views.UserFormView.as_view(), name="user_edit"),
    path("usuarios/<int:pk>/excluir/", views.UserDeleteView.as_view(), name="user_delete"),
    path("usuarios/<int:pk>/papeis/", views.UserAssignView.as_view(), name="user_assign"),
    path(
        "usuarios/<int:pk>/papeis/<int:assignment_pk>/remover/",
        views.UserUnassignView.as_view(),
        name="user_unassign",
    ),
]
