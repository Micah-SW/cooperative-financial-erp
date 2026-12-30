> **Historical document** — This snapshot may contain superseded policies, credentials for test fixtures or obsolete commands. Use the [current guides](../../README.md) for deployment and operation.

# Foundation Remediation Plan

> **Status:** PROPOSED — for review and prioritization. This plan does not authorize code, migration, test, configuration, or production changes.
>
> **Date:** 2026-10-24
>
> **Repository baseline:** `main` at `a447a95`
>
> **Related decision:** [`docs/adr/0001-financial-accounting-model.md`](../../adr/0001-financial-accounting-model.md)
>
> **Purpose:** Close the foundation gaps that would otherwise make Chapter 05 unsafe to design, unsafe to implement, or unsafe to deploy.


> **Historical baseline note:** The findings, repository-state descriptions,
> and test results in this plan were recorded against commit `a447a95`
> on 2026-10-24. Subsequent engineering milestones have implemented
> portions of the proposed remediation. The implementation status section
> below records that subsequent progress. Original remediation items and
> production gates must be reassessed against the current codebase before
> being marked complete.

## Current Implementation Status

The foundation remediation work has progressed into application
implementation.

The current codebase includes:

- PostgreSQL-backed persistence and Alembic database migrations.
- Authentication and role-based authorization foundations.
- Application audit logging.
- Cooperative configuration management.
- A double-entry journal and chart-of-accounts implementation.
- Financial and operational service modules.
- A React and TypeScript frontend integrated with the backend API.

The application has successfully completed a local initialization using
PostgreSQL, including database migrations, administrator provisioning,
system configuration initialization, and chart-of-accounts initialization.

These engineering milestones do not establish production readiness or
constitute approval of unresolved cooperative business rules and accounting
policies.

The following areas require continued review and formal resolution:

- Member admission, exit, and readmission rules.
- Member contribution obligations, frequency, and arrears.
- Refund and settlement calculations.
- Opening balances and historical record migration.
- Classification of member funds and share capital.
- Allocation and permitted use of operating and project funds.
- Rental income treatment and property-related accounting.

Until these matters are validated and approved, the implementation must not
be treated as the definitive interpretation of cooperative policy.

Engineering completion, accounting validation, and operational approval
must be treated as separate acceptance requirements.

---

## 1. How to read this plan

Each item states:

- **Evidence** — what is wrong or missing in the current repository.
- **Proposed solution** — the remediation to be reviewed, not implemented here.
- **Dependencies** — what must be decided or completed first.
- **Acceptance criteria** — observable conditions for calling the item done.
- **Blocking classification** — whether the item blocks design work, implementation, production deployment, or a combination.
- **Independence** — whether the item can proceed without waiting for the accounting-model decision.

Priority meanings:

- **P0** — must be complete before Chapter 05 implementation can be accepted.
- **P1** — must be complete before production deployment; can run in parallel with P0 work.
- **P2** — quality/maintenance work that should be scheduled but does not gate the first financial release.

The current verdict remains: **production deployment is NO-GO**, and **Chapter 05 is CONDITIONAL GO** only after the applicable foundation gates below are accepted and completed.

---

## 2. Gate G0 — Accounting-model decision and approved chart

This is a prerequisite, not a remediation item.

Before FR-01 through FR-09 can be converted into Chapter 05 work, the cooperative must accept or reject the proposed accounting model in ADR-0001 and approve the minimum accounting policy needed to post:

1. **Accounting model:** true balanced journal (Option A) or explicitly single-entry fund ledger (Option B).
2. **Chart of accounts:** account codes, names, types, normal balances, and active/inactive policy.
3. **Member balance classification:** equity, liability, or another approved classification.
4. **Contribution classification and recognition point:** when a deposit becomes a posted ledger event, and whether unverified deposits sit in a pending/clearing account.
5. **Fund model:** management dimensions or self-balancing funds.
6. **Bank-account mapping:** which ledger account represents each bank account.
7. **Exit/settlement policy:** whether membership exit may precede financial settlement.
8. **Reporting scope:** whether a true trial balance and account-level statements are required.

**Blocking classification:** Gate G0 blocks accounting-model design sign-off, Chapter 05 implementation, and production deployment. It does not block the independent foundation items listed in §5.

**If Gate G0 is not accepted:** do not implement Chapter 05. The current one-sided ledger must not be presented as double-entry.

---

## 3. Summary table

| ID | Item | Priority | Blocks design? | Blocks implementation? | Blocks production? | Can start independently after acceptance? |
|---|---|---|---|---|---|---|
| **FR-01** | Safe configuration bootstrap and closed-by-default membership | P0 | No | Yes | Yes | Yes |
| **FR-02** | Remove silent share-value/share-count fallbacks | P0 | No | Yes | Yes | Yes, after FR-01 |
| **FR-03** | Monetary precision and effective-dated config semantics | P0 | Partial | Yes | Yes | Yes |
| **FR-04** | JWT secret and environment validation | P1 | No | No | Yes | Yes |
| **FR-05** | Alembic upgrade/downgrade verification | P0 | No | Yes | Yes | Yes |
| **FR-06** | PostgreSQL integration tests and CI | P0 | No | Partial | Yes | Yes, after FR-05 |
| **FR-07** | Audit/share-history protection and least-privilege DB roles | P0 | No | Partial | Yes | Yes, for existing tables |
| **FR-08** | Documentation reconciliation | P1 | Yes | No | Yes | Yes, for factual drift |
| **FR-09** | Separate member-exit state from financial-settlement state | P1 | Yes | Yes | Yes | Design only, after G0 |

