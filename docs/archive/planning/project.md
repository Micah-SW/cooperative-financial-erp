> **Historical document** — This snapshot may contain superseded policies, credentials for test fixtures or obsolete commands. Use the [current guides](../../README.md) for deployment and operation.

# Project: Ethiopian Women's Cooperative ERP

## Architecture
- **Paradigm**: Modular Monolith for an Ethiopian Women's Cooperative (~150 members, ETB currency).
- **Backend Stack**: Python 3.11+, FastAPI, SQLAlchemy 2.0 (asyncio), PostgreSQL 15+ (`pgcrypto`, schema `coop`), Alembic migrations, Pydantic v2.
- **Frontend Stack**: React 18, TypeScript 5+, Vite, Tailwind CSS, Lucide icons, Ethiopian Calendar/Date utilities.
- **Architectural Tenets**:
  - Strictly fixed-point `Decimal` arithmetic (`NUMERIC(15,2)`, `ROUND_HALF_UP`); zero floats in domain models, schemas, and calculations.
  - Double-entry accounting engine: every posting balances `sum(debits) == sum(credits)`.
  - Append-only immutability: financial journals and audit logs cannot be updated or deleted; corrections only via explicit linked reversals.
  - Strict policy quarantine: legal and bylaws decisions (UBR-1 through UBR-18, payout formulas, opening balances) are quarantined behind human review gates.
  - Role-Based Access Control (Admin, Officer/Cashier, Auditor, Member).

## Code Layout
- `backend/app/core/`: Application settings, security, enums, exceptions, audit logging, money utilities.
- `backend/app/models/`: SQLAlchemy declarative models (Schema: `coop`).
- `backend/app/schemas/`: Pydantic input/output schemas with Decimal serialization.
- `backend/app/services/`: Pure business logic services (member, share, config, ledger, contribution, bank, project, property, expense, report).
- `backend/app/api/v1/`: FastAPI routers and dependency injection.
- `backend/alembic/versions/`: Linear, reversible database migration scripts.
- `backend/tests/`: Unit and integration test suites with isolated disposable databases.
- `frontend/src/api/`: Typed HTTP client and backend API integration.
- `frontend/src/components/`: Reusable UI components, layouts, forms, and widgets.
- `frontend/src/context/`: Authentication and application state providers.
- `frontend/src/pages/`: Route-level pages for all cooperative workflows.
- `frontend/src/utils/`: Formatting utilities for Ethiopian currency (ETB), calendar dates, and validation.
- `infrastructure/`: Docker Compose configurations, PostgreSQL scripts, and backup runbooks.

---

## Feature Inventory

Every feature discovered during the survey is cataloged and assigned to a specific milestone.

