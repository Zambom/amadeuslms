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
manutenção, só administradores recebem token (demais: 503).

## Endpoints disponíveis

| Método | Rota | Quem | Descrição |
|---|---|---|---|
| GET, PATCH | `/users/me/` | autenticado | Próprio perfil. Nome e sobrenome somente leitura; e-mail e nome social conforme configurações |
| GET, POST | `/users/` | admin | Lista/cria usuários. Filtros: `is_staff`, `is_active`, `is_support` |
| GET, PUT, PATCH, DELETE | `/users/{id}/` | admin | Senha em branco mantém a atual. DELETE devolve 409 se houver vínculos |
| POST | `/users/{id}/make-support/` | admin | Define o único usuário de suporte |
| GET | `/settings/` | admin | Catálogo de configurações com valor atual, padrão, tipo e rótulo. Filtro `?group=<app>` |
| GET | `/audit-logs/` | admin | Registro de ações, só leitura. Filtros: `actor`, `component`, `action`, `resource`, `category_id`, `subject_id`, `topic_id`, `resource_id`, `resource_type`, `created_after`, `created_before` (ISO 8601, intervalo `[after, before)`). Paginação por cursor (`?cursor=`, `?page_size=` até 500; padrão 50), mais recentes primeiro |
| GET | `/audit-logs/{id}/` | admin | Um registro |
| PATCH | `/settings/` | admin | Corpo `{"<app>.<nome>": valor, ...}`. Valida tudo antes; se algo for inválido, devolve 400 e não grava nada |