“Partial” means the item does not prevent starting design or code in another area, but it prevents acceptance or production use of the financial workflows that depend on it.

---

## 4. Detailed remediation items

### FR-01 — Safe configuration bootstrap and closed-by-default membership

**Priority:** P0

#### Evidence

- `ARCHITECTURE.md:986` says initial funds, config values, and an admin user are seeded via migration. No seed exists in the two current migrations (`backend/alembic/versions/20261020_0001_initial_foundations.py`, `backend/alembic/versions/20261022_0001_members_and_shares.py`).
- `backend/app/api/v1/config.py:61-81` exposes only `PUT /config/{key}`. It calls `config_service.update_config()`, which calls `get()` and raises `NotFoundError` when the key is missing (`backend/app/services/config_service.py:124`). There is no supported API path to create a missing key.
- `backend/app/services/member_service.py:76-84` correctly fails closed when `MEMBERSHIP_OPEN` is absent or false, but tests must manually seed every config value (`backend/tests/test_config.py:17-46`, `backend/tests/test_members/test_member_service.py:29-47`).
- `docs/IMPLEMENTATION_STATUS.md` describes Chapter 03/04 as complete without describing a repeatable bootstrap procedure.
- The system has no explicit “membership closed by default” database/bootstrap guarantee; closed behavior currently depends on the service’s `NotFoundError` handling.

#### Proposed solution

- Provide one idempotent bootstrap mechanism that runs after migrations and after an administrator exists. It may be a CLI command or a migration-safe seed, but it must not depend on hardcoded user IDs.
- The bootstrap must create **missing** keys only, never overwrite existing effective-dated history, and must be safe to rerun.
- Seed only approved values. The current confirmed values may be used as reviewed bootstrap data:
  - `MEMBERSHIP_OPEN = false`
  - `SHARE_VALUE = 5000.00` (DECIMAL)
  - `SHARES_PER_MEMBER = 12` (INTEGER)
  - `MEMBER_CONTRIBUTION_AMOUNT = 300.00` (DECIMAL)
  - `OPERATING_CONTRIBUTION_AMOUNT = 50.00` (DECIMAL)
  - `COOPERATIVE_NAME` (STRING)
  - `CURRENCY_CODE = ETB` (STRING)
  - `PARTIAL_WITHDRAWAL_ALLOWED = false` (BOOLEAN)
- Keep security settings such as the JWT secret in environment configuration, not in the business-config table. If `JWT_EXPIRATION_MINUTES` remains in `system_config`, define which source is authoritative and validate it consistently.
- Keep `PUT /config/{key}` update-only. Add an explicit create/ensure path for bootstrap; do not let ordinary API updates silently create unknown keys.
- Write an audit event for each created key, with the bootstrap actor and an explicit effective date.
- Make the service fail closed for missing required business config even if bootstrap has not run; bootstrap is an operational convenience, not a substitute for validation.

#### Dependencies

- An administrator bootstrap path exists (`backend/app/cli.py`).
- FR-03 for correct effective-dating semantics and non-overlap enforcement.
- FR-05 for safe migration ordering.
- Cooperative approval of the values being seeded. The values above are current confirmed values, not permanent policy.

#### Acceptance criteria

- On a fresh PostgreSQL 16 database, `alembic upgrade head` followed by the documented bootstrap command creates all required config keys.
- Running bootstrap twice creates no duplicate keys and no overlapping effective windows.
- `MEMBERSHIP_OPEN` is false after bootstrap; member creation fails until an authorized admin explicitly opens membership.
- `PUT /api/v1/config/{unknown_key}` still returns not found and does not create a key.
- Every bootstrap-created key has an audit event and a valid `created_by`.
- A fresh database with bootstrap omitted still fails closed for member creation and ledger postings that require config.
- Tests cover bootstrap, rerun idempotency, missing-key failure, and closed membership.

#### Blocking classification

- **Design:** No. The accounting-model ADR can proceed without this.
- **Implementation:** Yes. Member creation and financial posting cannot be accepted on a database with no approved config.
- **Production:** Yes.

#### Independence

This can proceed independently of the accounting-model choice. It depends on FR-03 and FR-05 but not on the chart of accounts.

---

### FR-02 — Remove silent share-value and share-count fallbacks

**Priority:** P0

#### Evidence

