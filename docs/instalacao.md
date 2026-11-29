# Instalação e implantação

## Requisitos

- Docker 24+ com o plugin Compose (v2.24+)
- 2 GB de RAM livres para PostgreSQL + Redis + aplicação (+ ~300 MB com o pgAdmin)

## Desenvolvimento

```bash
cp .env.example .env
docker compose up --build
docker compose run --rm web python manage.py createsuperuser
# O superusuário é a conta de emergência e já recebe o papel Administrador.
# Os demais administradores são definidos na tela Papéis/Usuários.
```

O código é montado no contêiner por volume: alterações recarregam o servidor sozinhas.
As migrações rodam automaticamente ao subir (`docker/entrypoint.sh`).

| Serviço | Imagem | Uso |
|---|---|---|
| `web` | `docker/Dockerfile` (alvo `dev`) | Django `runserver` na porta `AMADEUS_PORT` (padrão 8000) |
| `db` | `postgres:17-alpine` | Banco de dados (volume `pgdata`) |
| `redis` | `redis:7-alpine` | Cache |
| `pgadmin` | `dpage/pgadmin4:9` | Interface web do banco em <http://localhost:5050> (`PGADMIN_PORT`) |

### pgAdmin

Em desenvolvimento o pgAdmin abre sem login, com o servidor **Amadeus LMS** já
cadastrado em *Servers*. A senha do banco é lida das mesmas variáveis do
PostgreSQL (`POSTGRES_USER`/`POSTGRES_PASSWORD`): basta clicar no servidor para conectar.
Ele escuta só em `localhost`. Para não subir o pgAdmin: `docker compose up web`.

O servidor pré-cadastrado é importado apenas na primeira inicialização. Para
reimportar depois de mudar `docker/pgadmin/servers.json`, apague o volume:
`docker compose rm -sf pgadmin && docker volume rm amadeus_pgadmindata`.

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

Em produção o pgAdmin **não sobe por padrão**. Para usá-lo, defina
`PGADMIN_DEFAULT_EMAIL` e `PGADMIN_DEFAULT_PASSWORD` no `.env` e rode:

```bash
docker compose -f compose.yaml -f compose.prod.yaml --profile pgadmin up -d pgadmin
ssh -L 5050:localhost:5050 usuario@servidor   # na sua máquina
```

Nesse modo ele exige login e continua acessível só pelo túnel SSH.

O alvo `prod` da imagem roda gunicorn com usuário sem privilégios, serve os
estáticos pelo WhiteNoise e expõe `GET /health/` (usado pelo `HEALTHCHECK`).
Coloque um proxy reverso com TLS (nginx, Caddy, Traefik) na frente da porta 8000.

## Backup e restauração do banco

```bash
docker compose exec -T db pg_dump -U amadeus -Fc amadeus > backup_$(date +%F).dump
docker compose exec -T db pg_restore -U amadeus -d amadeus --clean < backup_AAAA-MM-DD.dump
```

Os arquivos enviados pelos usuários ficam no volume `media`.

## Retenção do registro de ações

Por padrão o registro de ações (auditoria) é guardado para sempre. Para limitar, defina
"Guardar registros de ações por (dias)" em **Configurações** e agende o expurgo diário
no servidor, por exemplo no crontab:

```cron
30 3 * * * cd /opt/amadeus && docker compose -f compose.yaml -f compose.prod.yaml exec -T web python manage.py purge_audit_logs
```

Use `--dry-run` para ver quantos registros seriam apagados. O agendamento passa a ser
feito pela própria aplicação numa etapa futura (ver `docs/roadmap.md`).

## Variáveis de ambiente

Todas estão comentadas em [`.env.example`](../.env.example).
