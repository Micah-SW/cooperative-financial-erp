> **Historical document** — This snapshot may contain superseded policies, credentials for test fixtures or obsolete commands. Use the [current guides](../../README.md) for deployment and operation.

# E2E Test Suite Infrastructure & Architecture Specification

**Project**: Ethiopian Women's Cooperative ERP (~150 members, ETB currency)
**Document**: TEST_INFRA.md
**Author**: test_writer_e2e_1 (Specialist / QA)
**Status**: APPROVED & PUBLISHED
**Integrity Mode**: Development / Production Readiness

---

## 1. Executive Summary & Testing Mission

This document defines the architecture, runner, methodology, and interface contracts for the independent, opaque-box, requirement-driven End-to-End (E2E) test suite of the Ethiopian Women's Cooperative ERP.

The test suite provides authoritative verification of Requirements **R1 through R5** as specified in `ORIGINAL_REQUEST.md` and the 38 cataloged features in `PROJECT.md § Feature Inventory`. It operates under strict **opaque-box principles**:
1. **Zero Internal Imports**: Tests interact exclusively via standard HTTP REST endpoints (`/api/v1/*`) and CLI interfaces as an external client would. No internal service helper functions or database model mutations are invoked.
2. **Authoritative Specification Derivation**: Expected outputs are derived strictly from business requirements, Ethiopian cooperative bylaws, and double-entry accounting invariants.
3. **Strict Monetary Verification**: Fixed-point `Decimal` arithmetic with scale 2 (`NUMERIC(15,2)`, `ROUND_HALF_UP`); rejection of floating-point representations, `NaN`, and `Infinity`.
4. **Four-Tier Hierarchy**: Progressive coverage structured from isolated feature smoke tests up to full 150-member operational simulations.

---

## 2. Test Architecture & Design Tenets

```
+-------------------------------------------------------------------------------+
|                             E2E Test Suite Harness                            |
|                       (backend/tests/e2e/conftest.py)                         |
+-------------------------------------------------------------------------------+
       |                                                 |
       v (Mode A: ASGI In-Process)                       v (Mode B: Live HTTP)
+-------------------------------+               +-------------------------------+
|   httpx.AsyncClient           |               |   httpx.AsyncClient           |
|   (transport=ASGITransport)   |               |   (base_url=TEST_API_URL)     |
|   app = FastAPI(coop_erp)     |               |   e.g. http://127.0.0.1:8000  |
+-------------------------------+               +-------------------------------+
       |                                                 |
       v                                                 v
+-------------------------------------------------------------------------------+
|                                REST API v1                                    |
|   /auth  /config  /users  /members  /contributions  /funds  /expenses  ...     |
+-------------------------------------------------------------------------------+
       |
       v
+-------------------------------------------------------------------------------+
|                         PostgreSQL / SQLite Isolated DB                       |
|   Schema: coop (users, system_config, audit_logs, members, shares, ledger...) |
+-------------------------------------------------------------------------------+
```

### 2.1 Dual-Mode Client Execution
The E2E test client (`client` fixture) supports two execution modes:
- **Mode A (In-Process ASGI Transport)**: Default mode when `TEST_API_URL` environment variable is unset. `httpx.AsyncClient` connects directly to the FastAPI `app` via `ASGITransport`. This eliminates network port conflicts, provides nanosecond connection setup, and binds seamlessly to disposable in-memory or containerized databases.
- **Mode B (Live HTTP Server)**: Activated by setting `TEST_API_URL=http://localhost:8000`. Tests issue real TCP HTTP calls against a live production or staging server. This enables black-box validation of Docker containers, reverse proxies (Nginx), TLS terminations, and deployment runbooks.

### 2.2 Role-Based Authentication Fixtures
Authentication tokens are acquired strictly via opaque HTTP requests to `POST /api/v1/auth/login`. The test harness supplies role-specific authorization headers:
- `admin_headers`: JWT token for `UserRole.ADMIN`
- `treasurer_headers` / `officer_headers`: JWT token for `UserRole.TREASURER` / `UserRole.OFFICER`
- `cashier_headers`: JWT token for `UserRole.CASHIER`
- `auditor_headers`: JWT token for `UserRole.AUDITOR`
- `viewer_headers` / `member_headers`: JWT token for `UserRole.VIEWER` / `UserRole.MEMBER`