- `backend/app/services/member_service.py:106-125` catches `NotFoundError` for `SHARE_VALUE` and silently uses `Decimal("5000.00")`; it catches `NotFoundError` for `SHARES_PER_MEMBER` and silently uses `12`.
- `backend/app/services/member_service.py:366-370` silently falls back to `Decimal("5000.00")` when exiting a member with no share history.
- `ARCHITECTURE.md:43` says business configuration is not hardcoded; `ARCHITECTURE.md:1095` says these values must remain configurable and must not be hardcoded.
- Several tests rely on the fallback: for example, `backend/tests/test_members/test_member_service.py:121-139` sets only `MEMBERSHIP_OPEN` and then creates a member without seeding `SHARE_VALUE` or `SHARES_PER_MEMBER`. The test passes because the fallback supplies 5,000 and 12.
- The fallback hides a missing or misconfigured database and can create a member with a share valuation the cooperative did not approve.

#### Proposed solution

- Remove both fallbacks. Missing or invalid required config must raise a clear domain error and must not create a member or share record.
- Validate that the configured decimal is finite, positive, and has an approved scale. Validate that the share count is a positive integer.
- For exit, use the member’s latest share snapshot as the historical valuation. If no snapshot exists, require an explicit data-repair/backfill decision; do not invent 5,000.
- Update tests so they explicitly seed approved config; add negative tests for missing `SHARE_VALUE`, missing `SHARES_PER_MEMBER`, non-finite values, wrong types, and invalid scale.
- Do not add a new default in a different layer (schema, model, database, or frontend). Fail closed end to end.

#### Dependencies

- FR-01 (bootstrap supplies approved values).
- FR-03 (config validation and effective-dating semantics).
- Cooperative confirmation that the current 5,000/12 values are the bootstrap values.

#### Acceptance criteria

- No literal `5000`, `5000.00`, or `12` remains as a fallback in `member_service.py` or any equivalent service path.
- Creating a member with `SHARE_VALUE` or `SHARES_PER_MEMBER` absent fails with a clear validation/not-found error and leaves no member/share rows.
- Creating a member with a malformed, non-finite, zero, negative, or wrong-scale config fails closed.
- Exiting a member with no share snapshot fails closed or follows an explicitly approved repair procedure; it never invents a value.
- Tests cover all negative cases and run against PostgreSQL as well as SQLite.
- Audit records do not claim a share valuation that was not configured.

#### Blocking classification

- **Design:** No.
- **Implementation:** Yes. Member creation and exit cannot be accepted while they can invent financial values.
- **Production:** Yes.

#### Independence

This is independent of the accounting-model choice, but it depends on FR-01 and FR-03.

---

### FR-03 — Monetary precision and effective-dated configuration semantics

**Priority:** P0

#### Evidence

- `backend/app/services/config_service.py:66-75`: when `as_of` is omitted, `get()` filters `effective_to IS NULL`. A future-dated row created by `update_config()` has `effective_to = NULL`, so it is returned as “current” even though its `effective_from` is in the future.
- `backend/app/services/config_service.py:124-149`: `update_config()` closes the current row and inserts a future row. It does not lock the key or the current row, so concurrent updates can create overlapping or duplicate active records.
- `backend/app/services/config_service.py:151-168`: the audit `old_values` reads `current_record.effective_to` **after** it has been mutated, so the audit snapshot records the new end date rather than the prior end date.
- `backend/app/models/system_config.py:45-57` has a unique constraint on `(config_key, effective_from)` and a date-order check, but no exclusion constraint or partial unique index preventing two active rows for the same key.
- `backend/app/services/config_service.py:21-44` accepts `Decimal("NaN")` and `Decimal("Infinity")` as valid DECIMAL values; it also does not enforce an approved scale for money values.
- Monetary columns use `NUMERIC(15,2)` and `backend/app/utils/money.py` uses `ROUND_HALF_UP`, but the module docstring calls it “banker-friendly,” which is inaccurate.
- `docs/IMPLEMENTATION_STATUS.md:136` claims `GET /config/{key}` supports `as_of`, but the API route (`backend/app/api/v1/config.py:50-58`) does not accept an `as_of` query parameter.

#### Proposed solution

- Define one effective-dating contract:
  - `current` means the record whose window contains the query date (default today), not merely `effective_to IS NULL`.
  - Future-dated records are not returned as current.
  - Historical `as_of` queries return exactly one record or a not-found error.
- Enforce non-overlap per key in PostgreSQL. Preferred: a `btree_gist` exclusion constraint on `(config_key WITH =, daterange(effective_from, effective_to, '[]') WITH &&)`. If the extension is unacceptable, use an equivalent constraint trigger. A partial unique index on open rows is a secondary safeguard, not a substitute for non-overlap.
- Lock the key/current row with `SELECT ... FOR UPDATE` during update; serialize concurrent changes; ensure the close/insert operation is atomic.
- Snapshot `old_values` before mutating `effective_to`; audit both the old window and the new window.
- Validate DECIMAL config values as finite decimals, reject `NaN`/`Infinity`, enforce positive/zero rules per key, and enforce scale 2 for monetary config.
- Keep all monetary calculations in `Decimal`; never use float. Document rounding consistently as `ROUND_HALF_UP` to two decimal places.
- Either implement `as_of` in the API or remove the claim from documentation; do not leave a documented contract that the route does not honor.

#### Dependencies

