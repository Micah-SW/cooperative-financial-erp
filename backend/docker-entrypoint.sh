#!/bin/sh
set -e

echo "=========================================================="
echo " Starting Ethiopian Women's Cooperative ERP Backend"
echo "=========================================================="

# Run database migrations
echo "[entrypoint] Executing database migrations (alembic upgrade head)..."
alembic upgrade head

# Run idempotent bootstrap seeds
echo "[entrypoint] Verifying system configuration defaults..."
python -m app.cli bootstrap-config || echo "[entrypoint] System config already initialized."

echo "[entrypoint] Verifying canonical Chart of Accounts..."
python -m app.cli bootstrap-coa || echo "[entrypoint] Chart of Accounts already initialized."

# Optional administrator bootstrap if password supplied via environment
if [ -n "$BOOTSTRAP_ADMIN_PASSWORD" ]; then
    echo "[entrypoint] Bootstrapping initial administrator account..."
    python -m app.cli bootstrap-admin || echo "[entrypoint] Admin user already exists."
fi

echo "[entrypoint] Initialization complete. Starting application process: $@"
exec "$@"
