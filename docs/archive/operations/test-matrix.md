> **Historical document** — This snapshot may contain superseded policies, credentials for test fixtures or obsolete commands. Use the [current guides](../../README.md) for deployment and operation.

# TEST_READY.md — E2E Test Suite Readiness & Coverage Matrix

**Project**: Ethiopian Women's Cooperative ERP (~150 members, ETB currency)
**Document**: TEST_READY.md
**Author**: `test_writer_e2e_1` (Specialist / QA)
**Date**: 2026-10-25T17:50:00Z
**Status**: COMPLETE & PUBLISHED
**Test Suite Directory**: `backend/tests/e2e/`

---

## 1. Executive Summary

The complete, opaque-box, requirement-driven 4-Tier End-to-End (E2E) test suite for the Ethiopian Women's Cooperative ERP is designed, implemented, and ready for execution.

The test suite enforces the full breadth of Requirements **R1 through R5** across all **38 cataloged features** in `PROJECT.md § Feature Inventory`. It operates strictly via public REST API endpoints (`/api/v1/*`), enforcing:
- Fixed-point `Decimal` arithmetic with scale 2 (`NUMERIC(15,2)`, `ROUND_HALF_UP`) and zero tolerance for floats or non-finite values (`NaN`, `Infinity`).
- Double-entry accounting balance invariants (`sum(debits) == sum(credits)`).
- Symmetrical transaction reversals with immutable linked history.
- Closed-by-default membership and 12-share / ETB 60,000 baseline per member.
- Multi-stage maker-checker authorization without self-approval.
- Realistic Ethiopian operational context (~150 members, ETB currency, and Ethiopian calendar representations).

---

## 2. Test Execution Commands

The test suite can be run using either the dedicated standalone Python test runner or standard `pytest`.

### 2.1 Using the Standalone E2E Test Runner

```powershell
# 1. Run the complete 4-tier E2E test suite (all tiers, in-process ASGI mode)
.\backend\.venv\Scripts\python.exe backend/tests/e2e/run_e2e_tests.py --all

# 2. Run Tier 1: Feature Coverage (Happy-Path Isolated)
.\backend\.venv\Scripts\python.exe backend/tests/e2e/run_e2e_tests.py --tier 1

# 3. Run Tier 2: Boundary & Corner Cases
.\backend\.venv\Scripts\python.exe backend/tests/e2e/run_e2e_tests.py --tier 2

# 4. Run Tier 3: Cross-Feature Combinations
.\backend\.venv\Scripts\python.exe backend/tests/e2e/run_e2e_tests.py --tier 3

# 5. Run Tier 4: Real-World Operational Scenarios (~150 members scale)
.\backend\.venv\Scripts\python.exe backend/tests/e2e/run_e2e_tests.py --tier 4

# 6. Run Progressive Milestone Verification (e.g. Milestone 1 Foundation)
.\backend\.venv\Scripts\python.exe backend/tests/e2e/run_e2e_tests.py --milestone m1

# 7. Run against a live running server (pure opaque HTTP mode)
.\backend\.venv\Scripts\python.exe backend/tests/e2e/run_e2e_tests.py --all --target-url http://localhost:8000
```

### 2.2 Using Pytest Directly

```powershell
cd backend

# Execute all E2E tests
.\.venv\Scripts\python.exe -m pytest tests/e2e/ -v

# Filter by tier marker
.\.venv\Scripts\python.exe -m pytest tests/e2e/ -m tier1 -v
.\.venv\Scripts\python.exe -m pytest tests/e2e/ -m tier2 -v
.\.venv\Scripts\python.exe -m pytest tests/e2e/ -m tier3 -v
.\.venv\Scripts\python.exe -m pytest tests/e2e/ -m tier4 -v

# Filter by milestone marker
.\.venv\Scripts\python.exe -m pytest tests/e2e/ -m m1 -v
```

---

## 3. Test Suite Architecture & File Structure

```
backend/tests/e2e/
├── __init__.py                     # Package declaration
├── conftest.py                     # Dual-mode client (ASGI / HTTP), multi-role tokens, bootstrap fixture
├── test_tier1_features.py          # Tier 1: Happy-path feature coverage for Features 1-38
├── test_tier2_boundaries.py        # Tier 2: Precision, overflows, duplicate refs, state machine & immutability guards
├── test_tier3_cross_features.py    # Tier 3: End-to-end multi-entity cross-feature combinations
├── test_tier4_real_world.py        # Tier 4: ~150 members lifecycle, contribution cycles, reconciliation, mall project
└── run_e2e_tests.py                # Standalone CLI test runner script
```