- FR-01 for bootstrap.
- FR-05 for migration changes.
- FR-06 for PostgreSQL tests of the exclusion constraint and concurrency.
- Cooperative approval of which config keys are monetary and what scale/precision they require.

#### Acceptance criteria

- A future-dated config row is not returned by a current lookup; a point-in-time lookup returns the correct historical row.
- Two overlapping windows for the same key are rejected by PostgreSQL, including concurrent inserts/updates.
- Concurrent `update_config()` calls do not create two open records or lose history.
- Audit `old_values` contain the prior `effective_to`, not the mutated value.
- `NaN`, `Infinity`, malformed decimals, and wrong-scale monetary values are rejected.
- Tests run on PostgreSQL and cover future dates, historical dates, overlap, concurrency, and audit snapshots.
- API and documentation agree on whether `as_of` is supported.

#### Blocking classification

- **Design:** Partial. The accounting model can be designed independently, but config-dependent member/contribution workflows cannot be designed safely without this contract.
- **Implementation:** Yes.
- **Production:** Yes.

#### Independence

This can start immediately and is independent of the accounting-model choice.

---

### FR-04 — JWT secret and environment validation

**Priority:** P1

#### Evidence

- `backend/app/config.py:35-38` gives `SECRET_KEY` a default value of `"change-me-to-a-real-secret-key"`.
- `docker-compose.yml:28` sets `SECRET_KEY: change-me-in-production`.
- `ARCHITECTURE.md:1082` lists JWT secret management as a medium risk, but there is no startup validation.
- `backend/app/core/security.py:71-75` signs and verifies tokens with `settings.SECRET_KEY` directly.
- There is no explicit environment mode (`development`, `test`, `staging`, `production`) that would let the application reject insecure production defaults.
- The default `DATABASE_URL` in `backend/app/config.py:31-34` also contains development credentials, and the compose file enables `DEBUG: "true"`.

#### Proposed solution

- Add an explicit `ENVIRONMENT` setting with an allowlist.
- In production:
  - require `SECRET_KEY` from the environment;
  - reject the known defaults, short keys, and obvious placeholders;
  - require a minimum length/entropy appropriate for HS256 (at least 32 bytes; prefer 48+);
  - restrict `JWT_ALGORITHM` to an approved allowlist;
  - reject `DEBUG=true`;
  - require an explicit `DATABASE_URL` without default credentials;
  - require explicit CORS origins.
- In development/test, permit a clearly named test secret only when the environment is explicitly `test` or `development`; do not silently accept a production-like default.
- Fail fast at startup, before accepting requests, with a clear error that does not print the secret.
- Add tests for valid/invalid production settings and ensure test fixtures set the environment explicitly.
- Update `docker-compose.yml` and the production compose skeleton to use environment files/placeholders, not committed secrets.

#### Dependencies

- None for the validation itself.
- FR-08 for documentation consistency.
- Deployment environment variables must be provisioned before production.

#### Acceptance criteria

- Starting the application with `ENVIRONMENT=production` and the default/short/placeholder secret fails with a clear startup error.
- Starting with a strong environment-provided secret and `DEBUG=false` succeeds.
- `JWT_ALGORITHM` cannot be set to an unapproved algorithm.
- No secret appears in logs, health responses, or error messages.
- Tests cover production, development, and test modes.
- The production compose/deployment documentation no longer contains a committed secret.

#### Blocking classification

- **Design:** No.
- **Implementation:** No. Authentication already exists; this is hardening.
- **Production:** Yes.

#### Independence

Fully independent of the accounting model. Can proceed immediately.

---

### FR-05 — Alembic upgrade/downgrade verification

**Priority:** P0

#### Evidence

- `backend/alembic/versions/20261020_0001_initial_foundations.py:160-180` performs the initial downgrade by dropping the `coop` schema with `CASCADE` and then lets Alembic finish. The Alembic version table is configured in the `coop` schema (`backend/alembic/env.py:54-80`), so dropping the schema also drops the version table before Alembic completes its downgrade bookkeeping. The ordering is unsafe.
- `backend/tests/test_migration.py:80-158` tests `do_run_migrations()` with mocks; it does not execute a real upgrade/downgrade against PostgreSQL.
- `backend/tests/test_members/test_member_migration.py:26-59` checks migration file text, not actual database effects.
- `docs/IMPLEMENTATION_STATUS.md:89` says offline SQL generation was verified, but offline SQL generation is not equivalent to a live PostgreSQL upgrade/downgrade.
- Model metadata and migration scripts have a constraint-name mismatch: the model naming convention in `backend/app/models/base.py:26-32` doubles explicit `ck_` names (for example, the model metadata currently produces `ck_users_ck_users_role`), while migrations name the constraints singly (for example, `ck_users_role`). This creates drift for autogenerate, error handling, and documentation.
- The current migrations are the only path to a real schema; if they cannot be reversed safely, disposable test databases and environment teardown become unreliable.

#### Proposed solution

