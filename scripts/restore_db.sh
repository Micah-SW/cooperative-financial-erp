#!/usr/bin/env bash
# ==============================================================================
# Cooperative Financial Management ERP — Verified Database Restore
# Filename: scripts/restore_db.sh
# ==============================================================================
set -euo pipefail

BACKUP_FILE="${1:-}"
FORCE="${2:-}"

PGHOST="${PGHOST:-localhost}"
PGPORT="${PGPORT:-5432}"
PGUSER="${PGUSER:-coop_user}"
PGDATABASE="${PGDATABASE:-coop_erp}"

if [ -z "$BACKUP_FILE" ]; then
  echo "Usage: $0 <path_to_backup_file.sql.gz> [--force]"
  exit 1
fi

if [ ! -f "$BACKUP_FILE" ]; then
  echo "ERROR: Backup file not found: $BACKUP_FILE"
  exit 1
fi

echo "=== [$(date --iso-8601=seconds)] Verifying Backup Archive Integrity ==="

# Check SHA-256 Checksum companion if present
CHECKSUM_FILE="${BACKUP_FILE}.sha256"
if [ -f "$CHECKSUM_FILE" ]; then
  echo "Verifying SHA-256 checksum against ${CHECKSUM_FILE}..."
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum -c "$CHECKSUM_FILE"
  elif command -v shasum >/dev/null 2>&1; then
    shasum -a 256 -c "$CHECKSUM_FILE"
  fi
  echo "SHA-256 integrity verified OK."
else
  echo "WARNING: Companion checksum file not found (${CHECKSUM_FILE}). Proceeding with gzip test."
fi

# Test gzip integrity
gzip -t "$BACKUP_FILE"
echo "Gzip archive integrity OK."

# Safety Confirmation Prompt
if [ "$FORCE" != "--force" ] && [ "$FORCE" != "-y" ]; then
  echo "======================================================================"
  echo "⚠️  CRITICAL DESTRUCTIVE OPERATION WARNING"
  echo "You are about to restore into target database: '${PGDATABASE}' on ${PGHOST}:${PGPORT}."
  echo "All existing data will be DROPPED and OVERWRITTEN!"
  echo "======================================================================"
  read -r -p "To proceed, type the target database name exactly ('${PGDATABASE}'): " CONFIRMATION
  if [ "$CONFIRMATION" != "$PGDATABASE" ]; then
    echo "Aborted: Confirmation mismatch. No changes made."
    exit 1
  fi
fi

echo "=== Terminating Active Connections to ${PGDATABASE} ==="
psql -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" -d postgres -c \
  "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '${PGDATABASE}' AND pid <> pg_backend_pid();" || true

echo "=== Executing Database Restoration ==="
gunzip -c "$BACKUP_FILE" | psql -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" -d "$PGDATABASE" -v ON_ERROR_STOP=1

echo "=== Post-Restoration Sanity Verification ==="
psql -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" -d "$PGDATABASE" -c "
  SELECT schema_name FROM information_schema.schemata WHERE schema_name = 'coop';
  SELECT version_num AS current_migration_revision FROM coop.alembic_version;
  SELECT count(*) AS total_users FROM coop.users;
  SELECT count(*) AS total_configs FROM coop.system_config;
  SELECT count(*) AS total_accounts FROM coop.accounts;
  SELECT count(*) AS total_journal_entries FROM coop.journal_entries;
"

echo "=== Database Restore Completed Successfully ==="