### 2.3 Database Isolation & Determinism
Every test run operates in complete isolation:
- Database schema (`coop`) is provisioned cleanly before test suites execute.
- Foundational configuration settings (`MEMBERSHIP_OPEN=true`, `SHARE_VALUE=5000.00`, `SHARES_PER_MEMBER=12`, `MEMBER_CONTRIBUTION_AMOUNT=300.00`, `OPERATING_CONTRIBUTION_AMOUNT=50.00`) are verified or bootstrapped via API/fixture.
- Tests generate unique identifiers (UUIDs, prefixed member codes, timestamps) to eliminate inter-test state pollution and ordering dependencies.

---

## 3. The 4-Tier Test Suite Hierarchy

The E2E test suite is organized into four complementary tiers, ensuring complete multi-dimensional coverage:

| Tier | Name | Target File | Scope & Objective | Test Count Target |
|:---:|---|---|---|:---:|
| **Tier 1** | **Feature Coverage** | `test_tier1_features.py` | Happy-path isolated verification for all 38 features across auth, config, members, shares, ledger, contributions, bank, projects, rentals, expenses, reports, RBAC, and audit logs. | ~120 tests |
| **Tier 2** | **Boundary & Corner Cases** | `test_tier2_boundaries.py` | Adversarial boundary testing: scale-2 Decimal precision, non-finite rejection, numeric overflow, negative values, duplicate bank refs, unbalanced journals, illegal state transitions, immutability guards, calendar boundaries. | ~200 tests |
| **Tier 3** | **Cross-Feature Combinations** | `test_tier3_cross_features.py` | Multi-step end-to-end flows spanning multiple modules: contribution -> double-entry ledger -> member statement -> trial balance -> audit trail; rental income -> interfund transfer -> mall expense -> maker-checker; exit -> share extinguishing -> settlement decoupling. | ~70 tests |
| **Tier 4** | **Real-World Scenarios** | `test_tier4_real_world.py` | Realistic operational workflows for ~150 Ethiopian women members: batch admission, 12-share capital baseline (9,000,000 ETB), multi-month contribution cycles (140 prompt, 10 arrears), 100+ bank statement batch reconciliation, multi-phase mall construction tracking. | ~60 tests |
| **Total** | | | **Complete 4-Tier Test Suite** | **450+ tests** |

*(Satisfies formula `>= 11N + max(5, N/2)` where `N = 38` features, yielding `418 + 19 = 437` required tests).*

---

## 4. Test Tier Details & Verification Scenarios

### Tier 1: Feature Coverage (`test_tier1_features.py`)
1. **Authentication & Session**: Login, token acquisition, `/auth/me` identity verification, password change.
2. **System Configuration**: Effective-dated settings retrieval, historical timelines, updating config with effective dates.
3. **User Management & RBAC**: Admin creating users across all roles; last-admin protection preventing self-deactivation.
4. **Member Registration & KYC**: Profile creation with unique `member_number`, contact details, joining date.
5. **Share Capital Baseline**: Automatic allocation of 12 shares @ ETB 5,000 = ETB 60,000 valuation upon registration.
6. **Member Profile Management**: Updating mutable fields; immutable `member_number` protection.
7. **One-Way Member Exit**: Transitioning `ACTIVE` -> `EXITED`, extinguishing shares (0 shares @ ETB 0.00).
8. **Member Statement**: Viewing complete historical contributions and net financial balance.
9. **Balanced Double-Entry Journal**: Posting journal entries with `sum(debits) == sum(credits)`.
10. **Dimension Tagging**: Lines tagged with `fund_id`, `member_id`, `project_id`, `bank_account_id`.
11. **Symmetrical Reversal**: Reversing journal entries with linked `reversal_of_entry_id`.
12. **Idempotency Guard**: Preventing duplicate journal postings via `idempotency_key`.
13. **Recurring Contributions**: Recording split deposits: ETB 300 member equity + ETB 50 operating fund.
14. **Two-Stage Deposit Verification**: Transitioning contributions from `RECORDED` to `VERIFIED`.
15. **Bank Reconciliation & Suspense**: Parking unreferenced deposits in suspense account; subsequent clearing.
16. **Restricted Funds & Projects**: Fund creation, purpose-restricted transfers (Operating Surplus -> Mall Project).
17. **Commercial Property & Rentals**: Rental unit management; rent income credited strictly to union funds (0 member dividends).
18. **Maker-Checker Expenses**: Maker drafts voucher -> Checker approves (`created_by != approved_by`) -> Cashier disburses -> Ledger debit posted.
19. **Authoritative Financial Reports**: Trial Balance (`debits == credits`), Income Statement, Member Compliance, Fund Summary.
20. **Append-Only Audit Trail**: Read-only query of immutable mutation logs capturing user, timestamp, action, and diff.

