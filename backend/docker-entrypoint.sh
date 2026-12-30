#!/bin/sh
set -e
if [ "${ERP_MODE:-}" = serve ]; then exec "$@"; fi

echo "=========================================================="
echo " Starting Ethiopian Women's Cooperative ERP Backend"
echo "=========================================================="

# Run database migrations
echo "[entrypoint] Executing database migrations (alembic upgrade head)..."
python -m alembic upgrade head

# Configuration records require an administrator as their audit actor.
if [ -n "$BOOTSTRAP_ADMIN_PASSWORD" ]; then
    python -m app.cli bootstrap-admin || echo "[entrypoint] Admin bootstrap declined. Checking for active administrator."
    unset BOOTSTRAP_ADMIN_PASSWORD
fi
python -m app.cli bootstrap-config
python -m app.cli bootstrap-coa

if [ "${ERP_MODE:-}" = initialize ]; then
    python -m app.rotate_mfa
    exec python -m app.provision_runtime
fi

echo "[entrypoint] Initialization complete. Starting application process: $@"
exec "$@"
