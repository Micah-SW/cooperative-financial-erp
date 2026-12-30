#!/usr/bin/env bash
# ==============================================================================
# Cooperative Financial Management ERP — Automated PostgreSQL Backup
# Backup Principle & Encrypted Archive Management
# Filename: scripts/backup_db.sh
# ==============================================================================
set -euo pipefail
umask 077

BACKUP_DIR="${BACKUP_DIR:-./backups}"
DAILY_DIR="${BACKUP_DIR}/daily"
WAL_DIR="${BACKUP_DIR}/wal_archive"
CHECKPOINT_DIR="${BACKUP_DIR}/checkpoints"

PGHOST="${PGHOST:-localhost}"
PGPORT="${PGPORT:-5432}"
PGUSER="${PGUSER:-coop_backup}"
PGDATABASE="${PGDATABASE:-coop_erp}"
RETENTION_DAYS="${RETENTION_DAYS:-30}"
ENCRYPTION_KEY="${BACKUP_ENCRYPTION_KEY:-}"
ENCRYPTION_KEY_FILE="${BACKUP_ENCRYPTION_KEY_FILE:-}"

if [ -z "$ENCRYPTION_KEY" ] && [ -n "$ENCRYPTION_KEY_FILE" ] && [ -f "$ENCRYPTION_KEY_FILE" ]; then
  ENCRYPTION_KEY=$(cat "$ENCRYPTION_KEY_FILE" | tr -d '\r\n')
fi

if [[ -z "$ENCRYPTION_KEY" && ( -n "$ENCRYPTION_KEY_FILE" || "${ALLOW_PLAINTEXT_BACKUP:-0}" != 1 ) ]]; then
  echo "Backup encryption key required" >&2
  exit 1
fi
mkdir -p "$DAILY_DIR" "$WAL_DIR" "$CHECKPOINT_DIR"

TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
BASE_FILENAME="coop_erp_backup_${TIMESTAMP}_$$"
GZIP_FILE="${DAILY_DIR}/${BASE_FILENAME}.sql.gz"
FINAL_FILE="$GZIP_FILE"
trap 'rm -f -- "$GZIP_FILE"' EXIT

echo "=== [$(date --iso-8601=seconds)] Starting Database Backup ==="
echo "Target: ${PGUSER}@${PGHOST}:${PGPORT}/${PGDATABASE}"
echo "Destination: ${DAILY_DIR}"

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
  | gzip -9 > "$GZIP_FILE"

# Optional AES-256 Archive Encryption
if [ -n "$ENCRYPTION_KEY" ]; then
  echo "Applying AES-256 Archive Encryption..."
  ENC_FILE="${GZIP_FILE}.enc"
  COOP_ARCHIVE_KEY="$ENCRYPTION_KEY" openssl enc -aes-256-cbc -salt -pbkdf2 -iter 100000 -in "$GZIP_FILE" -out "$ENC_FILE" -pass env:COOP_ARCHIVE_KEY
  rm -f "$GZIP_FILE"
  FINAL_FILE="$ENC_FILE"
fi

# Generate SHA-256 Checksum on final artifact
CHECKSUM_FILE="${FINAL_FILE}.sha256"
if command -v sha256sum >/dev/null 2>&1; then
  sha256sum "$FINAL_FILE" > "$CHECKSUM_FILE"
elif command -v shasum >/dev/null 2>&1; then
  shasum -a 256 "$FINAL_FILE" > "$CHECKSUM_FILE"
else
  openssl dgst -sha256 "$FINAL_FILE" | awk '{print $NF}' > "$CHECKSUM_FILE"
fi

FILE_SIZE=$(ls -lh "$FINAL_FILE" | awk '{print $5}')
SHA256_HASH=$(cat "$CHECKSUM_FILE" | awk '{print $1}')

echo "=== Backup Completed Successfully ==="
echo "Artifact         : ${FINAL_FILE}"
echo "File Size        : ${FILE_SIZE}"
echo "SHA-256 Checksum : ${SHA256_HASH}"
echo "Checksum File    : ${CHECKSUM_FILE}"

echo ""
echo "Database archive only. Preserve the matched vault files and keys separately. Verify off-site copies, immutability and restoration independently."

trap - EXIT
# Retention Pruning
if [ -n "$RETENTION_DAYS" ] && [ "$RETENTION_DAYS" -gt 0 ]; then
  echo "Pruning daily backups older than ${RETENTION_DAYS} days in ${DAILY_DIR}..."
  find "$DAILY_DIR" -type f -name "coop_erp_backup_*.sql.gz*" -mtime +"$RETENTION_DAYS" -exec rm -f {} + || true
fi
