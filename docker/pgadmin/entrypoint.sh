#!/bin/sh
# Gera o pgpass a partir das variáveis do banco, para o pgAdmin conectar sem
# pedir senha, e ajusta o usuário do servidor pré-cadastrado. Depois chama o
# entrypoint original da imagem.
set -e
printf 'db:5432:*:%s:%s\n' "$POSTGRES_USER" "$POSTGRES_PASSWORD" > /tmp/pgpass
chmod 600 /tmp/pgpass
sed "s/\"Username\": \"amadeus\"/\"Username\": \"$POSTGRES_USER\"/" \
    /pgadmin4/amadeus/servers.json > /tmp/servers.json
export PGADMIN_SERVER_JSON_FILE=/tmp/servers.json
exec /entrypoint.sh "$@"
