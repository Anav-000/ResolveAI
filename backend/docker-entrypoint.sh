#!/bin/sh
set -e

mkdir -p "${SANDBOX_WORKSPACES_DIR:-/data/workspaces}" /app/sandbox/data

echo "Applying Alembic database migrations..."
alembic upgrade head

exec "$@"