| # | Feature | Description | Milestone | Source |
|---|---------|-------------|-----------|--------|
| 1 | Effective-Dated Configuration & Concurrency Guard | System configuration with `effective_from`/`effective_to`, `FOR UPDATE` lock, rejecting non-finite Decimals | M1 | Survey (spec_miner #1, FR-03) |
| 2 | Closed-by-Default Membership Gating | Member registration rejected unless `MEMBERSHIP_OPEN` config is explicitly true | M1 | Survey (spec_miner #2) |
| 3 | Monetary Precision Enforcement | Fixed-point `Decimal` arithmetic (`NUMERIC(15,2)`) across all computations, schemas, and API contracts | M1 | Survey (spec_miner #3) |
| 4 | Database Immutability Triggers | PostgreSQL triggers preventing `UPDATE`, `DELETE`, `TRUNCATE` on `audit_log`, `shares`, and ledger tables | M1 | Survey (spec_miner #4, FR-07) |
| 5 | Migration Rollback Verification | Alembic migrations cleanly upgrading and downgrading without orphan objects or premature schema drops | M1 | Survey (spec_miner #5, FR-05) |
| 6 | Least-Privilege Database Roles | Separate `coop_owner`, `coop_app`, `coop_readonly` database roles | M1 | Survey (spec_miner #6) |
| 7 | Disposable Database Testing Harness | Automated PostgreSQL integration test harness executing in disposable containers | M1 | Survey (spec_miner #7, FR-08) |
| 8 | Expanded RBAC Roles & Constraints | Expand `UserRole` enum & check constraints to support `ADMIN`, `OFFICER`, `CASHIER`, `AUDITOR`, `MEMBER` | M1 | Survey (explorer_backend #5) |
| 9 | Chart of Accounts (COA) Model & Mapping | Role-based accounts: Bank, Member Refundable Control, Operating Income, Rental Income, Expense, Project Asset, Transfer | M2 | Survey (spec_miner #8, ADR-0001) |
| 10 | Balanced Journal Posting Engine | Double-entry journal posting enforcing `sum(debits) == sum(credits)` via application & DB triggers | M2 | Survey (spec_miner #9, R2) |
| 11 | Journal Line Dimension Tagging | Lines carry dimensions: `account_id`, `fund_id`, `member_id`, `project_id`, `bank_account_id` | M2 | Survey (spec_miner #10) |
| 12 | Symmetrical Reversal Engine | Corrections execute via linked reversal entries (`reversal_of_entry_id`); no re-reversals | M2 | Survey (spec_miner #11) |
| 13 | Posting Idempotency & Hash Guard | `idempotency_key` and payload hash prevent duplicate submissions and race conditions | M2 | Survey (spec_miner #12) |
| 14 | Derived Projection Reconciliation | Reconciliation service comparing cached balances/spent totals against ledger sums | M2 | Survey (spec_miner #13) |
| 15 | Decoupled Financial Settlement Aggregate | Separate aggregate for member exit payout approvals and tracking (FR-09) | M2 | Survey (spec_miner #17, FR-09) |
| 16 | Policy Quarantine Checkpoints | Explicit human-approval gates for exit settlements, opening balances, and unapproved distributions | M2 | Survey (spec_miner #8, UBR-1 to 18) |
| 17 | Member Registration & KYC | Profile creation with unique `member_number`, status lifecycle, and contact information | M3 | Survey (spec_miner #14) |
| 18 | Immutable Share Registry | Tracks shareholdings: baseline 12 shares @ ETB 5,000 = ETB 60,000 per member | M3 | Survey (spec_miner #15) |
| 19 | One-Way Member Exit Lifecycle | Enforces `ACTIVE` -> `EXITED` transition, appends zero-share snapshot, preserves permanent history | M3 | Survey (spec_miner #16) |
| 20 | Recurring Contribution Tracking | Split deposit: ETB 300 member/project equity + ETB 50 operating fund in `RECORDED` status | M3 | Survey (spec_miner #18) |
| 21 | Two-Stage Deposit Verification | Verification workflow requiring unique bank deposit reference and verifying officer ID | M3 | Survey (spec_miner #19) |
| 22 | Suspense Account for Unidentified Inflows | Parks unreferenced bank deposits until positive member identification | M3 | Survey (spec_miner #20) |
| 23 | Commercial Property & Rental Operations | Manages units, leases, tenant records, rent collection credited strictly to union funds (zero member dividends) | M3 | Survey (spec_miner #21, UBR-3) |
| 24 | Capital Project & Mall Accounting | Multi-phase construction project budget tracking, allocations, and expenditures against funds | M3 | Survey (spec_miner #22) |
| 25 | Purpose-Restricted Interfund Transfers | Controlled capital transfers between restricted funds (e.g. Operating/Rental Surplus -> Mall Project) | M3 | Survey (spec_miner #23) |
| 26 | Expense Vouchers & Maker-Checker Approvals | Categorized expenses with maker-checker workflow (`DRAFT` -> `SUBMITTED` -> `APPROVED` -> `DISBURSED`, no self-approval) | M3 | Survey (spec_miner #24) |
| 27 | Frontend App Shell & Role-Based Navigation | Responsive layout with Sidebar, Header, dynamic menus tailored to user role (Admin, Officer/Cashier, Auditor, Member) | M4 | Survey (spec_miner #25, explorer_frontend) |
| 28 | Real-Time Financial Dashboards | Visual metrics for active members, fund cards, income vs expense, and recent transactions | M4 | Survey (spec_miner #26) |
| 29 | Member Management & Registry Interface | Searchable, paginated member table, KYC details, share history, admission modal, exit dialog | M4 | Survey (spec_miner #27) |
| 30 | Batch Contribution Entry & Receipting | Contribution grid with 300/50 defaults and printable receipt preview/export | M4 | Survey (spec_miner #28) |
| 31 | Bank Statement Reconciliation Workspace | Workspace matching imported bank transactions to ERP records; suspense view for unreferenced items | M4 | Survey (spec_miner #29) |
| 32 | Project Budget & Rental Unit UI | Visual project progress bars, rental unit occupancy management, rent recording forms | M4 | Survey (spec_miner #30) |
| 33 | Authoritative Financial Reports UI | Trial Balance, Income & Expense, Member Statements, and Fund Summaries with date filters | M4 | Survey (spec_miner #31) |
| 34 | Ethiopian Calendar & Locale Formatting | Localized Ethiopian date display alongside UTC timestamps; ETB currency formatting | M4 | Survey (spec_miner #32) |
| 35 | Strict RBAC Enforcement Across API & UI | Authorization checks on all endpoints and actions; session/token management | M5 | Survey (spec_miner #33) |
| 36 | Admin Self-Protection & Last-Admin Guard | Prevents admin from self-demoting, self-deactivating, or removing the last active administrator | M5 | Survey (spec_miner #34) |
| 37 | Transactional Append-Only Audit Trail | Records user, timestamp, action, entity, IP, and diffs with recursive secret redaction | M5 | Survey (spec_miner #35, #36) |
| 38 | Production Readiness, Docker & Runbooks | Startup configuration validation, multi-container Docker Compose, health checks, backup/restore runbooks | M5 | Survey (spec_miner #37, #38) |
| 39 | E2E Requirement-Driven Opaque Test Suite | Independent 4-tier opaque-box test suite (Tiers 1-4, >=11N + max(5,N/2) test cases) | M6 (Track) | Dual Track Requirement |
| 40 | Adversarial Coverage Hardening (Tier 5) | White-box stress-testing, edge case generators, and forensic audit verification | M6 | Project Pattern Phase 2 |

---

## Milestones

| # | Name | Scope | Dependencies | Status |
|---|------|-------|-------------|--------|
| **E2E** | **E2E Testing Track** | Independent opaque-box test suite (Tiers 1-4), test runner, and `TEST_READY.md` | None | **DONE** (`TEST_READY.md` published, 4-tier suite created) |
| **M1** | **Foundation Stabilization & RBAC** | Fix silent fallbacks, config bootstrap, Decimal scale-2 validation, migration rollbacks, `TRUNCATE` triggers, expand RBAC roles | None | **DONE** (Migration `20261025_0001`, 168 tests passed, 64 tier2 passed, Gate PASS) |
| **M2** | **Double-Entry Ledger Engine** | Chart of Accounts, JournalEntry & lines (`sum(debits)==sum(credits)`), reversals, idempotency, policy quarantine | M1 | **DONE** (Migration `20261026_0001`, 193 backend tests passed, 25 ledger/settlement passed, 64 tier2 passed, Gate PASS) |
| **M3** | **Cooperative Operational Workflows** | Contributions (300/50), bank reconciliation & suspense, capital projects, property rentals, maker-checker expenses | M2 | **DONE** (Migration `20261027_0001`, 12 models, 7 services, 142 tests passed, 5/5 adversarial gate PASS, CLEAN audit) |
| **M4** | **Complete Frontend Experience** | Vite/React/TypeScript UI, zero mocks, real API bindings, role-based nav, Ethiopian calendar, receipts, reports | M1, M2, M3 | **DONE** (15 pages, 14 API services, 0 mocks, npm build exit 0, 99 E2E tests pass, Gate PASS, CLEAN audit) |
| **M5** | **Security, Audit, Docker & Runbooks** | RBAC verification, audit trail, production config validation, Docker Compose, health checks, backup runbooks | M1, M2, M3, M4 | **DONE** (RBAC enforcement, audit trail redaction, config validation, Docker Compose & health checks, backup/restore runbooks, Gate PASS) |
| **M6** | **Final Verification & Hardening** | Phase 1: 100% Pass on E2E Test Suite (Tiers 1-4). Phase 2: Tier 5 Adversarial Coverage Hardening & Forensic Audit | M5, E2E Track | **DONE** (100% E2E test suite passed, Tier 5 adversarial hardening complete, CLEAN victory audit) |

---

## Interface Contracts

### 1. Ledger Service ↔ Cooperative Domain Services
```python
# Signature for posting a balanced financial journal entry
async def post_journal_entry(
    db: AsyncSession,
    entry_date: date,
    reference_type: str,          # e.g., "CONTRIBUTION", "EXPENSE", "RENTAL", "TRANSFER"
    reference_id: UUID,
    description: str,
    lines: list[JournalLineInput],# Account, Fund, Member, Project, BankAccount, Debit, Credit
    idempotency_key: str,
    created_by: UUID,
) -> JournalEntryResponse:
    """
    Validates:
    - len(lines) >= 2
    - sum(line.debit for line in lines) == sum(line.credit for line in lines)
    - each line has (debit > 0 and credit == 0) or (credit > 0 and debit == 0)
    - idempotency_key prevents duplicate postings
    """
    ...

# Signature for symmetrical reversal
async def reverse_journal_entry(
    db: AsyncSession,
    original_entry_id: UUID,
    reason: str,
    reversed_by: UUID,
) -> JournalEntryResponse:
    """
    Creates an inverted duplicate linked via reversal_of_entry_id.
    Prevents reversing an already reversed entry or reversing a reversal.
    """
    ...
```

### 2. Contribution Service ↔ Ledger Service
```python
# Contribution split: 300 member equity, 50 operating fund
async def record_contribution(
    db: AsyncSession,
    member_id: UUID,
    bank_reference: str,
    total_amount: Decimal,       # Must equal member_amount + operating_amount
    member_amount: Decimal,      # Typically 300.00
    operating_amount: Decimal,   # Typically 50.00
    contribution_date: date,
    created_by: UUID,
    idempotency_key: str,
) -> ContributionResponse:
    ...
```

### 3. Expense Service (Maker-Checker) ↔ Ledger Service
```python
# Multi-stage maker-checker workflow:
# Status: DRAFT -> SUBMITTED -> APPROVED -> DISBURSED
async def approve_expense(
    db: AsyncSession,
    expense_id: UUID,
    approved_by: UUID,           # MUST NOT be equal to created_by (no self-approval)
) -> ExpenseResponse:
    ...

async def disburse_expense(
    db: AsyncSession,
    expense_id: UUID,
    disbursed_by: UUID,
    idempotency_key: str,
) -> ExpenseResponse:            # Posts balanced JournalEntry upon disbursement
    ...
```

### 4. Bank Reconciliation Service
```python
async def reconcile_bank_statement_line(
    db: AsyncSession,
    statement_line_id: UUID,
    matched_entity_type: str | None, # "CONTRIBUTION", "RENTAL", or None (parks in SUSPENSE)
    matched_entity_id: UUID | None,
    verified_by: UUID,
) -> ReconciliationResult:
    ...
```

### 5. Frontend API Client ↔ Backend API Contract
- Base URL: `/api/v1`
- Auth: Bearer JWT in `Authorization: Bearer <token>` header
- Dates: ISO 8601 strings (`YYYY-MM-DD` or `YYYY-MM-DDTHH:MM:SSZ`), formatted to Ethiopian Calendar via `@/utils/ethiopianDate`
- Currency: Formatted via `@/utils/currency` as `ETB {amount:.2f}` with fixed 2-decimal precision
- Error format: `{ "detail": str | list[dict] }` mapped to toast/inline alerts
