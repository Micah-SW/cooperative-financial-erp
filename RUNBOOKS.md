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

## 7. Automated Backup, Verification & Disaster Recovery

### 7.1 Automated Backup Script Overview
The system provides dual cross-platform backup scripts supporting SHA-256 cryptographic verification and retention pruning:
- Linux / Bash: `scripts/backup_db.sh`
- Windows / PowerShell: `scripts/backup_db.ps1`

### 7.2 Manual Backup Execution
```bash
# Linux Bash Execution
chmod +x scripts/backup_db.sh
./scripts/backup_db.sh

# Or via Docker Compose environment
docker compose -f infrastructure/docker/docker-compose.prod.yml exec db \
  pg_dump -U coop_user -d coop_erp --clean --if-exists --no-owner --no-privileges | gzip -9 > backups/coop_erp_manual_$(date +%Y%m%d_%H%M%S).sql.gz
```

```powershell
# Windows PowerShell Execution
.\scripts\backup_db.ps1 -BackupDir "./backups" -RetentionDays 30
```

### 7.3 Automated Cron Schedule (Linux Host)
Add the following job to `/etc/cron.d/coop_erp_backup`:
```cron
# Execute daily backup at 02:00 AM UTC with 30-day retention
0 2 * * * root /opt/coop_erp/scripts/backup_db.sh >> /var/log/coop_backup.log 2>&1
```

### 7.4 Disaster Recovery & Database Restoration Playbook

> **⚠️ CRITICAL WARNING**: Database restoration drops and overwrites all existing data. Always verify the SHA-256 checksum and ensure all applications are stopped before initiating restoration.

#### Recovery Step-by-Step Procedure:
1. **Quarantine Active Traffic**:
   Stop backend container to prevent concurrent writes:
   ```bash
   docker compose -f infrastructure/docker/docker-compose.prod.yml stop backend
   ```
2. **Verify Backup Archive Integrity**:
   Verify the SHA-256 companion checksum:
   ```bash
   sha256sum -c backups/coop_erp_backup_YYYYMMDD_HHMMSS.sql.gz.sha256
   ```
3. **Execute Verified Restoration**:
   ```bash
   # Linux Bash Execution (prompts for database name confirmation)
   ./scripts/restore_db.sh backups/coop_erp_backup_YYYYMMDD_HHMMSS.sql.gz

   # Or non-interactively in automated pipelines with --force
   ./scripts/restore_db.sh backups/coop_erp_backup_YYYYMMDD_HHMMSS.sql.gz --force
   ```

   ```powershell
   # Windows PowerShell Execution (prompts for database name confirmation)
   .\scripts\restore_db.ps1 -BackupFile "backups\coop_erp_backup_YYYYMMDD_HHMMSS.sql.gz"

   # Or non-interactively in automated pipelines with -Force
   .\scripts\restore_db.ps1 -BackupFile "backups\coop_erp_backup_YYYYMMDD_HHMMSS.sql.gz" -Force
   ```
4. **Post-Restoration Sanity Audit**:
   The script executes sanity checks automatically. Verify the outputs:
   - Schema `coop` exists.
   - `coop.alembic_version` matches expected head (`20261027_0001`).
   - Non-zero counts for `coop.users`, `coop.accounts`, `coop.system_config`, and `coop.journal_entries`.
5. **Restart Application Services**:
   ```bash
   docker compose -f infrastructure/docker/docker-compose.prod.yml start backend
   ```
6. **Verify System Health**:
   ```bash
   curl -f http://localhost/api/v1/health
   ```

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


4. **Emergency Administrator Recovery**

   The `bootstrap-admin` command is intended exclusively for initial
   administrator provisioning. It refuses to create another administrator
   when an ADMIN account already exists.

   It does not provide password-reset functionality and must not be treated
   as an emergency recovery mechanism.

   **When another authorized administrator can sign in:**

   Use the application's supported administrative user-management workflow
   to restore access or provision another administrator, provided the
   workflow supports the required operation. Verify that the action is
   recorded in the audit trail.

   **When no authorized administrator can sign in:**

   The current CLI does not provide a dedicated administrator recovery
   command. Do not rerun `bootstrap-admin` or directly modify user records
   as a routine recovery procedure.

   Escalate to the designated system owner and use a separately approved
   and tested recovery procedure.

   **Outstanding operational requirement:** A documented, tested
   administrator recovery mechanism must be implemented before production
   deployment.

---
*Document Version: 1.1.0 — Milestone 6 Operational Runbook*  
*Verified Against Codebase: 2026-10-28*