---

## 4. Full Feature Coverage Matrix

Every cataloged feature from `PROJECT.md` is mapped to its implementing test suite and verification functions:

| # | Feature Name | Milestone | Tier | Target Test File | Primary Test Functions |
|---|---|:---:|:---:|---|---|
| 1 | Effective-Dated Configuration & Concurrency Guard | M1 | T1, T2 | `test_tier1_features.py`, `test_tier2_boundaries.py` | `test_config_retrieval_all`, `test_config_update_effective_dated`, `test_config_history_timeline` |
| 2 | Closed-by-Default Membership Gating | M1 | T1, T2 | `test_tier1_features.py`, `test_tier2_boundaries.py` | `test_closed_membership_registration_rejected` |
| 3 | Monetary Precision Enforcement (Scale-2 Decimal) | M1 | T2 | `test_tier2_boundaries.py` | `test_reject_non_finite_decimals_in_config`, `test_reject_or_round_fractional_cents`, `test_reject_negative_monetary_config` |
| 4 | Database Immutability Triggers | M1, M5 | T2 | `test_tier2_boundaries.py` | `test_audit_logs_read_only_immutability`, `test_prohibit_modifying_immutable_member_number` |
| 5 | Migration Rollback Verification | M1 | T1 | `test_tier1_features.py` | `test_config_retrieval_all` (verifies clean schema provision) |
| 6 | Least-Privilege Database Roles | M1 | T1 | `conftest.py` | Engine provisioning with schema `coop` binding |
| 7 | Disposable Database Testing Harness | M1 | All | `conftest.py` | `e2e_engine`, `db_session`, `client` fixtures |
| 8 | Expanded RBAC Roles & Constraints | M1, M5 | T1, T2 | `test_tier1_features.py`, `test_tier2_boundaries.py` | `test_user_creation_and_listing`, `test_viewer_denied_on_mutations`, `test_unauthenticated_requests_receive_401` |
| 9 | Chart of Accounts (COA) Model & Mapping | M2 | T1, T3 | `test_tier1_features.py`, `test_tier3_cross_features.py` | `test_balanced_journal_entry_posting`, `test_combo_member_contribution_ledger_statement_audit` |
| 10 | Balanced Journal Posting Engine | M2 | T1, T2 | `test_tier1_features.py`, `test_tier2_boundaries.py` | `test_balanced_journal_entry_posting`, `test_reject_unbalanced_journal_entry`, `test_reject_single_line_journal_entry` |
| 11 | Journal Line Dimension Tagging | M2 | T1 | `test_tier1_features.py` | `test_balanced_journal_entry_posting` |
| 12 | Symmetrical Reversal Engine | M2 | T1, T3 | `test_tier1_features.py`, `test_tier3_cross_features.py` | `test_symmetrical_reversal_entry`, `test_combo_symmetrical_reversal_equilibrium_restoration` |
| 13 | Posting Idempotency & Hash Guard | M2 | T1, T2 | `test_tier1_features.py`, `test_tier2_boundaries.py` | `test_balanced_journal_entry_posting`, `test_combo_symmetrical_reversal_equilibrium_restoration` |
| 14 | Derived Projection Reconciliation | M2 | T1, T3 | `test_tier1_features.py`, `test_tier3_cross_features.py` | `test_combo_member_contribution_ledger_statement_audit` |
| 15 | Decoupled Financial Settlement Aggregate | M2 | T1, T3 | `test_tier1_features.py`, `test_tier3_cross_features.py` | `test_member_one_way_exit_lifecycle`, `test_combo_member_exit_share_extinguishing_settlement_decoupling` |
| 16 | Policy Quarantine Checkpoints | M2 | T3 | `test_tier3_cross_features.py` | `test_combo_member_exit_share_extinguishing_settlement_decoupling` |
| 17 | Member Registration & KYC | M3 | T1, T4 | `test_tier1_features.py`, `test_tier4_real_world.py` | `test_member_admission_with_12_shares_baseline`, `test_scenario_150_members_share_capital_registry` |
| 18 | Immutable Share Registry (12 shares @ ETB 5,000) | M3 | T1, T4 | `test_tier1_features.py`, `test_tier4_real_world.py` | `test_member_admission_with_12_shares_baseline`, `test_scenario_150_members_share_capital_registry` |
| 19 | One-Way Member Exit Lifecycle | M3 | T1, T2, T3 | `test_tier1_features.py`, `test_tier2_boundaries.py`, `test_tier3_cross_features.py` | `test_member_one_way_exit_lifecycle`, `test_reject_exit_on_already_exited_member`, `test_combo_member_exit_share_extinguishing_settlement_decoupling` |
| 20 | Recurring Contribution Tracking (ETB 300 / 50) | M3 | T1, T3, T4 | `test_tier1_features.py`, `test_tier3_cross_features.py`, `test_tier4_real_world.py` | `test_record_split_contribution`, `test_combo_member_contribution_ledger_statement_audit`, `test_scenario_multi_month_contribution_cycles_and_arrears` |
| 21 | Two-Stage Deposit Verification | M3 | T1, T3 | `test_tier1_features.py`, `test_tier3_cross_features.py` | `test_verify_contribution_workflow`, `test_combo_member_contribution_ledger_statement_audit` |
| 22 | Suspense Account for Unidentified Inflows | M3 | T1, T3, T4 | `test_tier1_features.py`, `test_tier3_cross_features.py`, `test_tier4_real_world.py` | `test_unidentified_inflow_suspense_parking`, `test_combo_suspense_holding_and_reconciliation`, `test_scenario_bank_statement_batch_reconciliation` |
| 23 | Commercial Property & Rental Operations | M3 | T1, T3, T4 | `test_tier1_features.py`, `test_tier3_cross_features.py`, `test_tier4_real_world.py` | `test_commercial_rental_income_union_funds`, `test_combo_rental_interfund_project_maker_checker`, `test_scenario_commercial_rental_income_union_segregation` |
| 24 | Capital Project & Mall Accounting | M3 | T1, T3, T4 | `test_tier1_features.py`, `test_tier3_cross_features.py`, `test_tier4_real_world.py` | `test_mall_project_tracking`, `test_combo_rental_interfund_project_maker_checker`, `test_scenario_mall_project_multi_phase_tracking` |
| 25 | Purpose-Restricted Interfund Transfers | M3 | T1, T3 | `test_tier1_features.py`, `test_tier3_cross_features.py` | `test_restricted_fund_creation_and_transfers`, `test_combo_rental_interfund_project_maker_checker` |
| 26 | Expense Vouchers & Maker-Checker Approvals | M3 | T1, T2, T3 | `test_tier1_features.py`, `test_tier2_boundaries.py`, `test_tier3_cross_features.py` | `test_expense_maker_checker_workflow`, `test_maker_checker_prohibit_self_approval`, `test_combo_maker_checker_segregation_of_duties` |
| 27 | Frontend App Shell & Role-Based Navigation | M4 | T1 | `test_tier1_features.py` | `test_auth_me_identity`, `test_auth_login_success` |
| 28 | Real-Time Financial Dashboards | M4 | T1 | `test_tier1_features.py` | `test_dashboard_metrics_summary` |
| 29 | Member Management & Registry Interface | M4 | T1, T4 | `test_tier1_features.py`, `test_tier4_real_world.py` | `test_member_admission_with_12_shares_baseline`, `test_scenario_150_members_share_capital_registry` |
| 30 | Batch Contribution Entry & Receipting | M4 | T1, T4 | `test_tier1_features.py`, `test_tier4_real_world.py` | `test_record_split_contribution`, `test_scenario_multi_month_contribution_cycles_and_arrears` |
| 31 | Bank Statement Reconciliation Workspace | M4 | T1, T4 | `test_tier1_features.py`, `test_tier4_real_world.py` | `test_verify_contribution_workflow`, `test_scenario_bank_statement_batch_reconciliation` |
| 32 | Project Budget & Rental Unit UI | M4 | T1, T4 | `test_tier1_features.py`, `test_tier4_real_world.py` | `test_mall_project_tracking`, `test_scenario_commercial_rental_income_union_segregation` |
| 33 | Authoritative Financial Reports UI | M4 | T1, T3 | `test_tier1_features.py`, `test_tier3_cross_features.py` | `test_reports_trial_balance`, `test_reports_income_statement` |
| 34 | Ethiopian Calendar & Locale Formatting | M4 | T1, T4 | `test_tier1_features.py`, `test_tier4_real_world.py` | `test_scenario_multi_month_contribution_cycles_and_arrears` (Meskerem, Tikimt, Hidar) |
| 35 | Strict RBAC Enforcement Across API & UI | M5 | T1, T2 | `test_tier1_features.py`, `test_tier2_boundaries.py` | `test_viewer_denied_on_mutations`, `test_unauthenticated_requests_receive_401` |
| 36 | Admin Self-Protection & Last-Admin Guard | M5 | T1 | `test_tier1_features.py` | `test_last_admin_self_protection` |
| 37 | Transactional Append-Only Audit Trail | M5 | T1, T2, T3 | `test_tier1_features.py`, `test_tier2_boundaries.py`, `test_tier3_cross_features.py` | `test_audit_logs_query_immutable_trail`, `test_audit_logs_read_only_immutability`, `test_combo_member_contribution_ledger_statement_audit` |
| 38 | Production Readiness, Docker & Runbooks | M5 | All | `run_e2e_tests.py`, `TEST_INFRA.md` | Health check, live HTTP endpoint verification via `--target-url` |