- Fix the downgrade ordering. Do not drop the `coop` schema while Alembic still needs its version table. Leave schema cleanup to an explicit environment teardown step, or perform version-table cleanup before schema removal in a documented, tested way.
- Add a real PostgreSQL migration test:
  1. create an empty disposable database;
  2. `alembic upgrade head`;
  3. assert tables, indexes, triggers, constraints, and version table;
  4. `alembic downgrade base`;
  5. assert no orphan schema/objects;
  6. `alembic upgrade head` again.
- Resolve the naming-convention mismatch. Either remove the `ck_` prefix from explicit constraint names and let the convention add it, or adjust the convention and migration names consistently. Add a test that asserts the actual PostgreSQL constraint names used by application error handling.
- Run the migration test in CI against PostgreSQL 16 (FR-06), not only SQLite or mocks.
- Keep offline SQL generation as an additional check, not as the primary proof.

#### Dependencies

- FR-06 for the PostgreSQL CI service.
- FR-07 for role/ownership setup if migrations run as a non-owner.
- No dependency on the accounting-model choice, except that Chapter 05 will add migrations after this is fixed.

#### Acceptance criteria

- A live PostgreSQL 16 `upgrade head -> downgrade base -> upgrade head` cycle succeeds without manual cleanup.
- The version table remains usable; no “relation coop.alembic_version does not exist” error.
- The schema after downgrade contains no unintended `coop` objects.
- Actual constraint names match the names expected by code and documentation.
- CI runs the migration test on every relevant change.
- The migration test is not a mock-only test.

#### Blocking classification

- **Design:** No.
- **Implementation:** Yes. Chapter 05 migrations cannot be accepted on an unverified migration chain.
- **Production:** Yes.

#### Independence

Can start immediately. It does not depend on the accounting-model choice.

---

### FR-06 — PostgreSQL integration tests and CI

**Priority:** P0

#### Evidence

- `backend/tests/conftest.py:29-47` uses an in-memory SQLite database with an attached `coop` schema. It does not enable `PRAGMA foreign_keys=ON`, and SQLite does not execute the PostgreSQL triggers or PostgreSQL-specific constraints.
- Many tests that appear to prove integrity are therefore SQLite-level tests: `backend/tests/test_members/test_member_models.py` checks check constraints on SQLite, not PostgreSQL trigger behavior.
- `backend/scripts/postgres_member_integration.py` is a real PostgreSQL application smoke test, but it is a standalone script, not a pytest test and not part of CI. It has been used manually; the gap is automated regression coverage.
- No `.github/workflows` directory exists in the repository. There is no CI workflow that starts PostgreSQL, runs migrations, or runs integration tests.
- `backend/pyproject.toml` lists `asyncpg` and test dependencies, but no PostgreSQL test harness or CI service is configured.
- The current local suite result is **110 passed, 7 warnings**; `ruff check app tests` passes, while `ruff check .` reports 11 fixable issues in `backend/alembic/`. Passing SQLite tests do not prove PostgreSQL behavior.

#### Proposed solution

- Add a CI workflow with a PostgreSQL 16 service (or an equivalent disposable PostgreSQL instance).
- Run:
  - `ruff check` (including `alembic/`);
  - `pytest` unit tests on SQLite for fast feedback;
  - `pytest` integration tests against PostgreSQL for migrations, triggers, constraints, roles, and concurrency;
  - the upgrade/downgrade/upgrade cycle from FR-05.
- Parameterize test database setup through `DATABASE_URL`; keep SQLite for isolated unit tests but mark PostgreSQL-only tests explicitly.
- Convert the manual member smoke scenario into pytest coverage, preserving its rollback-safe approach.
- Add tests for:
  - audit and share immutability triggers, including `TRUNCATE`;
  - foreign-key restrict behavior;
  - config non-overlap and concurrent updates;
  - journal balance validation and reversal uniqueness once the ledger exists;
  - least-privilege role denials (FR-07);
  - idempotent bootstrap (FR-01).
- Do not claim PostgreSQL coverage from SQLite tests. Document which suite runs where.

#### Dependencies

- FR-05 for a stable migration chain.
- FR-07 for role tests.
- CI infrastructure and secrets/configuration for the PostgreSQL service.
- The ledger schema is not required to start the harness; journal-specific tests come later.

#### Acceptance criteria

- CI runs on pull requests and blocks merges on failure.
- PostgreSQL 16 is started automatically; migrations run against it.
- At least the member create/exit scenario, trigger immutability, foreign-key restrictions, and config overlap are covered by automated PostgreSQL tests.
- The manual script’s checks are represented in pytest or the script is retained only as a diagnostic, not as the sole proof.
- `ruff check .` passes, including Alembic files.
- Test reports distinguish SQLite unit tests from PostgreSQL integration tests.

#### Blocking classification

- **Design:** No.
- **Implementation:** Partial. Implementation can begin, but financial implementation cannot be accepted without PostgreSQL coverage.
- **Production:** Yes.

#### Independence

The harness can be built independently of the accounting-model choice. Full journal coverage depends on Gate G0 and the ledger schema.

---

### FR-07 — Audit/share-history protection and least-privilege database roles

**Priority:** P0

#### Evidence

