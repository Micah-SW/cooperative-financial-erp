> **Historical document** — This snapshot may contain superseded policies, credentials for test fixtures or obsolete commands. Use the [current guides](../../README.md) for deployment and operation.

# Original User Request

## Initial Request — 2026-10-25T17:08:44Z

Build a complete, cohesive, secure, tested, and production-ready modular monolith ERP for my mother's women's cooperative in Ethiopia (~150 members, ETB currency). Take the actual current repository from its present state to a reliable, verified, end-to-end production system covering membership, share capital, contributions, double-entry financial ledger, bank reconciliation, restricted funds/projects, property rental operations, expenses, reporting, and a polished modern frontend.

Working directory:
Integrity mode: development

## Requirements

### R1. Repository Audit, Baseline Verification & Foundation Stabilization
- Conduct an empirical investigation of the actual codebase at ``, verifying git status, database models, migrations, backend services, API routes, frontend components, configuration, and existing tests.
- Do not assume previous audit reports are accurate or that documentation reflects reality.
- Establish a verified baseline of working vs broken workflows.
- Fix foundational weaknesses: silent financial defaults, monetary precision (strictly fixed-point Decimal arithmetic, no floats), database constraints, foreign keys, migration rollbacks, and append-only immutability for ledgers and audit records.
- Use disposable databases for tests; never destructively overwrite databases containing valuable data.

### R2. Domain & Double-Entry Accounting Engine
- Design and implement a disciplined double-entry ledger with a chart of accounts, strict debit/credit equality invariants (`sum(debits) == sum(credits)`), append-only journal entries, explicit reversal handling, transaction isolation, and idempotency.
- Strictly preserve the boundary between policy and engineering:
  - Do not invent exit payout formulas, waiting periods, penalties, or partial withdrawal rules.
  - Do not silently classify member balances as equity or liabilities without approved policy.
  - Do not invent unapproved opening balances or speculative chart of accounts mappings.
  - Clearly quarantine unresolved policy questions with human-approval gates while building everything that safely operates within established facts.

### R3. Cooperative Financial & Operational Workflows
- **Membership & Shares:** Member profiles, closed-by-default admission, 12 shares / ETB 60,000 baseline per member, immutable share registry, suspension, and approved exit workflows.
- **Contributions & Member Finances:** Regular ETB 300/50 contribution schedules, payment tracking, receipts, member statements, and outstanding obligations.
- **Bank Operations & Reconciliation:** Direct bank deposit logging, verification workflows, unidentified inflows holding accounts, payment reference matching, and duplicate prevention.
- **Restricted Funds & Capital Projects:** Mall/building project budgets, purpose-restricted funds, allocations, expenditure tracking, and project reconciliation.
- **Property & Rental Operations:** Commercial rental income, lease records, maintenance expenses, and approved allocation of rental proceeds.
- **Expenses & Approvals:** Multi-level approval permissions (Maker-Checker), expense vouchers, receipt attachments, and auditable payment disbursements.

### R4. Complete, Responsive Frontend Experience
- Complete the full frontend interface against the real backend APIs—zero mock stubs, zero placeholder pages, and zero unhandled errors.
- Modern responsive layout featuring:
  - Role-based navigation and action authorization.
  - Real-time financial dashboards and balance overviews.
  - Member management and share registry interfaces.
  - Batch contribution entry and receipt printing/export.
  - Bank statement reconciliation workspace.
  - Project budget and rental management interfaces.
  - Authoritative financial reports: Member Statements, Trial Balance, Income & Expense, Fund Summaries.
  - Human-friendly date/calendar formatting suitable for Ethiopian operations, comprehensive form validation, and loading/empty states.

### R5. Security, Testing & Operational Readiness
- Enforce strict Role-Based Access Control (Admin, Officer/Cashier, Auditor, Member) and secure session/token management.
- Append-only audit trail logging user, timestamp, IP, action, and state diff for all mutations.
- Automated test coverage: fast unit tests, comprehensive domain logic tests, and real PostgreSQL integration tests.
- Production readiness: clean Docker configurations, repeatable migration scripts, automated health checks, backup and restore runbooks, and synchronized documentation reflecting the actual code.

## Acceptance Criteria

### Audit & Foundation
- [ ] Baseline audit completed with empirical test runs; all findings verified against actual code.
- [ ] Fixed-point decimal arithmetic enforced across all financial computations, schema fields, and API contracts.
- [ ] Database migrations execute cleanly forward and rollback on PostgreSQL with foreign keys and index constraints intact.

