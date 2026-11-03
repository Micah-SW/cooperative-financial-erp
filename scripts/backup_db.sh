#!/usr/bin/env bash
# ==============================================================================
# Cooperative Financial Management ERP — Automated PostgreSQL Backup
# Filename: scripts/backup_db.sh
# ==============================================================================
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-./backups}"
PGHOST="${PGHOST:-localhost}"
PGPORT="${PGPORT:-5432}"
PGUSER="${PGUSER:-coop_user}"
PGDATABASE="${PGDATABASE:-coop_erp}"
RETENTION_DAYS="${RETENTION_DAYS:-30}"

mkdir -p "$BACKUP_DIR"

TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
BACKUP_FILENAME="coop_erp_backup_${TIMESTAMP}.sql.gz"
BACKUP_FILE="${BACKUP_DIR}/${BACKUP_FILENAME}"
CHECKSUM_FILE="${BACKUP_FILE}.sha256"

echo "=== [$(date --iso-8601=seconds)] Starting Database Backup ==="
echo "Target: ${PGUSER}@${PGHOST}:${PGPORT}/${PGDATABASE}"
echo "Destination: ${BACKUP_FILE}"

# Execute pg_dump with clean DROP statements and compress via gzip
pg_dump \
  -h "$PGHOST" \
  -p "$PGPORT" \
  -U "$PGUSER" \
  -d "$PGDATABASE" \
  --clean \
  --if-exists \
  --no-owner \
  --no-privileges \
  | gzip -9 > "$BACKUP_FILE"

# Generate SHA-256 Checksum
if command -v sha256sum >/dev/null 2>&1; then
  sha256sum "$BACKUP_FILE" > "$CHECKSUM_FILE"
elif command -v shasum >/dev/null 2>&1; then
  shasum -a 256 "$BACKUP_FILE" > "$CHECKSUM_FILE"
else
  openssl dgst -sha256 "$BACKUP_FILE" | awk '{print $2}' > "$CHECKSUM_FILE"
fi

FILE_SIZE=$(ls -lh "$BACKUP_FILE" | awk '{print $5}')
SHA256_HASH=$(cat "$CHECKSUM_FILE" | awk '{print $1}')

echo "=== Backup Completed Successfully ==="
echo "File Size: ${FILE_SIZE}"
echo "SHA-256 Checksum: ${SHA256_HASH}"
echo "Checksum File: ${CHECKSUM_FILE}"

# Retention Pruning
if [ -n "$RETENTION_DAYS" ] && [ "$RETENTION_DAYS" -gt 0 ]; then
  echo "Pruning backups older than ${RETENTION_DAYS} days in ${BACKUP_DIR}..."
  find "$BACKUP_DIR" -type f -name "coop_erp_backup_*.sql.gz*" -mtime +"$RETENTION_DAYS" -exec rm -f {} + || true
fi
