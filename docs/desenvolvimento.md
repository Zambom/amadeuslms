# Guia de desenvolvimento

## Com Docker (recomendado)

```bash
make up          # sobe web + db + redis
make test        # pytest
make lint        # ruff check + ruff format --check
make format      # corrige formatação e lint
make migrations  # makemigrations
make shell       # shell do Django
```

## Sem Docker

Requisitos: [uv](https://docs.astral.sh/uv/) e um PostgreSQL acessível.

```bash
uv sync
export DJANGO_DEBUG=1
export DATABASE_URL=postgres://amadeus:amadeus@localhost:5432/amadeus
uv run python manage.py migrate
uv run python manage.py runserver
uv run pytest
```

## Convenções

- Um app por domínio em `amadeus/<dominio>/`, com `label` curto (`accounts`, `core`...).
- Regras de negócio em `models.py` ou `services*.py`; views e serializers só orquestram.
- Toda regra herdada da v1 referencia o inventário (`docs/legado/`) no docstring ou no PR.
- Toda permissão é verificada no servidor e tem teste.
- Cada recurso tem tela e endpoint em `/api/v1/` registrados em `config/api_urls.py`.
- Configurações alteráveis pelo administrador são declaradas em `<app>/sysconfig.py`
  com `amadeus.core.system_config.register(...)` e lidas com `system_config.get("<app>.<nome>")`.
  Não crie modelos de registro único para isso (ver `docs/arquitetura.md`).
- Ações relevantes são registradas pela auditoria, e **não** por `record(...)` solto em
  views. Mudança de dados com intenção: no serviço ou em `<app>/events.py`. Acesso e
  uso: `@audited` ou `AuditedViewMixin`. CRUD simples: `registry.register_model`. Use a
  taxonomia `component/action/resource` da v1 e as colunas de escopo (`subject_id`,
  `category_id`, `topic_id`, `resource_id`, `resource_type`); o restante vai em
  `context`. Nunca coloque senha, token ou outro segredo no contexto. Detalhes em
  `docs/arquitetura.md`, "Como registrar um evento".
- Permissões são declaradas em `<app>/perms.py` com `amadeus.access.catalog.register(...)`
  (chave `<app>.<ação>`, rótulo e escopos) e verificadas com `user.has_perm(chave, obj)`,
  `HasPerm`/`ScopedPerm` na API e `perms`/`{% has_perm %}` nos templates. Nunca use
  `is_staff` para decidir acesso: ele só libera o Django admin.
- Testes: a fixture `admin_user` tem o papel Administrador; `make_user_with_perms(*chaves)`
  cria um usuário com um papel só com as permissões dadas.
- View da API que altera dados herda `AuditCoverageMixin` e declara `audit_events` (ou
  `audit_exempt`, com motivo); view de tela, `ViewAuditCoverageMixin` ou
  `@audit_view(...)`. O teste `amadeus/audit/tests/test_coverage.py` falha se faltar.
- Textos-fonte em português, marcados com `gettext`/`{% translate %}`.
- Testes com pytest e factory-boy, em `amadeus/<app>/tests/`.
- Commits no padrão [Conventional Commits](https://www.conventionalcommits.org/pt-br/).

## CI

`.github/workflows/ci.yml` roda, a cada push na `next` e em PRs: ruff, verificação de
migrações pendentes, `check --deploy`, validação do schema OpenAPI, testes com
cobertura (PostgreSQL 17) e build da imagem de produção.