### Financial Integrity & Ledger
- [ ] Every financial posting adheres to double-entry balance: `sum(debits) == sum(credits)`.
- [ ] Posted journal entries are immutable; corrections execute solely via approved reversal entries.
- [ ] Idempotency keys prevent duplicate transaction submissions and bank deposit processing.
- [ ] Policy-dependent logic (exit settlements, dividend distributions) is explicitly isolated behind human-review checkpoints.

### Feature Completeness & Real Workflows
- [ ] Member lifecycle functions end to end: admission, share allocation, contribution recording, and statement generation.
- [ ] Bank reconciliation accurately matches deposits and flags unidentified inflows for review.
- [ ] Project and rental accounting tracks expenditures against approved budgets and restricted funds.
- [ ] Reports (Trial Balance, Income & Expense, Member Statements, Fund Summaries) derive directly from ledger entries with 100% reconciliation.

### Frontend Integration & Usability
- [ ] Frontend builds cleanly with zero TypeScript or packaging errors and binds exclusively to active backend endpoints.
- [ ] Zero placeholder routes, empty mock components, or unhandled promise errors in primary user journeys.
- [ ] Responsive UI with field validation, loading skeletons, human-readable error messages, and search/filter/export capabilities.

### Security, QA & Production Readiness
- [ ] RBAC rejects unauthorized requests across all API routes and UI actions.
- [ ] Audit logs record user ID, timestamp, IP, action, and payload diff for all financial mutations.
- [ ] Automated PostgreSQL integration tests and unit tests achieve high coverage on financial services and pass in local/CI runs.
- [ ] Complete operational runbook covering environment setup, secret management, database backup/recovery, and deployment verification.

## Directive — 2026-10-25T19:12:15Z

USER DIRECTIVE: The user has explicitly requested to stop the operation after completing Milestone 2.

Instructions:
1. Ensure Milestone 2 (Double-Entry Ledger Engine, Chart of Accounts, and Policy Quarantine) is fully implemented, verified with tests, and reviewed by the adversarial gate.
2. Once Milestone 2 is signed off and complete, DO NOT dispatch Milestone 3 or subsequent milestones.
3. Cleanly terminate/halt any running child tasks/workers, synthesize a comprehensive status report covering Milestone 1 and Milestone 2 accomplishments, test results, and repository state, and report back completion.


## Follow-up — 2026-10-27T14:20:46Z

Build and finish the complete, cohesive, secure, tested, and production-ready modular monolith ERP for my mother's women's cooperative in Ethiopia (~150 members, ETB currency).

Working directory:
Integrity mode: development

## Context & Current Verified Baseline
- **Milestone 1 (Foundation Stabilization)** is COMPLETED and verified: silent defaults eliminated, Decimal arithmetic strictly enforced, idempotent CLI bootstrap configured, Alembic downgrade paths functional, expanded RBAC active, and database immutability triggers operational.
- **Milestone 2 (Double-Entry Ledger Engine & Policy Quarantine)** is COMPLETED and verified: `Account`, `JournalEntry`, `JournalLine`, and `MemberSettlement` models created, `20261026_0001_double_entry_ledger.py` migration active, `LedgerService` with balanced postings (`sum(dr) == sum(cr)`), symmetrical reversals, idempotency hashing, and `SettlementService` with policy quarantine gates implemented. 193+ backend unit/ledger tests passing.
- **DIRECTIVE: DO NOT STOP AFTER MILESTONE 2.** Continue execution without stopping through Milestones 3, 4, 5, and 6 until the entire product is complete, verified, and audited.

## Requirements

### R1. Repository Audit, Baseline Verification & Foundation Stabilization (Done)
- Foundation stabilized, Decimal precision verified across models and schemas, database triggers blocking mutations on posted entries.

### R2. Domain & Double-Entry Accounting Engine (Done)
- Double-entry ledger engine operational with chart of accounts, balanced journal postings, symmetrical reversals, idempotency keys, and quarantined policy gates for unresolved business rules.

### R3. Cooperative Financial & Operational Workflows (Milestone 3 — Immediate Focus)
- **Contributions & Member Finances:**
  - Regular contribution recording according to the ETB 300 (member equity) / ETB 50 (operating fund) split.
  - Member financial statements with full historical ledger-backed balances, total contributions, share value, and transaction history.
  - Receipt generation and outstanding obligation tracking.
