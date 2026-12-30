> **Historical document** — This snapshot may contain superseded policies, credentials for test fixtures or obsolete commands. Use the [current guides](../../README.md) for deployment and operation.

# Ethiopian Women's Cooperative ERP — Production Operations Runbook (`RUNBOOKS.md`)

This operational runbook provides standard operating procedures, architectural topology, configuration management, deployment guides, monitoring instructions, backup/recovery automation, and Maker-Checker governance for the Ethiopian Women's Cooperative ERP.

---

## Table of Contents
1. [System Overview & Architecture Topology](#1-system-overview--architecture-topology)
2. [Production Environment Setup & Pre-requisites](#2-production-environment-setup--pre-requisites)
3. [Secret Management & Key Rotation Procedure](#3-secret-management--key-rotation-procedure)
4. [Database Initialization, Migrations & Bootstrap](#4-database-initialization-migrations--bootstrap)
5. [High-Availability Docker Deployment & Compose Instructions](#5-high-availability-docker-deployment--compose-instructions)
6. [Health Monitoring, Liveness/Readiness Probes & Troubleshooting](#6-health-monitoring-livenessreadiness-probes--troubleshooting)
7. [Automated Backup, Verification & Disaster Recovery](#7-automated-backup-verification--disaster-recovery)
8. [Maker-Checker Segregation & Administrative User Management](#8-maker-checker-segregation--administrative-user-management)

---

## 1. System Overview & Architecture Topology

### 1.1 Architecture & Stack
- **System Paradigm**: Modular monolith engineered for an Ethiopian Women's Cooperative (~150 members, ETB currency).
- **Backend Stack**: Python 3.11/3.13, FastAPI, SQLAlchemy 2.0 (asyncio), PostgreSQL 16 (`pgcrypto`, dedicated schema `coop`), Alembic migrations, Pydantic v2.
- **Frontend Stack**: React 18, TypeScript 5+, Vite, Tailwind CSS, Lucide icons, Ethiopian Calendar / Date utilities (`@/utils/ethiopianDate`), ETB fixed-point formatting (`@/utils/currency`).
- **Reverse Proxy & Gateway**: Nginx Alpine reverse proxy serving static React assets and transparently proxying `/api/` traffic to FastAPI Uvicorn on port 8000.

### 1.2 Core Architectural Tenets
1. **Monetary Precision**: Strictly fixed-point `Decimal(15,2)` arithmetic (`ROUND_HALF_UP`). Zero floats across models, schemas, and computations.
2. **Double-Entry Ledger Invariant**: Every posted financial transaction adheres strictly to `sum(debits) == sum(credits)`.
3. **Append-Only Immutability**: PostgreSQL triggers prevent `UPDATE`, `DELETE`, and `TRUNCATE` operations on `coop.audit_log`, `coop.shares`, and ledger journal tables. Corrections execute exclusively via linked symmetrical reversals (`reversal_of_entry_id`).
4. **Policy Quarantine**: Unresolved cooperative bylaws rules (UBR-1 through UBR-18, member exit payout formulas, dividend allocations) are quarantined behind explicit human-review administrative gates.

### 1.3 Container Network Topology
```
[ Client Browser ]
        │ HTTP / HTTPS (Port 80 / 443)
        ▼
[ frontend (Nginx Alpine) ] ── frontend_net (Bridge)
        │
        │ Reverse Proxy: /api/* -> http://backend:8000/api/*
        │ Static SPA: try_files $uri $uri/ /index.html
        ▼
[ backend (FastAPI / Uvicorn) ] ── backend_net (Internal Bridge)
        │
        │ Async PostgreSQL Connection (SQLAlchemy 2.0 / asyncpg)
        ▼
[ db (PostgreSQL 16 Alpine) ] (Port 5432 Internal Only in Prod)
        │
        └── Volume: coop_pgdata_prod
```

---

## 2. Production Environment Setup & Pre-requisites

### 2.1 Hardware Sizing Recommendations
- **CPU**: Minimum 2 vCPUs (x86_64 or ARM64).
- **RAM**: Minimum 4 GB RAM (8 GB recommended for concurrent batch contribution imports and large ledger queries).
- **Storage**: Minimum 20 GB NVMe SSD with automated weekly volume snapshots.
- **Network**: 100 Mbps uplink with static IPv4 and firewall-filtered ingress.

### 2.2 Host Operating System & Packages
Supported Linux distributions: Ubuntu 22.04 LTS, Ubuntu 24.04 LTS, Debian 12, or Windows Server 2022.

Required system packages:
```bash
sudo apt-get update && sudo apt-get install -y \
  ca-certificates \
  curl \
  gnupg \
  lsb-release \
  openssl \
  gzip \
  postgresql-client-16
```

### 2.3 Docker Engine Installation
Install Docker Engine 24+ and Docker Compose v2.20+:
```bash
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
sudo chmod a+r /etc/apt/keyrings/docker.gpg

echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \
  $(lsb_release -cs) stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

### 2.4 Firewall Configuration (UFW)
```bash
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow 22/tcp comment 'SSH Administration'
sudo ufw allow 80/tcp comment 'HTTP Web'
sudo ufw allow 443/tcp comment 'HTTPS TLS'
sudo ufw enable
```
*Note: Port 5432 (PostgreSQL) is strictly prohibited from public firewall exposure.*

---

## 3. Secret Management & Key Rotation Procedure

### 3.1 Environment Secret Specification
Production secrets must be stored in a secured file (e.g. `/opt/coop_erp/.env.production`) with permissions `chmod 600 .env.production`.

| Environment Variable | Description | Security Requirements |
|---|---|---|
| `ENVIRONMENT` | Runtime environment name | Must be set to `production` or `prod`. |
| `SECRET_KEY` | JWT signing secret key | Minimum 32 characters, high-entropy hex string. |
| `POSTGRES_USER` | PostgreSQL superuser/owner | Default `coop_user` or dedicated administrative role. |
| `POSTGRES_PASSWORD` | PostgreSQL database password | Minimum 24 characters, cryptographically random. |
| `POSTGRES_DB` | Production database name | Set to `coop_erp`. |
| `DATABASE_URL` | Asyncpg connection URI | `postgresql+asyncpg://${POSTGRES_USER}:${POSTGRES_PASSWORD}@db:5432/${POSTGRES_DB}` |
| `DEBUG` | Application debug mode | **MUST** be `false`. App startup halts if `true` in production. |
| `CORS_ORIGINS` | Permitted origins | JSON array of trusted domains, e.g. `'["https://erp.coop.et"]'`. |
| `BOOTSTRAP_ADMIN_PASSWORD`| Initial admin password | Used during first-time bootstrap CLI; unset afterwards. |

### 3.2 Generating Production Secrets
```bash
# Generate 64-character hex SECRET_KEY
openssl rand -hex 32

# Generate 32-character base64 POSTGRES_PASSWORD
openssl rand -base64 24
```

### 3.3 Key Rotation Playbook
1. **JWT `SECRET_KEY` Rotation**:
   - Schedule during off-peak hours (forces active session logout; users re-authenticate).
   - Generate new secret: `NEW_KEY=$(openssl rand -hex 32)`
   - Update `.env.production` with `SECRET_KEY=$NEW_KEY`.
   - Reload backend container:
     ```bash
     docker compose -f infrastructure/docker/docker-compose.prod.yml up -d backend
     ```
   - Verify health: `curl -f http://localhost/api/v1/health`.

2. **Database Password Rotation**:
   - Connect to PostgreSQL:
     ```bash
     docker compose -f infrastructure/docker/docker-compose.prod.yml exec -it db psql -U coop_user -d coop_erp
     ```
   - Execute ALTER USER:
     ```sql
     ALTER USER coop_user WITH PASSWORD 'NewSecurePassword123!';
     ```
   - Update `POSTGRES_PASSWORD` and `DATABASE_URL` in `.env.production`.
   - Restart database and backend services:
     ```bash
     docker compose -f infrastructure/docker/docker-compose.prod.yml restart db backend
     ```

### 3.4 Audit Trail Secret Redaction Guarantee
All audit log entries recorded via `audit_service.log()` pass through recursive sanitization. The following keys are automatically replaced with `[REDACTED]`:
- `password`, `hashed_password`, `password_hash`, `old_password`, `new_password`, `current_password`
- `token`, `access_token`, `refresh_token`, `authorization`
- `secret`, `secret_key`, `key`, `api_key`, `credential`

---

## 4. Database Initialization, Migrations & Bootstrap

### 4.1 Cold-Start Database Initialization
When provisioning a new production server:

1. **Start PostgreSQL Container**:
   ```bash
   docker compose -f infrastructure/docker/docker-compose.prod.yml up -d db
   ```
2. **Wait for Health Status**:
   ```bash
   docker compose -f infrastructure/docker/docker-compose.prod.yml ps db
   ```
   *Verify state is `healthy`.*

3. **Apply Alembic Migrations to Head**:
   ```bash
   docker compose -f infrastructure/docker/docker-compose.prod.yml run --rm backend alembic upgrade head
   ```

4. **Verify Applied Revision**:
   ```bash
   docker compose -f infrastructure/docker/docker-compose.prod.yml exec db \
     psql -U coop_user -d coop_erp -c "SELECT version_num FROM coop.alembic_version;"
   ```
   *Expected: `20261027_0001`.*


### 4.2 Administrative Bootstrapping

Run the following one-time initialization commands after database migrations
have completed successfully.

Execute the commands in this exact order:

1. **Bootstrap Initial Administrator**

   Create the first authorized administrator. The CLI prompts for the
   password interactively. Enter a unique, strong password and store it
   securely.

   ```bash
   docker compose -f infrastructure/docker/docker-compose.prod.yml run --rm -it backend \
     python -m app.cli bootstrap-admin \
     --username superadmin \
     --email admin@coop.local \
     --full-name "Primary System Administrator"
   ```

2. **Bootstrap Cooperative System Configuration**

   ```bash
   docker compose -f infrastructure/docker/docker-compose.prod.yml run --rm backend \
     python -m app.cli bootstrap-config
   ```

   Initializes the system configuration defaults. Before processing live
   financial transactions, verify all seeded values against the cooperative's
   approved decisions.

3. **Bootstrap Chart of Accounts (COA)**

   ```bash
   docker compose -f infrastructure/docker/docker-compose.prod.yml run --rm backend \
     python -m app.cli bootstrap-coa
   ```

   The current bootstrap implementation creates these nine accounts:

   | Code | Account Name |
   |---|---|
   | 1010 | Bank / Cash Control |
   | 1050 | Mall Project Asset |
   | 2010 | Member Refundable Control |
   | 2090 | Suspense Account |
   | 3010 | Member Share Capital Equity |
   | 3090 | Opening Balance Equity |
   | 4010 | Operating Contribution Income |
   | 4020 | Rental Income |
   | 5010 | Operating Expense |

   These names reflect the current software implementation. They do not
   constitute formal approval of the cooperative's accounting classifications.
   See ADR-0001 for the outstanding accounting-policy review.

**Important:** Do not place administrator passwords in command arguments,
environment variables, scripts, documentation, or source control.

### 4.3 Migration Rollback & Inspection
- **Dry-run SQL Inspection**:
  ```bash
  docker compose -f infrastructure/docker/docker-compose.prod.yml run --rm backend \
    alembic upgrade head --sql
  ```
- **Single-Step Downgrade**:
  ```bash
  docker compose -f infrastructure/docker/docker-compose.prod.yml run --rm backend \
    alembic downgrade -1
  ```

---

## 5. High-Availability Docker Deployment & Compose Instructions

### 5.1 Deployment Configurations
- Development / Testing: Root `docker-compose.yml` (ports 8000 and 3000 mapped to host).
- Production: `infrastructure/docker/docker-compose.prod.yml` (isolated internal network; port 80/443 exposed via Nginx).

### 5.2 Starting the Production Stack
```bash
# Navigate to project root
cd /opt/coop_erp

# Build and launch all containers in detached mode
docker compose -f infrastructure/docker/docker-compose.prod.yml up -d --build
```

### 5.3 Verifying Running Containers
```bash
docker compose -f infrastructure/docker/docker-compose.prod.yml ps
```
Expected output:
```
NAME                 IMAGE                     COMMAND                  SERVICE   STATUS              PORTS
coop_backend_prod    coop_erp-backend          "/app/docker-entrypo…"   backend   running (healthy)
coop_db_prod         postgres:16-alpine        "docker-entrypoint.s…"   db        running (healthy)
coop_frontend_prod   coop_erp-frontend         "/docker-entrypoint.…"   frontend  running (healthy)   0.0.0.0:80->80/tcp
```

### 5.4 Container Log Inspection
```bash
# Tail logs across all services
docker compose -f infrastructure/docker/docker-compose.prod.yml logs -f --tail=100

# Backend specific logs
docker compose -f infrastructure/docker/docker-compose.prod.yml logs -f backend

# Nginx web server access logs
docker compose -f infrastructure/docker/docker-compose.prod.yml logs -f frontend
```

### 5.5 Performing Zero-Downtime Rolling Restarts
```bash
# Restart backend without dropping database connections
docker compose -f infrastructure/docker/docker-compose.prod.yml restart backend

# Reload Nginx configuration in frontend without restarting container
docker compose -f infrastructure/docker/docker-compose.prod.yml exec frontend nginx -s reload
```

---

## 6. Health Monitoring, Liveness/Readiness Probes & Troubleshooting

### 6.1 Probe Endpoints Specification

| Probe Endpoint | Target Container | Purpose | Response |
|---|---|---|---|
| `GET /health` | Backend / Root Proxy | Container liveness check | `200 OK`: `{"status":"healthy", "uptime_seconds": ...}` |
| `GET /ready` | Backend / Root Proxy | Dependency readiness check (`SELECT 1`) | `200 OK`: `{"status":"ready", "database":"connected"}` or `503` |
| `GET /api/v1/health` | Backend API | Detailed diagnostic telemetry | `200 OK`: latency ms, alembic revision, environment, uptime |

### 6.2 Monitoring Probing via Curl
```bash
# Check overall system health
curl -s http://localhost/api/v1/health | jq .

# Example response:
# {
#   "status": "healthy",
#   "app": "Cooperative Financial Management ERP",
#   "version": "0.1.0",
#   "environment": "production",
#   "uptime_seconds": 3842.15,
#   "timestamp": "2026-10-28T09:00:00.000000Z",
#   "database": {
#     "status": "connected",
#     "latency_ms": 1.42,
#     "error": null
#   },
#   "migration": {
#     "status": "up_to_date",
#     "current_revision": "20261027_0001",
#     "expected_head": "20261027_0001"
#   }
# }
```

### 6.3 Diagnostic Troubleshooting Matrix

| Symptom | Probable Cause | Corrective Action |
|---|---|---|
| Backend fails to start with `ValueError: CRITICAL SECURITY CONFIGURATION ERROR` | `ENVIRONMENT=production` with default `SECRET_KEY`, `DEBUG=true`, or default DB URL | Update `.env.production` with high-entropy `SECRET_KEY` (>=32 chars), set `DEBUG=false`, and verified DB credentials. |
| `/ready` returns HTTP 503 Service Unavailable | PostgreSQL container down or connection pool exhausted | Check DB container: `docker compose ps db`. Inspect connection counts: `SELECT count(*) FROM pg_stat_activity;`. |
| `/api/v1/health` reports `migration.status: "diverged"` | Pending Alembic migration unapplied | Run `alembic upgrade head` via entrypoint or manual command. |
| Browser navigation to deep URLs returns 404 | Nginx missing SPA `try_files` directive | Verify `frontend/nginx.conf` has `try_files $uri $uri/ /index.html;`. |
| Audit logs show `[REDACTED]` for unexpected fields | Field key matches `SENSITIVE_KEYS` set | Renaming domain attribute if it is not sensitive, or keep redaction for security compliance. |

---

## 7. 3-2-1-1-0 Automated Backup, WAL Archiving & Point-In-Time Disaster Recovery

### 7.1 The 3-2-1-1-0 Institutional Backup Architecture
To protect cooperative financial assets and satisfy fintech regulatory standards, the backup subsystem adheres to the **3-2-1-1-0 principle**:
1. **[3] Three Copies of Data**:
   - Copy 1: Primary production PostgreSQL database cluster (`coop_pgdata_prod`).
   - Copy 2: Local hourly encrypted WAL segments + daily base backups (`./backups/daily` and `./backups/wal_archive`).
   - Copy 3: Secondary off-site / cloud encrypted replica vault.
2. **[2] Two Different Storage Media**:
   - Medium 1: High-speed local NVMe SSD storage for primary operational database and staging.
   - Medium 2: Detached S3-compatible cold object storage / network-isolated vault volume.
3. **[1] One Off-Site Location**:
   - Geographically distinct region / offsite cloud facility (AWS S3 / GCS / remote NAS) isolated from local datacenter disasters.
4. **[1] One Immutable (WORM) / Air-Gapped Copy**:
   - Configured with Object Lock (Compliance Mode) or GCS Retention Policy (Write Once, Read Many). Backups cannot be modified or deleted even by cluster administrators for 90 days, guaranteeing ransomware immunity.
5. **[0] Zero Errors on Automated Restore Drills**:
   - Mandatory routine restoration drills verifying schema integrity, triggers, and 100% financial ledger trial balance equilibrium.

### 7.2 Dedicated Backup Service Role (`coop_backup`)
Backups execute using a dedicated read-only role with minimal privileges instead of application credentials:
```sql
CREATE ROLE coop_backup WITH LOGIN PASSWORD '${BACKUP_USER_PASSWORD}';
GRANT CONNECT ON DATABASE coop_erp TO coop_backup;
GRANT USAGE ON SCHEMA coop TO coop_backup;
GRANT SELECT ON ALL TABLES IN SCHEMA coop TO coop_backup;
ALTER DEFAULT PRIVILEGES IN SCHEMA coop GRANT SELECT ON TABLES TO coop_backup;
```

### 7.3 Automated Backup Script Execution & AES-256 Encryption
Cross-platform backup scripts support streaming gzip compression, AES-256 encryption, and companion SHA-256 verification:
- Linux / Bash: `scripts/backup_db.sh`
- Windows / PowerShell: `scripts/backup_db.ps1`

#### Execution Examples:
```bash
# Linux Bash Execution with AES-256 Encryption
export BACKUP_ENCRYPTION_KEY="SecureCoopArchiveKey2026!"
chmod +x scripts/backup_db.sh
./scripts/backup_db.sh

# Or via Docker Compose
docker compose -f infrastructure/docker/docker-compose.prod.yml exec db \
  pg_dump -U coop_backup -d coop_erp --clean --if-exists --no-owner --no-privileges \
  | gzip -9 \
  | openssl enc -aes-256-cbc -salt -pbkdf2 -iter 100000 -out backups/daily/coop_erp_backup_$(date +%Y%m%d_%H%M%S).sql.gz.enc -k "$BACKUP_ENCRYPTION_KEY"
```

```powershell
# Windows PowerShell Execution with Encryption Key
.\scripts\backup_db.ps1 -BackupDir "./backups" -RetentionDays 30 -EncryptionKey "SecureCoopArchiveKey2026!"
```

### 7.4 Automated Cron Schedule (Linux Host)
Add the following job to `/etc/cron.d/coop_erp_backup`:
```cron
# Execute daily encrypted backup at 02:00 AM UTC with 30-day retention
0 2 * * * coop_backup BACKUP_ENCRYPTION_KEY_FILE=/etc/coop/backup.key /opt/coop_erp/scripts/backup_db.sh >> /var/log/coop_backup.log 2>&1
```

### 7.5 PostgreSQL Continuous WAL Archiving & Point-In-Time Recovery (PITR)

#### 1. Cluster Configuration (`postgresql.conf`):
Continuous write-ahead logging (WAL) enables Point-In-Time Recovery to any specific second:
```ini
wal_level = replica
archive_mode = on
archive_command = 'test ! -f /var/lib/postgresql/wal_archive/%f && cp %p /var/lib/postgresql/wal_archive/%f'
archive_timeout = 300       # Forces WAL segment rotation every 5 minutes
max_wal_senders = 10
wal_keep_size = 1024MB
```

#### 2. Service Level Objectives:
- **Recovery Point Objective (RPO)**: $\le 5\text{ minutes}$ (guaranteed by continuous WAL archiving and `archive_timeout = 300`).
- **Recovery Time Objective (RTO)**: $\le 15\text{ minutes}$ (measured during automated base backup and WAL replay drills).

#### 3. Point-In-Time Recovery (PITR) Execution Procedure:
When an accidental corruption or catastrophic hardware failure occurs:
1. **Stop Services**:
   ```bash
   docker compose -f infrastructure/docker/docker-compose.prod.yml stop backend db
   ```
2. **Quarantine Corrupt Data Directory**:
   ```bash
   mv /var/lib/postgresql/data /var/lib/postgresql/data_corrupt_$(date +%Y%m%d_%H%M%S)
   mkdir -p /var/lib/postgresql/data
   chmod 700 /var/lib/postgresql/data
   ```
3. **Restore Base Backup**:
   ```bash
   # Decrypt and extract base backup into empty data directory
   openssl enc -d -aes-256-cbc -salt -pbkdf2 -iter 100000 -in backups/daily/coop_erp_backup_YYYYMMDD_HHMMSS.sql.gz.enc -k "$BACKUP_ENCRYPTION_KEY" \
     | gunzip -c | psql -U coop_backup -d coop_erp
   ```
4. **Configure WAL Replay & Signal Recovery**:
   Create the recovery signal trigger file:
   ```bash
   touch /var/lib/postgresql/data/recovery.signal
   ```
   Append replay settings to `/var/lib/postgresql/data/postgresql.auto.conf`:
   ```ini
   restore_command = 'cp /var/lib/postgresql/wal_archive/%f %p'
   recovery_target_time = '2026-11-03 14:30:00 UTC'
   recovery_target_action = 'promote'
   ```
5. **Start PostgreSQL Cluster**:
   ```bash
   docker compose -f infrastructure/docker/docker-compose.prod.yml start db
   ```
   PostgreSQL replays WAL segments up to `recovery_target_time`, automatically removes `recovery.signal`, and promotes the instance to primary.

### 7.6 Verified Restoration & Automated Financial Reconciliation Playbook

> **⚠️ CRITICAL WARNING**: Database restoration drops and overwrites target data. Always verify companion SHA-256 checksums and stop client traffic before restoring.

#### Restoration Execution:
```bash
# Linux Bash Execution (prompts for database name confirmation and decrypts automatically)
./scripts/restore_db.sh backups/daily/coop_erp_backup_YYYYMMDD_HHMMSS.sql.gz.enc

# Or automated non-interactive run
./scripts/restore_db.sh backups/daily/coop_erp_backup_YYYYMMDD_HHMMSS.sql.gz.enc --force
```

```powershell
# Windows PowerShell Execution
.\scripts\restore_db.ps1 -BackupFile "backups\daily\coop_erp_backup_YYYYMMDD_HHMMSS.sql.gz.enc"

# Non-interactive automated pipeline
.\scripts\restore_db.ps1 -BackupFile "backups\daily\coop_erp_backup_YYYYMMDD_HHMMSS.sql.gz.enc" -Force
```

#### Automated Financial Ledger Reconciliation Drill:
Following data restoration, the script executes `python -m app.cli verify-ledger` to independently verify:
1. **Journal Header-Line Equilibrium**: Validates that all journal entries have $\sum debits == \sum credits$ and line count $\ge 2$.
2. **Trial Balance Equilibrium**: Validates general ledger equilibrium:
   $$\sum \text{Debits} == \sum \text{Credits} \quad (\text{Variance} = 0.00)$$
3. **Share Capital Ledger-to-Registry Reconciliation**: Asserts that Account `3010` (Member Share Capital Equity) equals active member share totals in `coop.shares`.
4. **Audit Trail Cryptographic Integrity**: Validates continuous SHA-256 hash chaining across all `coop.audit_log` records and Merkle checkpoints.
If any variance or tampering is detected, restoration fails closed with a non-zero exit code.

---

## 8. Maker-Checker Segregation & Administrative User Management

### 8.1 Segregation of Duties (SoD) Matrix

| Workflow / Operation | Maker (Submitter) Roles | Checker (Approver) Roles | Disburser / Execution Roles | Enforced Constraints |
|---|---|---|---|---|
| **Expense Voucher** | `ADMIN`, `OFFICER`, `CASHIER`, `TREASURER` | `ADMIN`, `OFFICER`, `TREASURER` | `ADMIN`, `CASHIER`, `TREASURER` | `approved_by != created_by` (No self-approval allowed) |
| **Member Settlement** | `ADMIN`, `OFFICER`, `CASHIER`, `TREASURER` | `ADMIN`, `OFFICER`, `TREASURER` | `ADMIN`, `OFFICER`, `CASHIER`, `TREASURER` | Policy quarantine gate; requires explicit administrative sign-off |
| **Bank Suspense Reconcile** | System / Imported | `ADMIN`, `OFFICER`, `TREASURER` | N/A | Requires valid deposit reference and verified member ID |
| **Ledger Journal Reversal** | Any Authorized Role | `ADMIN`, `OFFICER`, `TREASURER` | Automatic Ledger Post | Linked via `reversal_of_entry_id`; no re-reversals |
| **System Configuration** | N/A | `ADMIN` only | N/A | Effective-dated rows; concurrency `FOR UPDATE` lock |

### 8.2 User Account Lifecycle Management

1. **Creating Authorized Users**

   Administrators create staff accounts through the application's
   Admin User Management interface.

   - Assign only the permissions required for the user's responsibilities.
   - Use the application's supported credential-setting workflow.
   - Never place passwords or password hashes in source code, documentation,
     shell commands, or version-controlled scripts.
   - Ensure account creation and role changes are recorded in the application's
     audit trail.

   Direct database insertion of user records is not an approved routine
   account-creation procedure.

2. **Immediate Account Suspension**:
   - Setting `is_active = False` immediately blocks user authentication and terminates active session access (`AuthenticationError: User account is inactive`).
   - Physical deletion (`DELETE FROM coop.users`) is completely disabled in the API and service layer to protect relational audit logs and historical transactions.

3. **Last-Admin Guard**:
   - The system strictly forbids administrators from self-demoting, self-deactivating, or disabling the final remaining active administrator (`BusinessValidationError: Cannot demote or deactivate the last remaining active administrator`).


4. **Institutional 2-Person Break-Glass Emergency Recovery (2-of-3 Trustees)**

   When catastrophic administrative lockout occurs (all active administrators have lost credentials or MFA devices):
   The platform enforces a cryptographic **2-of-3 Trustee Break-Glass Authorization Protocol** (`coop.trustees` / `coop.break_glass_incidents`).

   - **No Master Backdoors**: No universal master password, no secret environment bypass, and no single-person override.
   - **Quorum Requirement**: Requires 2 distinct designated cooperative trustees (e.g. Board Chair, Supervisory Chair, Legal Counsel) to sign off out-of-band or via the CLI.
   - **Emergency Ephemeral Token**: Once 2 approvals are recorded, an emergency single-use recovery token (15-minute expiration) is issued.
   - **Mandatory Hardening**: Upon first login, the administrator is forced to rotate credentials and enroll a new MFA device.

   #### Trustee Credential Provisioning & Passphrase Management:
   Trustees authenticate emergency break-glass requests using individual, high-entropy passphrases verified via bcrypt.

   ```bash
   # Initialize or reset the 3 designated trustees with default cooperative passphrases:
   python -m app.cli bootstrap-trustees

   # Default seeded emergency passphrases (to be rotated in production):
   # - W/ro Abebech Tadesse (trustee.chair@coop.et): TrusteeChair2026!
   # - W/ro Almaz Bekele (trustee.supervisory@coop.et): TrusteeSupervisory2026!
   # - Ato Dawit Yohannes (trustee.legal@coop.et): TrusteeLegal2026!

   # Rotate a trustee's emergency passphrase:
   python -m app.cli set-trustee-passphrase \
     --trustee-email trustee.chair@coop.et \
     --passphrase "NewSecureOperationalPassphrase2026!"
   ```

   #### CLI Execution Runbook:
   ```bash
   # Step 1: Initiate Break-Glass Request
   python -m app.cli break-glass-initiate \
     --target-user admin@coop.local \
     --reason "Catastrophic loss of administrator MFA authenticator device" \
     --initiator-name "Internal Security Officer" \
     --initiator-email "security@coop.et"

   # Step 2: Trustee 1 Approval (Board Chair)
   python -m app.cli break-glass-approve \
     --incident-number BG-20261103-XXXX \
     --trustee-email trustee.chair@coop.et \
     --passphrase "TrusteeChair2026!"

   # Step 3: Trustee 2 Approval (Supervisory Committee Chair)
   python -m app.cli break-glass-approve \
     --incident-number BG-20261103-XXXX \
     --trustee-email trustee.supervisory@coop.et \
     --passphrase "TrusteeSupervisory2026!"

   # Step 4: System Verifies 2-of-3 Quorum and Issues Ephemeral Reset Token
   # Incident transitions to APPROVED status and generates a single-use recovery token
   ```

---
*Document Version: 1.2.1 — Milestone 7 Operational Runbook*
*Verified Against Codebase: 2026-11-03*