- The audit immutability trigger in `backend/alembic/versions/20261020_0001_initial_foundations.py:141-157` covers `UPDATE OR DELETE` only. It does not cover `TRUNCATE`.
- `coop.shares` is described as append-only (`backend/app/models/share.py:40-44`), but the Chapter 04 migration (`backend/alembic/versions/20261022_0001_members_and_shares.py`) creates no immutability trigger for shares. Share rows can be updated or deleted by a role with privileges.
- `docs/database_schema.md:401-422` documents triggers for `transactions` and `audit_log`, but not shares; `transactions` is not implemented yet.
- `docker-compose.yml:6-9` runs PostgreSQL with `coop_user` as the database owner, and the application uses that same user. A runtime owner can alter or bypass protections, and owner privileges are broader than necessary.
- `docs/IMPLEMENTATION_STATUS.md:75` names the trigger `trg_audit_logs_immutable`, while the actual migration creates `trg_immutable_audit_log`; this is both documentation drift and a sign that trigger names are not being verified.
- Audit logs are append-only in intent but not protected against a privileged `TRUNCATE`; share history has no database-level protection at all.

#### Proposed solution

- Add `TRUNCATE` protection for `audit_log` and `shares` (and later journal entries/lines). PostgreSQL `TRUNCATE` triggers are statement-level; create separate triggers rather than assuming a row-level `UPDATE OR DELETE` trigger covers them.
- Add an append-only trigger for `shares` that rejects `UPDATE`, `DELETE`, and `TRUNCATE`. Member exit must append a zero-share snapshot, never mutate prior rows.
- Use a shared `prevent_mutation()` function or equivalent, with clear error codes.
- Introduce separate database roles:
  - `coop_owner` — owns schema and runs migrations/DDL;
  - `coop_app` — runtime application role;
  - `coop_readonly` — reporting/read-only role if needed.
- Grant `coop_app` only the privileges it needs:
  - `CONNECT` on the database, `USAGE` on schema `coop`;
  - `SELECT`/`INSERT` on audit and protected history tables;
  - `UPDATE` only on explicitly mutable business tables;
  - no `DELETE` or `TRUNCATE` on protected history;
  - no schema `CREATE` or role-management privileges.
- Run migrations as `coop_owner`; run the application as `coop_app`. Do not use the owner connection string for normal API traffic.
- Add PostgreSQL tests that attempt `UPDATE`, `DELETE`, and `TRUNCATE` as `coop_app` and assert failure.
- Ensure the migration/trigger design still allows legitimate schema migrations by the owner; document the controlled procedure rather than disabling protections ad hoc.

#### Dependencies

- FR-05 for migration ordering.
- FR-06 for role/trigger tests.
- Gate G0 and the journal schema for journal-specific triggers, but audit/share protections can start now.

#### Acceptance criteria

- `coop_app` cannot `UPDATE`, `DELETE`, or `TRUNCATE` `coop.audit_log` or `coop.shares`.
- The runtime role is denied the protected operations; the owner/migration path is restricted, documented, and not used for normal API traffic.
- Share history survives attempted mutation; exit appends a new row.
- Audit trigger names in documentation and code match actual PostgreSQL names.
- PostgreSQL tests prove the denials and the trigger behavior.
- The application connection uses `coop_app`, not the owner, in development and production configurations.

#### Blocking classification

- **Design:** No.
- **Implementation:** Partial. Existing audit/share protections can be implemented now; journal protections depend on the ledger schema.
- **Production:** Yes.

#### Independence

Audit/share protections and role separation can proceed independently of the accounting-model choice. Journal triggers wait for Gate G0.

---

### FR-08 — Documentation reconciliation

**Priority:** P1

#### Evidence

The repository contains material documentation drift. Examples:

- `docs/IMPLEMENTATION_STATUS.md:4,15` says Chapter 04 is complete with 109 tests; the current suite is **110 passed**.
- `docs/IMPLEMENTATION_STATUS.md:50-52` says only `users`, `audit_logs`, and `system_config` are registered; actual metadata includes `members` and `shares` (`backend/tests/test_migration.py:34-44`).
- `docs/IMPLEMENTATION_STATUS.md:71` references `backend/app/services/audit_service.py`; the actual service is `backend/app/core/audit.py`.
- `docs/IMPLEMENTATION_STATUS.md:75` names `trg_audit_logs_immutable`; the migration creates `trg_immutable_audit_log`.
- `docs/IMPLEMENTATION_STATUS.md:87` says `coop.audit_logs`; the table is `coop.audit_log`.
- `docs/IMPLEMENTATION_STATUS.md:136` says `GET /config/{key}` supports `as_of`; the route does not.
- `docs/IMPLEMENTATION_STATUS.md:181-188` mislabels UBRs (for example, UBR-1 is described as “Share Balance vs Contribution” and UBR-2 as “Opening Balance Reconciliation,” while `docs/OPEN_QUESTIONS.md` defines UBR-1 as exit payout and UBR-2 as contribution frequency/arrears).
- `docs/domain_model.md:15` claims double-entry, while `docs/database_schema.md:162-194` defines a one-sided fund row.
- `docs/service_contracts.md:95-101` creates one-sided contribution credits and calls that the ledger contract.
- `docs/implementation_plan.md:49-52,59-62` requires a balanced ledger and trial balance that the planned schema cannot provide.
- `ARCHITECTURE.md:986` claims config/fund/admin seed data via migration; no such seed exists.
- `docs/database_schema.md:401-422` documents transaction/audit triggers but not share protection; transactions are not implemented.
- `docs/IMPLEMENTATION_STATUS.md:89` treats offline SQL generation as migration verification; it is not a live upgrade/downgrade test.