- **Bank Operations & Reconciliation:**
  - Direct bank deposit logging, verification workflows, and reference matching.
  - Unidentified inflows holding account and manual assignment/reconciliation workflows.
  - Duplicate-payment and duplicate-reference prevention.
- **Restricted Funds & Capital Projects:**
  - Dedicated mall/building capital project budgets, restricted fund accounts, allocations, and expenditures.
  - Project fund movements and real-time reconciliation to the general ledger.
- **Commercial Property & Rental Operations:**
  - Tenant lease records, commercial rental income invoices and payments.
  - Maintenance expense tracking and approved allocation of proceeds.
- **Expenses & Maker-Checker Approvals:**
  - Expense voucher creation, receipt attachment, multi-level approval workflows (`approved_by != created_by`), and auditable payment disbursements.
- **Automatic Ledger Integration:**
  - All verified financial events (contributions, deposits, project spends, rental income, approved expenses) automatically post balanced double-entry journal entries to the ledger.

### R4. Complete, Responsive Frontend Experience (Milestone 4)
- Complete the full modern web interface against live backend APIs with ZERO placeholder stubs or empty mock routes:
  - Role-based navigation and protected routes (Admin, Officer/Cashier, Auditor, Member).
  - Executive financial dashboard with real-time balance overviews (Bank, Operating Fund, Building Project, Rental Revenue).
  - Member management and share registry interfaces.
  - Batch contribution entry with receipt printing/export.
  - Bank statement reconciliation workspace.
  - Commercial property lease and rental payment tracking UI.
  - Capital project budget monitoring and expenditure tracking.
  - Authoritative financial reporting views: Trial Balance, Income & Expense, Fund Balances, Member Statements.
  - Human-friendly Ethiopian calendar/date support, robust form validation, and responsive mobile/desktop layouts.

### R5. Integration Testing, Boundary Verification & E2E Suites (Milestone 5)
- Ensure all 4 tiers of independent E2E tests (`backend/tests/e2e/`) pass:
  - `test_tier1_features.py`: Feature tests (auth, member management, statement retrieval).
  - `test_tier2_boundaries.py`: Policy boundary protection, negative inputs, immutability constraints.
  - `test_tier3_cross_features.py`: Cross-module transaction flows (contributions -> ledger -> bank reconciliation -> statements).
  - `test_tier4_real_world.py`: Real-world Ethiopian cooperative scenarios (~150 members, ETB 60,000 / 12 shares, monthly contributions, commercial mall project allocations).
- Run adversarial stress testing for concurrent postings, double submissions, and unauthorized role escalations.

### R6. Production Deployment, Observability & Final Audit (Milestone 6)
- Production-ready Docker Compose environment for PostgreSQL, backend API, and frontend client.
- Repeatable Alembic migrations with forward and rollback validation.
- Healthcheck endpoints, structured JSON logging, and security header configurations.
- Operational runbooks for database backup, point-in-time recovery, and administrative bootstrapping.
- Comprehensive independent victory audit certifying completion of all requirements.

## Acceptance Criteria

### Milestone 3: Cooperative Financial Workflows
- [ ] Member contribution workflow records ETB 300 equity and ETB 50 operating fund split, automatically posting balanced journal entries.
- [ ] Member statements return full historical transactions and reconcile to general ledger accounts.
- [ ] Bank deposit verification and reconciliation workflows match references and flag unidentified inflows.
- [ ] Mall/building project budgets and expenditures reconcile with restricted fund ledger accounts.
- [ ] Rental income and maintenance expense workflows post valid balancing entries to the ledger.
- [ ] Expense disbursements enforce Maker-Checker controls (`approved_by != created_by`).

### Milestone 4: Frontend Usability & Completeness
- [ ] Frontend builds cleanly with zero TypeScript errors (`npm run build` succeeds).
- [ ] Zero placeholder pages, broken links, or stubbed mock responses in primary workflows.
- [ ] Responsive UI with full validation, loading indicators, error boundaries, and Ethiopian calendar support.
- [ ] Role-based access control prevents unauthorized UI actions and hides restricted controls.

### Milestone 5: Quality Assurance & Integration
- [ ] All 4 tiers of opaque-box E2E tests pass (100% pass rate across Tiers 1-4).
- [ ] Trial balance reflects exact debit/credit equilibrium (`sum(debits) == sum(credits)`).
- [ ] Historical financial transactions are immutable; reversals leave original records intact.
- [ ] Idempotency prevents duplicate contributions, disbursements, or journal postings.

