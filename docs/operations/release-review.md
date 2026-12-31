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
| Review and close | Follow-up work was spread across registers. | A review inbox tracks owners and due dates. A five-step month-end checklist records evidence. After independent review, a treasurer can seal completed months under [Executive review](../business/executive-review.md). |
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

## Latest local verification

### Go operations and Wanza schema repair

The seven [operator tools](../../tools/ops/README.md) passed Go tests, vet, two race-detector runs and builds for Linux, Windows and macOS. The 28 affected backend checks included delivery from a compiled Windows gateway to an isolated ERP. The disposable recovery drill matched 111 rows and one encrypted document and verified retrieval after sign-in. The operator tools extend the [feature roadmap](capability-review.md).

Sentinel found a retained Wanza API expecting `20261027_0001` and reporting an unknown revision. PostgreSQL already held `20261230_0001`. The application role lacked SELECT on `coop.alembic_version`. Restoring that read permission and replacing the stale backend image brought Sentinel, readiness and the database into agreement. No migration record was edited. The ledger balanced at ETB 5,241,568 per side and the audit check verified 2,652 records with zero external checkpoints.

For a similar alert, compare the deployed image with the migration head and verify the application role can read the single version row. Follow the [setup guide](setup.md) for migration and role provisioning. Keep the application role read-only on this table. Production probes reject absent, ambiguous and mismatched heads. The retained demo repair passed 19 focused checks. A fresh Wanza run now checks the reported schema before declaring success.

### Prior capability assessment

The [capability review](capability-review.md) covers implementation through `3ed9c9d`. The [milestone log](roadmap-progress.md) records the changes and follow-up checks through `df40930`. These results come from local runs with synthetic data.