#### Proposed solution

- After Gate G0, reconcile all accounting documents to the chosen model. There must be one authoritative statement of whether the system is double-entry or single-entry.
- Correct factual drift immediately where it does not depend on Gate G0: table names, trigger names, service paths, test counts, API routes, UBR labels, and implementation status.
- Update `docs/domain_model.md`, `docs/database_schema.md`, `docs/service_contracts.md`, `docs/implementation_plan.md`, `ARCHITECTURE.md`, and `docs/IMPLEMENTATION_STATUS.md` together; do not leave a mix of old and new claims.
- Add the ADR link and decision status to the implementation plan and status document.
- Replace the “seed data via migration” claim with the actual bootstrap procedure from FR-01.
- Distinguish confirmed requirements, unresolved decisions, and proposed technical safeguards consistently with `docs/OPEN_QUESTIONS.md`.
- Add a short documentation review checklist to the release gate: test counts, table/trigger names, routes, UBR IDs, and accounting-model claims must match the repository.

#### Dependencies

- Gate G0 for the accounting-model sections.
- FR-01 through FR-07 for final facts about bootstrap, config, migrations, triggers, roles, and tests.
- Some factual corrections can proceed immediately.

#### Acceptance criteria

- No document claims double-entry while the schema is single-entry, or vice versa.
- Test counts, table names, trigger names, service paths, and API routes match the repository.
- UBR labels and blocking matrix match `docs/OPEN_QUESTIONS.md`.
- The implementation plan links the ADR and reflects the chosen model’s gates.
- `IMPLEMENTATION_STATUS.md` accurately describes what is implemented, what is tested on PostgreSQL, and what remains pending.
- A reviewer can identify the approved accounting model and the unresolved decisions from the documents alone.

#### Blocking classification

- **Design:** Yes. Stale or contradictory documents mislead design review.
- **Implementation:** No direct code block, but implementation should not be declared complete while the documents contradict it.
- **Production:** Yes. Operational and audit documentation must match the deployed system.

#### Independence

Factual corrections can start immediately. Accounting-model sections wait for Gate G0.

---

### FR-09 — Separate member-exit state from financial-settlement state

**Priority:** P1

#### Evidence

- `docs/service_contracts.md:119-123` says `WithdrawalService.mark_paid()` calls `member_service.exit_member()` for an `EXIT_PAYOUT`. This couples payment and membership exit in one workflow.
- `backend/app/services/member_service.py:329-430` can set a member to `EXITED`, set `date_exited`, and append an extinguishing share record without creating any settlement record or ledger posting.
- `MemberStatus` has only `ACTIVE`, `EXITED`, `SUSPENDED`; there is no settlement state.
- `Withdrawal` has `EXIT_PAYOUT` and `PARTIAL_WITHDRAWAL`, but no settlement aggregate that represents an approved amount, outstanding balance, or installments.
- `docs/OPEN_QUESTIONS.md:42,58` leaves the payout formula and exit/readmission policy unresolved.
- The current design can therefore imply that an `EXITED` member has been settled when they have not, or that a member cannot exit until a payment is made, without either rule being approved.

#### Proposed solution

- Model membership lifecycle and financial settlement as separate concepts:
  - `Member.status` remains the membership relationship state.
  - A separate settlement aggregate (working name `MemberSettlement` or `ExitSettlement`) holds the approved settlement amount, approval state, payment state, payment references, and any installments.
- Link settlement to the member and to payment/withdrawal records; do not overload `Member.status` or `Withdrawal.status`.
- Support both orders unless cooperative policy says otherwise:
  - member exits while settlement remains open;
  - settlement is paid after exit;
  - settlement is paid before the membership row is updated (data correction/exception).
- Report exceptions explicitly: “exited with outstanding settlement” and “settled but exit not recorded.”
- Require manual entry/approval of the amount until UBR-1 is resolved; no formula, deduction, or waiting-period calculation.
- If the cooperative later requires “no exit until paid,” implement that as an explicit policy/approval rule, not as an implicit side effect of a status field.
- The ledger records the payment when it occurs; the member statement shows membership and settlement status separately.

#### Dependencies

- Gate G0.
- UBR-1 (payout formula/waiting period) and UBR-17 (exit permanence/readmission) decisions.
- The chosen accounting model for the payment posting.
- FR-08 for documentation consistency.

#### Acceptance criteria

- A member can be `EXITED` with an open settlement without data corruption or a false “settled” implication.
- A settlement can be recorded as paid without requiring the member status to be changed by the payment service.
- The API/service layer exposes the two states separately and does not silently call `exit_member()` from `mark_paid()`.
- Settlement amount is manually approved/entered; no unapproved formula is applied.
- Reports distinguish outstanding settlements from completed ones.
- Tests cover both orderings and the exception reports.
- Documentation classifies the chosen sequencing as policy, not as an accidental side effect.

