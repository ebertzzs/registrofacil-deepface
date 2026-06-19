#!/usr/bin/env bash
# Aplica as migrations e então executa o comando do container (uvicorn).
# Idempotente: rodar de novo não recria tabelas já existentes.
set -e

echo "[entrypoint] Aplicando migrations (alembic upgrade head)..."
alembic upgrade head

echo "[entrypoint] Iniciando: $*"
exec "$@"
