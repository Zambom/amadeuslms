# API REST

- Base: `/api/v1/`
- Esquema OpenAPI: `/api/schema/` | Documentação interativa: `/api/docs/`
- Autenticação: sessão do navegador **ou** token (`Authorization: Token <chave>`).
  A identidade é sempre a do token/sessão.
- Paginação: `?page=N` (20 itens por página). Busca: `?search=`. Ordenação: `?ordering=campo`.

## Autenticação

```http
POST /api/v1/auth/token/
{"email": "usuario@exemplo.edu.br", "password": "..."}
-> 200 {"token": "..."}
```

Limitado a 10 tentativas por minuto por IP (`API_AUTH_THROTTLE`). Em modo
manutenção, só recebe token quem tem `core.access_maintenance` (demais: 503).

## Endpoints disponíveis

| Método | Rota | Quem | Descrição |
|---|---|---|---|
| GET, PATCH | `/users/me/` | autenticado | Próprio perfil, com `roles` e `permissions` (as que o usuário tem no sistema). Nome e sobrenome somente leitura; e-mail e nome social conforme configurações |
| GET, POST | `/users/` | `accounts.view_users` (GET) / `accounts.manage_users` (POST) | Lista/cria usuários, com os papéis em `roles`. Filtros: `is_staff`, `is_active` |
| GET, PUT, PATCH, DELETE | `/users/{id}/` | idem | Senha em branco mantém a atual. DELETE devolve 409 se houver vínculos. Desativar o último administrador devolve 409 (`last_admin`) |
| GET | `/permissions/` | `access.manage_roles` | Catálogo de permissões (`key`, `label`, `group`, `group_label`, `scopes`, `designation`). Filtro `?scope=` |
| GET, POST | `/roles/` | `access.assign_roles` ou `access.manage_roles` (GET) / `access.manage_roles` (POST) | Papéis com `permissions`, `scope`, `grants_all`, `is_protected` e `assignment_count`. Filtros: `scope`, `is_protected` |
| GET, PUT, PATCH, DELETE | `/roles/{id}/` | idem | O escopo não muda depois de criado. DELETE: 409 `protected` (papel do sistema) ou `in_use` (tem vínculos) |
| POST | `/roles/{id}/reassign/` | `access.manage_roles` | `{"target": id}` move todos os vínculos para outro papel do mesmo escopo. Devolve `{"moved": n}` |
| GET, POST | `/role-assignments/` | `access.assign_roles` | Vínculos. POST `{"user", "role", "scope_id"?}` (`scope_id` só em papéis de categoria/disciplina). 409 `duplicate` se já existir. Filtros: `user`, `role`, `scope_type`, `scope_id` |
| GET, DELETE | `/role-assignments/{id}/` | `access.assign_roles` | DELETE do último Administrador ativo: 409 `last_admin` |
| GET | `/settings/` | `core.manage_settings` | Catálogo de configurações com valor atual, padrão, tipo e rótulo. Filtro `?group=<app>` |
| GET | `/audit-logs/` | `audit.view` | Registro de ações, só leitura. Filtros: `actor`, `component`, `action`, `resource`, `category_id`, `subject_id`, `topic_id`, `resource_id`, `resource_type`, `created_after`, `created_before` (ISO 8601, intervalo `[after, before)`). Paginação por cursor (`?cursor=`, `?page_size=` até 500; padrão 50), mais recentes primeiro |
| GET | `/audit-logs/{id}/` | `audit.view` | Um registro |
| PATCH | `/settings/` | `core.manage_settings` | Corpo `{"<app>.<nome>": valor, ...}`. Valida tudo antes; se algo for inválido, devolve 400 e não grava nada |

Erros de regra de papéis vêm como `{"detail": "...", "code": "..."}`: `protected`,
`in_use`, `last_admin` e `duplicate` com status 409; `invalid` e `scope` com 400.