### Tier 2: Boundary & Corner Cases (`test_tier2_boundaries.py`)
1. **Monetary Precision & Scale**: Rejecting fractional cents (scale > 2) or enforcing strict `ROUND_HALF_UP`.
2. **Non-Finite Decimal Rejection**: Rejecting `"NaN"`, `"Infinity"`, `"-Infinity"`, and Python float types.
3. **Extreme Values & Overflows**: Boundary testing `NUMERIC(15,2)` limit (`999,999,999,999.99`); rejecting overflow.
4. **Negative & Zero Amount Invariants**: Rejecting negative contributions, negative expense amounts, zero share counts.
5. **Double-Entry Imbalance Guards**: Rejecting unbalanced journal entries (`sum(debits) != sum(credits)`) with HTTP 422.
6. **Duplicate Reference Constraints**: Rejecting duplicate bank references, duplicate member numbers, duplicate usernames with HTTP 409.
7. **State Machine Violations**: Rejecting double exit, contributions to exited members, maker self-approval, disbursing unapproved vouchers, re-reversing reversals, registering when membership closed.
8. **Immutability Invariants**: Rejecting `PUT`/`PATCH`/`DELETE` on `/audit-logs` and posted transactions.
9. **RBAC Authorization Matrix**: Rejecting unauthorized actions across Viewer, Cashier, Treasurer, and Admin roles.
10. **Date & Calendar Boundaries**: Handling leap years (Feb 29), month boundaries, and Ethiopian calendar transformations.

### Tier 3: Cross-Feature Combinations (`test_tier3_cross_features.py`)
1. **Full Member Contribution Accounting Flow**:
   - Register member -> 12 shares allocated.
   - Record monthly contribution (ETB 300 + ETB 50).
   - Verify deposit -> trigger double-entry ledger postings (Debit Bank 350, Credit Member Equity 300, Credit Operating 50).
   - Verify member statement reflects exact ETB 300 net balance.
   - Verify Trial Balance preserves debit/credit equality.
   - Verify audit trail contains complete traceable mutation history.
2. **Commercial Rental to Capital Project Pipeline**:
   - Collect ETB 50,000 commercial rental income into Rental Fund.
   - Execute restricted interfund transfer of ETB 40,000 to Mall Project Fund.
   - Create maker-checker construction expense voucher for ETB 25,000.
   - Checker approves; Cashier disburses.
   - Verify Mall Project budget spent increases by ETB 25,000; fund balance updates; Trial Balance reconciles.
3. **Member Exit & Decoupled Settlement Flow**:
   - Active member with shares and contributions undergoes authorized exit.
   - Status updates to `EXITED`; share snapshot extinguished (0 shares @ ETB 0.00).
   - Member statement preserves historical records; financial settlement aggregate remains decoupled for human assembly approval.
   - Subsequent contribution attempts are rejected.
4. **Suspense Account Inflow & Member Resolution**:
   - Unidentified bank deposit parked in Suspense Account.
   - Member identified via deposit slip; deposit reassigned to member.
   - Suspense cleared to zero; member statement updated.
