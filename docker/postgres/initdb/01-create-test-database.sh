#!/bin/sh
# Creates the "<POSTGRES_DB>_test" database used by the pytest suite.
# Runs automatically, once, when the postgres container initialises an empty
# data volume. To re-run: docker compose down -v && docker compose up -d db
set -eu

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<EOSQL
CREATE DATABASE "${POSTGRES_DB}_test" OWNER "${POSTGRES_USER}";
EOSQL

echo "Created test database ${POSTGRES_DB}_test"