#### Blocking classification

- **Design:** Yes. This is a domain-model decision.
- **Implementation:** Yes for exit/payout workflows.
- **Production:** Yes.

#### Independence

The design can proceed after Gate G0 and the policy decisions; it does not require the journal schema first. It is independent of FR-01 through FR-08 except for documentation and posting integration.

---

## 5. Recommended sequence

### Phase 0 — Decisions and freeze

1. Review and accept/reject ADR-0001 (Gate G0).
2. Approve the chart of accounts, member-balance classification, contribution recognition point, and exit/settlement sequencing.
3. Freeze the accounting sections of the existing documents until reconciled; do not implement Chapter 05 against contradictory specs.

### Phase 1 — Independent P0/P1 foundations

These can proceed in parallel once their proposals are accepted:

- FR-04 JWT/environment validation.
- FR-05 Alembic downgrade fix and live migration test.
- FR-06 PostgreSQL CI harness.
- FR-07 audit/share triggers and database role separation for existing tables.
- FR-01 configuration bootstrap.
- FR-03 effective-dated config semantics and monetary validation.
- FR-02 removal of share fallbacks after FR-01/FR-03.
- FR-08 factual documentation corrections that do not depend on Gate G0.

### Phase 2 — Financial design prerequisites

- Chart-of-accounts approval and posting-rule mapping.
- Bank-account-to-ledger-account mapping.
- Contribution recognition/clearing policy.
- Member settlement aggregate design (FR-09).
- Journal schema design for the chosen model.

### Phase 3 — Chapter 05 implementation gate

Chapter 05 implementation may begin only when:

- Gate G0 is accepted;
- FR-01, FR-02, FR-03, FR-05, and FR-06 are complete;
- FR-07 protections are in place for the tables being introduced;
- FR-08 accounting documentation is reconciled;
- FR-09 is resolved for exit/payout behavior.

Chapter 05 acceptance still requires PostgreSQL tests, balanced-ledger validation (if Option A), idempotency, reversal behavior, and reconciliation.

---

## 6. Tasks that can proceed independently once accepted

The following do **not** require the double-entry versus single-entry decision and can be scheduled immediately after their proposals are accepted:

1. **FR-04** — JWT secret and environment validation.
2. **FR-05** — Alembic downgrade fix and live migration verification.
3. **FR-06** — PostgreSQL test harness and CI workflow.
4. **FR-07 (existing tables)** — audit/share immutability triggers and least-privilege roles.
5. **FR-01 / FR-03** — configuration bootstrap and effective-dating/monetary semantics.
6. **FR-02** — removal of share fallbacks after FR-01/FR-03.
7. **FR-08 (factual portions)** — table names, trigger names, test counts, routes, service paths, and UBR labels.

The following depend on Gate G0 or policy decisions:

- Journal schema and posting service.
- Chart-of-accounts seed and posting rules.
- Contribution recognition/clearing account behavior.
- Member settlement model and exit sequencing (FR-09).
- Trial balance versus fund-reconciliation reporting.
- Rental allocation and reserve postings (UBR-18).
- Opening balance import (UBR-15).
- Payout formula and partial withdrawals (UBR-1, UBR-8).

---

## 7. Production readiness gate

Production remains **NO-GO** until:

- [ ] Gate G0 is accepted and recorded.
- [ ] FR-01 configuration bootstrap is repeatable and membership is closed by default.
- [ ] FR-02 has no silent share fallbacks.
- [ ] FR-03 effective-dating and monetary validation are enforced on PostgreSQL.
- [ ] FR-04 production secret/environment validation fails closed.
- [ ] FR-05 live upgrade/downgrade/upgrade passes.
- [ ] FR-06 PostgreSQL tests and CI are required and green.
- [ ] FR-07 audit/share/journal protections and least-privilege roles are verified.
- [ ] FR-08 documentation matches the deployed model.
- [ ] FR-09 exit and settlement states are separated and tested.
- [ ] All unresolved UBRs that affect enabled workflows are either resolved or the workflow is disabled/blocked.
- [ ] A rollback/backup procedure and an operational runbook exist.

Passing this plan does not approve any unapproved cooperative policy. It only makes the software foundation honest enough to implement the approved policy safely.

---

## 8. Review notes

- The current test suite result used in this plan is **110 passed, 7 warnings** on SQLite. This is evidence of unit coverage, not PostgreSQL integration coverage.
- `ruff check app tests` passes; `ruff check .` reports 11 fixable issues in `backend/alembic/`. CI should include Alembic files.
- The manual PostgreSQL member integration script is valuable and should be preserved as a diagnostic, but it is not a substitute for automated CI.
- No code, model, migration, test, or configuration file was changed by this plan.

The following results are historical findings recorded when this plan
was drafted on 2026-10-24. They are not the current release-verification
results. All test counts, lint findings, and implementation gaps must
be reassessed against the current repository before being used as
acceptance evidence.