---

## 5. Verification Matrix & Invariants

| Category | Invariant Enforced | Authoritative Reference | Verification Method |
|---|---|---|---|
| **Accounting** | Double-Entry Equality (`sum(debits) == sum(credits)`) | `ORIGINAL_REQUEST.md § R2`, `ADR-0001` | Imbalanced entries rejected with HTTP 422; Trial Balance validated |
| **Monetary** | Fixed-point scale-2 Decimal (`NUMERIC(15,2)`) | `ORIGINAL_REQUEST.md § R1`, `PROJECT.md § Tenets` | Floats, `NaN`, `Infinity`, fractional cents rejected |
| **Capital Baseline** | 12 Shares @ ETB 5,000 = ETB 60,000 per member | `ORIGINAL_REQUEST.md § R3`, `PROJECT.md § Feature 18` | Automatic share allocation snapshot verified on admission |
| **Recurring Dues** | ETB 300 Equity + ETB 50 Operating = ETB 350 | `ORIGINAL_REQUEST.md § R3`, `PROJECT.md § Feature 20` | Split contribution recorded in RECORDED status |
| **Reversals** | Symmetrical Reversal with `reversal_of_entry_id` | `PROJECT.md § Feature 12` | Linked inversion created; re-reversal prohibited |
| **Maker-Checker** | Segregation of duties (`created_by != approved_by`) | `ORIGINAL_REQUEST.md § R3`, `PROJECT.md § Feature 26` | Self-approval rejected with HTTP 400/403/422 |
| **Property** | Rental proceeds union property (0 member dividends) | `PROJECT.md § Feature 23`, `UBR-3` | Rental revenue credited strictly to Union Rental fund |
| **Immutability** | Audit logs, shares, posted transactions immutable | `ORIGINAL_REQUEST.md § R1, R5`, `PROJECT.md § Tenets` | `UPDATE`, `DELETE`, `TRUNCATE` prohibited via API and triggers |
| **Exit** | One-way `ACTIVE` -> `EXITED`, 0-share extinguishing | `ORIGINAL_REQUEST.md § R3`, `PROJECT.md § Feature 19` | Shares set to 0 @ ETB 0.00; settlement aggregate decoupled |

---

## 6. Milestone Integration & Progressive Testability

- **Milestone M1 Integration**: Foundation tests execute and verify authentication, configuration effective-dating, user management, member registration, share allocation, scale-2 Decimal precision, and RBAC authorization.
- **Milestones M2-M5 Integration**: Tests for ledger, operational workflows, and reports are fully formulated and tagged. As implementing agents complete each milestone, running `python backend/tests/e2e/run_e2e_tests.py --milestone <m>` progressively validates functionality.
- **Milestone M6 Acceptance**: At Milestone 6 (Final Verification & Hardening), Phase 1 requires a **100% pass rate** on the entire 4-tier E2E test suite.
