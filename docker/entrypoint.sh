#!/bin/sh
# Aplica migrações antes de iniciar o processo principal.
# Defina SKIP_MIGRATIONS=1 para pular (ex.: réplicas adicionais).
set -e
if [ "${SKIP_MIGRATIONS:-0}" != "1" ]; then
    python manage.py migrate --noinput
fi
exec "$@"