| Check | Evidence | Scope |
|---|---|---|
| Backend | 583 passed earlier in the round, then 56 focused checks passed after later changes | The runs overlap. The full suite was not repeated at the final revision. |
| PostgreSQL | 13 passed | Disposable PostgreSQL 16 instance |
| Frontend | Production build and all 21 browser checks passed | Includes operational workflow setup, invoice review and historical replay using test fixtures |
| [Recovery rehearsal](setup.md#independent-database-and-vault-rehearsal) | 111 application rows and one encrypted document matched. Sign-in and authenticated retrieval succeeded. | Source stopped, separate PostgreSQL cluster and vault on the same host |
| Invoice recognition | Local image recognition passed through nginx | Human review of extracted fields is still required |

Before rollout, reconcile real opening balances, approve business rules, complete the independent security assessment and repeat recovery on the intended host. Record the parallel close and operational decision in the [launch checklist](../business/launch-checklist.md).

## Earlier verification evidence

- The general backend run passed 567 tests and exposed a contractor retention date mismatch. After the business-day correction, all ten tests in that module passed, including the original release deadline and early-release guard. The affected application, company and enterprise modules passed 29 tests in a separate run. Counts overlap.
- Thirteen PostgreSQL checks passed, including revoking a submitter’s permission before approval, independently restoring it and rejecting a duplicate decision. The production frontend built and all 17 browser tests passed on a fresh run. Alert delivery used a simulated receiver.
- The [recovery rehearsal](setup.md#independent-database-and-vault-rehearsal) restored a second PostgreSQL 16 cluster and a separate encrypted vault volume with the source stopped. The comparison matched 109 application rows and one document. Debits and credits were ETB 675.05 each, with 48 verified audit records and zero external checkpoints. The restarted API accepted sign-in and returned the expected document. The final local recovery phase took about 27 seconds after the dump and source shutdown. This small same-host exercise does not establish a deployment recovery target.

- The control release was tested in groups. Four backend groups passed 526 checks, with 34 additional ledger and PostgreSQL checks run separately. The final focused suite included four more cases for weekly liquidity, missed snapshots, strict authorization and linking an existing deposit. All nine executive tests passed. The final collection contained 564 cases. The groups were run across the implementation process, with affected tests rerun after changes.
- The [executive rehearsal](../business/executive-review.md) includes a 12-month model and a separate three-month API run. The PostgreSQL 18 checks covered upgrading, downgrading and upgrading again, referential integrity, member lifecycle and a direct insert into a sealed period. The deployment migration is `20261230_0001`.

- Before the dashboard redesign, 220 selected backend tests passed on SQLite and disposable PostgreSQL 18, including concurrent workflows. The selection does not cover every repository test. The updated income statement passed its focused test for date boundaries, daily amounts, grouped account totals and empty ranges.
- TypeScript and Vite built successfully. Fourteen Chrome tests passed against the built frontend with synthetic API responses, covering mobile navigation, Amharic sign-in, journal detail, sign-out, MFA challenge, unavailable profiles, 101-row export, role priorities, statement navigation, keyboard chart inspection, finish preferences, narrow screen layouts, and empty or negative values. Run `npm run build` then `npm run test:ui` in frontend.
- With Docker, Chrome and frontend dependencies installed, run `pwsh -NoProfile -File scripts/verify_release.ps1` from the root. It creates a temporary Compose project on loopback port 47592 with isolated data, then tears it down. PostgreSQL 16, migrations, the restricted API, Nginx and browser checks passed locally. Chrome visited 16 routes at 1440 px in light mode and 390 px in dark mode. The drill covered posting an imported credit once, document retrieval, conflicting reviews, duplicate rent payments, archived reports, journal trace, policy submission and a simulated year. The trial balance was ETB 675.05 on both sides with 47 verified audit records.
- The separate [Wanza rehearsal](../business/wanza-rehearsal.md) exercised the officer, treasurer, auditor, cashier and member workspaces. The two-year fixture balanced at ETB 5,241,568 per side with ETB 2,880,000 in share capital. A second database in the same cluster reproduced the totals and verified 2,646 audit records. No external audit checkpoints were verified. Recovery on the deployment host remains open.
- PowerShell and OpenSSL restored an encrypted PostgreSQL 18 archive to a fresh test database. All 50 audit records verified. Debits and credits were ETB 600 each. Missing key and checksum mismatch tests both stopped as expected. No audit checkpoints existed in either fixture. Bash scripts passed syntax checks only. No live records were migrated.

## Remaining release gates

- **Operations** — Rehearse the actual host configuration, rollback, monitored alerts and off-site restoration with realistic volumes and agreed recovery targets. Pin and review dependency versions and image digests. Test archive recovery on the chosen platform.
- **Security** — Obtain independent assessment and approval of the staff permission matrix. Rehearse key rotation, emergency access, recovery, log review and incident response. Verify every staff account has enrolled MFA.
- **Finance** — Approve grace periods, adjustments, exit calculations and close procedures. Reconcile migrated totals against signed ledgers. Exercise month-end activity at representative load with the cashier, treasurer and auditor.
- **Experience** — Obtain native-language and accessibility review. Test screen readers, interrupted requests, long Amharic names and printed multi-page statements. Route checks do not exercise every form or role.


## Record a deployment review

In **Enterprise → Operations**, enter a unique identifier combining build and destination, such as `pilot-east.1.2.0`. The register uses the identifier exactly as entered. Reopen it with the same spelling. Repeat the review for a new build or destination.

An administrator submits references to controlled evidence. An auditor checks each source and records a separate decision reference or returns the submission with a reason. Keep secrets and personal information out of the references. The register stores identifiers and decisions, without uploading evidence or verifying external signatures.

| Check | Evidence to inspect |
| --- | --- |
| Accounting tie-out | Signed opening and closing control totals by ledger and subledger, plus resolved differences |
| Business rules | Version of approved bylaws, thresholds, dates and role assignments |
| Independent security review | Assessment scope, report identifier and remediation retest |
| Target host recovery | Off-site restore on the destination, elapsed time, recovered cutoff and evidence reads |
| Parallel close | Side-by-side month-end reports and signed variance explanations |
| Operational acceptance | Named owner's authorization for this build, rollback plan and support handover |

The first five checks must have recorded acceptances before operational acceptance can be submitted or reviewed. Withdraw an obsolete prerequisite to invalidate the final review. Prior decisions remain in history. Refresh after a conflicting update. This workflow records decisions only. Deployment remains a separate operation.

See the [implementation estimates](roadmap-progress.md) for work that remains outside this review.
