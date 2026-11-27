# Instalação e implantação

## Requisitos

- Docker 24+ com o plugin Compose (v2.24+)
- 2 GB de RAM livres para PostgreSQL + Redis + aplicação

## Desenvolvimento

```bash
cp .env.example .env
docker compose up --build
docker compose run --rm web python manage.py createsuperuser
```

O código é montado no contêiner por volume: alterações recarregam o servidor sozinhas.
As migrações rodam automaticamente ao subir (`docker/entrypoint.sh`).

| Serviço | Imagem | Uso |
|---|---|---|
| `web` | `docker/Dockerfile` (alvo `dev`) | Django `runserver` na porta `AMADEUS_PORT` (padrão 8000) |
| `db` | `postgres:17-alpine` | Banco de dados (volume `pgdata`) |
| `redis` | `redis:7-alpine` | Cache |

## Produção

1. Copie `.env.example` para `.env` e defina no mínimo:
   - `DJANGO_DEBUG=0`
   - `DJANGO_SECRET_KEY` (gere com `python -c "import secrets; print(secrets.token_urlsafe(50))"`)
   - `DJANGO_ALLOWED_HOSTS` (ex.: `ava.exemplo.edu.br`)
   - `POSTGRES_PASSWORD`
   - `EMAIL_URL` e `DEFAULT_FROM_EMAIL`
   - `DJANGO_SECURE_SSL=1` e `DJANGO_CSRF_TRUSTED_ORIGINS=https://ava.exemplo.edu.br` quando atrás de HTTPS
2. Suba:

   ```bash
   docker compose -f compose.yaml -f compose.prod.yaml up -d --build
   docker compose -f compose.yaml -f compose.prod.yaml exec web python manage.py createsuperuser
   ```

O alvo `prod` da imagem roda gunicorn com usuário sem privilégios, serve os
estáticos pelo WhiteNoise e expõe `GET /health/` (usado pelo `HEALTHCHECK`).
Coloque um proxy reverso com TLS (nginx, Caddy, Traefik) na frente da porta 8000.

## Backup e restauração do banco

```bash
docker compose exec -T db pg_dump -U amadeus -Fc amadeus > backup_$(date +%F).dump
docker compose exec -T db pg_restore -U amadeus -d amadeus --clean < backup_AAAA-MM-DD.dump
```

Os arquivos enviados pelos usuários ficam no volume `media`.

## Variáveis de ambiente

Todas estão comentadas em [`.env.example`](../.env.example).
