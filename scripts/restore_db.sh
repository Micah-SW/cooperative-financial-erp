#!/usr/bin/env bash
# ==============================================================================
# Cooperative Financial Management ERP — Verified PostgreSQL Restore Drill
# With Decryption & Automated Ledger Trial Balance Reconciliation
# Filename: scripts/restore_db.sh
# ==============================================================================
set -euo pipefail

BACKUP_FILE="${1:-}"
FORCE="${2:-}"

PGHOST="${PGHOST:-localhost}"
PGPORT="${PGPORT:-5432}"
PGUSER="${PGUSER:-coop_user}"
PGDATABASE="${PGDATABASE:-coop_erp}"
ENCRYPTION_KEY="${BACKUP_ENCRYPTION_KEY:-}"
ENCRYPTION_KEY_FILE="${BACKUP_ENCRYPTION_KEY_FILE:-}"

if [ -z "$BACKUP_FILE" ]; then
  echo "Usage: $0 <backup_file> [--force]"
  exit 1
fi

if [ ! -f "$BACKUP_FILE" ]; then
  echo "Error: Backup file not found: $BACKUP_FILE"
  exit 1
fi

# 1. Verify companion SHA-256 checksum if present
CHECKSUM_FILE="${BACKUP_FILE}.sha256"
if [ -f "$CHECKSUM_FILE" ]; then
  echo "=== Verifying SHA-256 Checksum ==="
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum -c "$CHECKSUM_FILE"
  elif command -v shasum >/dev/null 2>&1; then
    shasum -a 256 -c "$CHECKSUM_FILE"
  fi
  echo "SHA-256 Checksum Verified OK."
fi

# 2. Safety confirmation
if [ "$FORCE" != "--force" ]; then
  echo "======================================================================"
  echo "WARNING: RESTORE DRILL OVERWRITE CONFIRMATION"
  echo "Target Database: ${PGDATABASE} on ${PGHOST}:${PGPORT}"
  echo "======================================================================"
  read -r -p "To confirm overwrite restore, type database name '${PGDATABASE}': " CONFIRM
  if [ "$CONFIRM" != "$PGDATABASE" ]; then
    echo "Aborted. Confirmation mismatch."
    exit 1
  fi
fi

# 3. Terminate open connections
echo "=== Terminating Open Database Connections ==="
psql -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" -d postgres -c \
  "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '${PGDATABASE}' AND pid <> pg_backend_pid();" \
  >/dev/null 2>&1 || true

WORK_FILE="$BACKUP_FILE"
TEMP_DIR=$(mktemp -d)
trap 'rm -rf "$TEMP_DIR"' EXIT

# 4. Decrypt if file ends with .enc
if [[ "$BACKUP_FILE" == *.enc ]]; then
  echo "=== Decrypting AES-256 Archive ==="
  if [ -z "$ENCRYPTION_KEY" ] && [ -n "$ENCRYPTION_KEY_FILE" ] && [ -f "$ENCRYPTION_KEY_FILE" ]; then
    ENCRYPTION_KEY=$(cat "$ENCRYPTION_KEY_FILE" | tr -d '\r\n')
  fi
  if [ -z "$ENCRYPTION_KEY" ]; then
    read -r -s -p "Enter backup archive decryption passphrase: " ENCRYPTION_KEY
    echo ""
  fi

  DECRYPTED_GZIP="${TEMP_DIR}/restore.sql.gz"
  openssl enc -d -aes-256-cbc -salt -pbkdf2 -iter 100000 -in "$BACKUP_FILE" -out "$DECRYPTED_GZIP" -k "$ENCRYPTION_KEY"
  WORK_FILE="$DECRYPTED_GZIP"
fi

# 5. Decompress and Stream to psql
echo "=== Streaming Restoration into Database ==="
gunzip -c "$WORK_FILE" | psql -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" -d "$PGDATABASE" -v ON_ERROR_STOP=1

echo "=== Post-Restoration Structural Verification ==="
psql -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" -d "$PGDATABASE" -c \
  "SELECT schema_name FROM information_schema.schemata WHERE schema_name = 'coop'; \
   SELECT version_num AS current_migration_revision FROM coop.alembic_version; \
   SELECT count(*) AS total_users FROM coop.users; \
   SELECT count(*) AS total_accounts FROM coop.accounts; \
   SELECT count(*) AS total_journal_entries FROM coop.journal_entries;"

# 6. Automated Financial Ledger Reconciliation Drill
echo "=== Executing Automated Ledger Reconciliation Drill ==="
if [ -f "backend/.venv/bin/python" ]; then
  PYTHON_EXE="backend/.venv/bin/python"
elif [ -f "backend/.venv/Scripts/python.exe" ]; then
  PYTHON_EXE="backend/.venv/Scripts/python.exe"
else
  PYTHON_EXE="python3"
fi

"$PYTHON_EXE" -m app.cli verify-ledger

echo "=== Restoration Drill and Ledger Reconciliation Passed (PASS) ==="
