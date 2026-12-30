# Cooperative ERP release review

**Decision — staging candidate. Keep live financial records on the current system until the release gates below pass.**

[Sign-in](../assets/login.png) · [Phone](../assets/mobile.png) · [Staff overview with test data](../assets/overview.png) · [Approvals](../assets/approvals.png) · [Mobile leases](../assets/leases-mobile.png)

## Findings and changes

| Area | Finding | Change |
| --- | --- | --- |
| Member privacy | Personal views used directory searches and could select the first result. The service also associated accounts by email. | Staff routes now have a shared role check. The portal requires an explicit profile link. An administrator can assign an unlinked account in Settings. Check each member number against the intended person before linking. |
| Identity | The login form supplied development passwords. Authenticator enrollment existed separately from password login. | Blank form, bilingual sign-in, account security dialog, second factor for enrolled users, single-use recovery with password, invalidation after password changes and MFA enrollment. Authenticator seeds are encrypted and login failures are throttled per account. Sign in again after upgrading. |
| Browser state | Duplicate long-lived token and user records persisted across browser sessions. | Removed old keys and cached identity. The bearer token now uses session storage and remains accessible to same-origin scripts. Sign-out clears this tab and requests server-side revocation. Account changes invalidate existing sessions. |
| Dashboard | Unavailable reports produced invented balances, memberships and balanced labels. | Live period totals, fund balances, explicit errors, task links and searchable journal detail for the most recent 100 entries. Transfers remain in Funds. |
| Reporting | Date ranges were ignored. A zero ledger balance could be replaced by unverified contributions. | Inclusive date filters for income and contribution activity. The statement shows current ledger savings and current share holdings separately. A reconciliation flag is unknown until actually verified. |
| Dues | Every member was assigned three cycles. Any recorded payment could imply compliance. | Active schedules due since enrollment, oldest first, covered by verified payments through today. No cycle means unassessed. This is informational. No deductions, penalties or suspension are triggered. |
| Directory | Selectors and export exceeded the server's 100-row limit. | Page through results and reject inconsistent counts. CSV protects text fields from spreadsheet evaluation. Admission attestations start unchecked. |
| Exit | The screen preselected a proposed payout, assumed a resignation reason and could report a completed exit as failed. | Explicit reason and opt-in documented settlement amount. A single transaction commits the exit and requested settlement together. |
| Delivery | The migration runner ignored the test target. Initialization attempted configuration before an administrator existed. | Explicit migration target takes precedence. Postgres fixtures exercise actual deferred checks and isolate writes. Compose requires environment secrets and binds to loopback. Startup initializes admin before configuration and chart of accounts. |
| Review and close | Follow-up work was spread across registers. | A review inbox tracks owners and due dates. A five-step month-end checklist records evidence. It does not lock accounting periods. |
| Banking | Operators lacked a correction step before importing credits. | Review and correct CSV rows before submission. Matching suggestions require staff action. Limits are 2 MB and 2,000 rows. |
| Funds and projects | Placeholder balances and clipped deductions could conceal shortfalls. | Validate available funds and project budgets. Track milestones, certifications, payments and retention release dates. |
| Property | Repeated payment requests could double-count rent. | Manage units, maintenance, deposits and invoices. Repeated rent references are checked under a lock. |
| Governance | Example content could look like real decisions. | Use stored meetings, votes, publication status and classified vault documents. Restrict member visibility to published records. |

## Deployment changes

1. Back up the database, backend/storage and the existing vault key as a matched set. Rehearse a restore and read an existing document on staging. The old vault could use the signing secret as its encryption key. **Changing that value without preserving the original key may make stored documents unreadable.** Supply the original effective key as COOP_VAULT_MASTER_KEY. For an empty vault, use an independent random key.
2. Populate the repository root environment from [.env.example](../../.env.example) using protected deployment settings. Existing database volumes require their original password until rotated in PostgreSQL. Use URL-safe values for the Compose connection string. Replace any demonstration passwords previously used. Remove the bootstrap password from the environment after initial setup and recreate the backend container.
3. Set RUNTIME_DB_PASSWORD to an independent 32–128 character value using letters, digits, hyphen and underscore. The migrate service initializes the schema and provisions coop_app for the API. Reserve the owner login for maintenance. Reapply grants after a restore because the archive omits ownership and privileges.
4. Set MFA_KEYS to a comma-separated list of Fernet keys, active key first. Generate each privately with the backend environment using `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. During a maintenance window stop API writes, retain prior keys, and run `docker compose run --rm migrate` with the updated list. This also encrypts legacy enrollments. Recreate the API with the new configuration. Verify existing logins and preserve the keys needed for retained backups.
5. Compose publishes only 127.0.0.1 on port 3000. Keep the API and database internal. Configure TLS, trusted proxy addresses and origin settings on the destination host. Check storage mount permissions for UID 1000. Sign in again and enroll an authenticator. Store recovery codes privately. Login clients must handle MFA_REQUIRED and provide second_factor. Check each role and every member link.
6. Use a dedicated backup job with PostgreSQL client access and a protected BACKUP_ENCRYPTION_KEY_FILE. Both backup scripts require a key by default. Keep the archive and companion .sha256 together in protected storage. A checksum detects accidental changes and cannot authenticate an untrusted archive. Preserve matching vault files and keys separately. Restore into a fresh named database using PGHOST, PGPORT, PGUSER, PGDATABASE and PGPASSWORD with the backend environment available. The scripts disconnect target sessions and replace objects. Verify the ledger, audit chain and document retrieval before switching traffic.

## Verification evidence

- 220 selected backend tests passed on SQLite and disposable PostgreSQL 18, including concurrent workflows. The selection does not cover every repository test.
- TypeScript and Vite built successfully. Six Chrome tests passed against the built frontend with synthetic API responses, covering mobile navigation, Amharic sign-in, journal detail, sign-out, MFA challenge, unavailable profiles and 101-row export. Run `npm run build` then `npm run test:ui` in frontend.
- With Docker, Chrome and frontend dependencies installed, run `pwsh -NoProfile -File scripts/verify_release.ps1` from the root. It creates a temporary Compose project on loopback port 47592 with isolated data, then tears it down. PostgreSQL 16, migrations, the restricted API, Nginx and browser checks passed locally. Chrome visited 14 routes at 1440 px in light mode and 390 px in dark mode. Bank matching, document retrieval, conflicting reviews and duplicate rent payments were exercised. The trial balance was ETB 300 on both sides with 34 verified audit records.
- PowerShell and OpenSSL restored an encrypted PostgreSQL 18 archive to a fresh test database. All 50 audit records verified. Debits and credits were ETB 600 each. Missing key and checksum mismatch tests both stopped as expected. No audit checkpoints existed in either fixture. Bash scripts passed syntax checks only. No live records were migrated.

## Remaining release gates

- **Operations** — Rehearse the actual host configuration, rollback, monitored alerts and off-site restoration with realistic volumes and agreed recovery targets. Pin and review dependency versions and image digests. Test archive recovery on the chosen platform.
- **Security** — Obtain independent assessment and approval of the staff permission matrix. Rehearse key rotation, emergency access, recovery, log review and incident response. Verify every staff account has enrolled MFA.
- **Finance** — Approve grace periods, adjustments, exit calculations and close procedures. Reconcile migrated totals against signed ledgers. Exercise month-end activity at representative load with the cashier, treasurer and auditor.
- **Experience** — Obtain native-language and accessibility review. Test screen readers, interrupted requests, long Amharic names and printed multi-page statements. Route checks do not exercise every form or role.