### Milestone 6: Deployment & Release Readiness
- [ ] Docker Compose orchestrates database, backend, and frontend containers cleanly.
- [ ] Alembic migrations run cleanly up to latest head and support downgrade.
- [ ] Automated health checks (`/health` and `/api/v1/health`) return healthy system status.
- [ ] Independent victory audit confirms all requirements are satisfied with zero cheating or facades.

## Directive — 2026-10-27T14:23:42Z

USER DIRECTIVE & STRICT GATING REQUIREMENT:
The user has clarified the exact baseline and gate requirements:
1. Milestone 1 was thoroughly checked, verified, and finished.
2. Milestone 2 (Double-Entry Ledger Engine, Chart of Accounts, and Policy Quarantine) was implemented, BUT HAS NOT YET GONE THROUGH FULL ADVERSARIAL AUDITING AND VERIFICATION.
3. STRICT REQUIREMENT: DO NOT proceed to subsequent chapters (Milestone 3, 4, etc.) until Milestone 2 has been thoroughly checked, verified, and passed through full adversarial auditing (reviewers, challengers, forensic auditor, and victory audit).
4. Only after Milestone 2 is 100% verified and certified by the adversarial quality gate may the team advance to Milestone 3 (Cooperative Financial Workflows) and beyond.


## Follow-up — 2026-11-03T09:27:11Z

Transform the existing working Ethiopian Women's Cooperative ERP (v0.1.0) into a premium, secure, resilient, and extensible financial institution platform (~150 members, ETB currency), without breaking existing financial history or violating cooperative policy boundaries.

Working directory:
Integrity mode: development

## Requirements

### R1. Workstream A — Premium Institutional Fintech UX & Design System
- Establish a comprehensive, institutional fintech design system: typography, accessible color system, spacing scale, interactive components, cards, tables, modals, KPIs, and status badges.
- Deliver full light and dark themes with persistent user preference and WCAG 2.2 Level AA contrast ratios.
- Provide responsive desktop, tablet, and mobile layouts with accessible keyboard navigation, visible focus indicators, ARIA screen-reader semantics, and comprehensive form validation.
- Complete Amharic and English localization readiness with bidirectional Gregorian <-> Ethiopian calendar displays (JDN algorithm) and strict 2-decimal scale ETB currency formatting across all views.
- Implement global search, contextual notifications, and refined empty, loading, error, and confirmation states.

### R2. Workstream B — Financial Integrity, Tamper-Evident Audit & Operational Logging
- **Financial Record Integrity:** Preserve double-entry ledger invariants (sum(Dr) == sum(Cr)), append-only historical ledgers, and symmetrical linked reversals.
- **Business Audit Trail (NIST SP 800-92 / OWASP ASVS):** Structured audit events recording actor, action, entity, timestamp, correlation ID, approval metadata, and business justification. Implement hash-chaining or cryptographic checkpointing for tamper evidence, with automated redaction of sensitive credentials.
- **Security & Operational Logging:** Centralized, structured JSON logging capturing authentication attempts, RBAC violations, administrative mutations, and operational health, with log flood and injection protection.

### R3. Workstream B — Backup Redundancy, PostgreSQL 18 WAL/PITR & Disaster Recovery
- Audit and harden existing backup/restore scripts (scripts/backup_db.*, scripts/restore_db.*).
- Implement the 3-2-1-1-0 backup principle with scheduled database backups, encrypted archives, and separate backup credentials.
- Implement PostgreSQL 18 continuous WAL archiving and point-in-time recovery (PITR) procedures.
- Document and empirically verify clean-environment disaster recovery procedures in RUNBOOKS.md, measuring Recovery Point Objective (RPO) and Recovery Time Objective (RTO).
- Enforce mandatory restore drills with automated database integrity verification and financial ledger reconciliation.

### R4. Workstream B — Stakeholder & Institutional Break-Glass Recovery
- Build legitimate, auditable recovery workflows for members, staff, and administrators who lose credentials or MFA devices.
- Design a controlled emergency break-glass recovery mechanism with a two-person authorization procedure (e.g. 2-of-3 designated cooperative trustees) without hardcoding unapproved governance roles or universal backdoors.
- Implement secure MFA, recovery codes, and credential rotation.