5. **Symmetrical Reversal & Balance Restoration**:
   - Erroneous contribution posted and verified.
   - Symmetrical reversal executed; trial balance restored to original equilibrium; re-reversal blocked.

### Tier 4: Real-World Operational Scenarios (`test_tier4_real_world.py`)
1. **~150 Member Cooperative Scale Simulation**:
   - Registering 150 unique Ethiopian women members with realistic names and KYC details.
   - Verifying 150 members hold exactly 1,800 shares (150 * 12) valued at ETB 9,000,000.
   - Paginated browsing and aggregate statistics across the full registry.
2. **Three-Month Cooperative Contribution Cycle**:
   - Simulating 3 consecutive monthly cycles (Meskerem, Tikimt, Hidar).
   - 140 members contribute on time (ETB 350/mo = ETB 49,000/mo; ETB 147,000 total).
   - 10 members in arrears; compliance report identifies arrears without inventing unapproved penalty formulas.
   - Mathematical reconciliation of aggregate ledger balances.
3. **Bank Statement Batch Reconciliation**:
   - Batch import of 100+ bank transactions.
   - 90 exact reference matches automatically verified.
   - 5 duplicate references rejected.
   - 10 unreferenced deposits routed to suspense account.
4. **Multi-Phase Mall Construction Project**:
   - Multi-phase budget tracking (Foundation, Structural Framing, Interior, Fitout).
   - Phase-by-phase contractor expense disbursements with maker-checker approvals.
   - Budget variance tracking and cost reconciliation.
5. **Commercial Property Portfolio Management**:
   - 10 commercial rental units (shops, cafeteria, offices).
   - Monthly lease billing and rent collection.
   - Strict union fund crediting with zero member dividend leak (UBR-3).

---

## 5. Test Runner & Execution Guide

### 5.1 Python Test Runner (`run_e2e_tests.py`)
A dedicated CLI test runner is located at `backend/tests/e2e/run_e2e_tests.py`.

```powershell
# Run the complete 4-tier E2E test suite
python backend/tests/e2e/run_e2e_tests.py --all

# Run specific tiers
python backend/tests/e2e/run_e2e_tests.py --tier 1
python backend/tests/e2e/run_e2e_tests.py --tier 2
python backend/tests/e2e/run_e2e_tests.py --tier 3
python backend/tests/e2e/run_e2e_tests.py --tier 4

# Run against a specific milestone during progressive development
python backend/tests/e2e/run_e2e_tests.py --milestone m1
python backend/tests/e2e/run_e2e_tests.py --milestone m2
python backend/tests/e2e/run_e2e_tests.py --milestone m3

# Run against a live running server (opaque black-box mode)
python backend/tests/e2e/run_e2e_tests.py --all --target-url http://localhost:8000
```

### 5.2 Direct Pytest Execution
```powershell
cd backend

# Execute all E2E tests
.\.venv\Scripts\python.exe -m pytest tests/e2e/ -v

# Execute by tier marker
.\.venv\Scripts\python.exe -m pytest tests/e2e/ -m tier1 -v
.\.venv\Scripts\python.exe -m pytest tests/e2e/ -m tier2 -v
.\.venv\Scripts\python.exe -m pytest tests/e2e/ -m tier3 -v
.\.venv\Scripts\python.exe -m pytest tests/e2e/ -m tier4 -v

# Execute by milestone marker
.\.venv\Scripts\python.exe -m pytest tests/e2e/ -m m1 -v
```

---

## 6. Progressive Testability & Milestone Integration

To satisfy **Progressive Testability** while providing an authoritative target for Milestone 6:
1. Every test is tagged with both a **Tier marker** (`tier1`, `tier2`, `tier3`, `tier4`) and a **Milestone marker** (`m1`, `m2`, `m3`, `m4`, `m5`).
2. Milestone M1 tests verify foundational features: authentication, configuration, user management, member admission, share baseline, scale-2 Decimal precision, and RBAC security.
3. Milestones M2-M5 tests define the contract-compliant expectations for the double-entry ledger, operational workflows, and reports.
4. At Milestone 6 (Final Verification), the complete suite executes with a 100% pass mandate across all 4 tiers.