### R5. Workstream C — Prioritized Capability Expansion & Policy Quarantine
- Prioritize and implement high-value candidate feature modules without creating redundant subsystems:
  1. Member Self-Service Portal & Digital Profile.
  2. Contribution Scheduling, Arrears Monitoring & Automated Digital Receipts.
  3. Advanced Bank Statement Reconciliation & Suspense Inflow Matching.
  4. Commercial Property, Tenancy Agreements & Maintenance Tracking.
  5. Mall/Building Capital Project Portfolio & Ring-Fenced Fund Tracking.
  6. Advanced Multi-Level Maker-Checker Workflows with Audit Trail Linkage.
  7. Board Governance Resolutions & Secure Document Vault.
  8. Advanced Financial Reporting (Comparative Periods, Cash Flow, Fund Summaries, Trial Balance Equilibrium).
- Strictly preserve the Unresolved Business Rules (UBR) register: do not invent exit payout formulas, share reclassifications, unapproved rental dividend splits, or penalty calculations. All policy-dependent paths must fail-closed behind explicit administrative approval gates.

## Acceptance Criteria

### UX, Accessibility & Localization
- [ ] Complete design system active with consistent components, typography, and spacing across all 15+ pages.
- [ ] Light and dark themes switch smoothly with WCAG 2.2 Level AA compliance verified across all pages.
- [ ] Full keyboard navigability (Tab, Shift+Tab, Enter, Escape, Arrow keys) and visible focus outlines on all interactive elements.
- [ ] Amharic/English language toggle operational; dual Ethiopian/Gregorian dates displayed accurately with Julian Day Number math.
- [ ] Global search and notification center function with live backend data and zero placeholder mock stubs.

### Security, Audit & Break-Glass Recovery
- [ ] Business audit trail records actor, action, timestamp, correlation ID, and state diff with SHA-256 hash-chaining / tamper detection.
- [ ] Passwords, tokens, and PII are recursively redacted from all logs and audit records.
- [ ] Legitimate account recovery flows operational for members, staff, and administrators.
- [ ] 2-person break-glass authorization mechanism functional with complete audit logging and trustee sign-off.
- [ ] OWASP ASVS Level 2 security checks pass (authentication, session revocation, rate limiting, and RBAC matrix).

### Backup Redundancy & Disaster Recovery
- [ ] Automated encrypted database backup jobs produce valid archives with SHA-256 checksums.
- [ ] PostgreSQL 18 continuous WAL archiving and point-in-time recovery (PITR) verified in isolated test drills.
- [ ] Restore drill restores database to a clean instance, verifies foreign keys and constraints, and reconciles financial ledgers to 100% accuracy.
- [ ] RPO and RTO metrics documented with verified recovery procedures in RUNBOOKS.md.

### Capability Expansion & Financial Integrity
- [ ] Member self-service, contribution scheduling, advanced bank suspense reconciliation, property leases, and capital project tracking fully operational.
- [ ] Every financial mutation enforces double-entry equilibrium (sum(debits) == sum(credits)) and generates append-only journal entries.
- [ ] Maker-Checker segregation (approved_by != created_by) strictly enforced across all disbursement, settlement, and expense actions.
- [ ] All 25 candidate features mapped to implemented modules or documented in the prioritized UBR policy register.
- [ ] 100% test pass rate maintained across full backend unit, boundary, adversarial, and E2E test suites with clean linter checks and clean production build.


## Directive — 2026-11-04T00:03:20Z

DIRECTIVE FROM PARENT (USER EXPLICIT OVERRIDE):
The user has confirmed continuation of the master plan following the network interruption and explicitly requested:
"make the advserial review stricter for this part just incase"

Enforce maximum rigor on the Milestone 8 Adversarial Review Swarm:
1. Reviewers, Challengers, and Forensic Auditor must subject Milestone 8 (Workstream C) to heightened adversarial probing:
   - Aggressive edge-case boundary testing on all capability expansion modules.
   - Strict Maker-Checker segregation enforcement: verify that self-approvals (approver == creator) are rejected at database constraint, service validation, and API levels.
   - Dual-authorization threshold verification for expenditures > ETB 50,000 (UBR-13).
   - Strict UBR quarantine enforcement: verify that zero unapproved penalties, interest, share distributions, or payouts are permitted (UBR-2, UBR-3, UBR-9/16, etc.).
   - Vault encryption robustness: verify AES-256-GCM authenticated encryption, tampering detection, and bad-key rejection.
   - Ledger equilibrium and float checks: 100% scale-2 Decimal precision, sum(Dr) == sum(Cr) on every financial path.
2. Advance smoothly through Milestone 8 adversarial certification, and proceed immediately to Milestone 9 (Workstream A: Premium Fintech UX & Design System) and Milestone 10 (Full integration & release acceptance).
