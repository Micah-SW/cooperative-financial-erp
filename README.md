# Ethiopian Women’s Cooperative ERP

[![ERP tests](https://github.com/Micah-SW/cooperative-financial-erp/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/Micah-SW/cooperative-financial-erp/actions/workflows/tests.yml)
[![PostgreSQL checks](https://github.com/Micah-SW/cooperative-financial-erp/actions/workflows/postgres.yml/badge.svg?branch=main)](https://github.com/Micah-SW/cooperative-financial-erp/actions/workflows/postgres.yml)
[![Go operations](https://github.com/Micah-SW/cooperative-financial-erp/actions/workflows/operations.yml/badge.svg?branch=main)](https://github.com/Micah-SW/cooperative-financial-erp/actions/workflows/operations.yml)
[![Documentation checks](https://github.com/Micah-SW/cooperative-financial-erp/actions/workflows/docs.yml/badge.svg?branch=main)](https://github.com/Micah-SW/cooperative-financial-erp/actions/workflows/docs.yml)

A self-hosted ERP for Ethiopian cooperatives that collect member savings, rent commercial property and oversee construction. Follow a deposit from the bank statement to a member receipt, check what cash remains after commitments and bring the underlying entries to a board meeting. Accounts are kept in Ethiopian birr (ETB).

**Staging candidate** · [Owner’s guide](docs/business/owners-guide.md) · [Try the demo](#run-the-rehearsal) · [Launch checklist](docs/business/launch-checklist.md) · [Installation](docs/operations/setup.md) · [Documentation](docs/README.md)

## Product roadmap

**58.7% was the estimated feature completion rate for the original roadmap at the last assessment.** The team scored 46 planned capabilities from zero to four, earning 108 of 184 possible points. Partial implementations earn partial credit. This figure predates the seven Go tools below. It measures planned functionality only. Test results appear in [Automated checks](#automated-checks), and deployment approval follows the [launch checklist](docs/business/launch-checklist.md).

| Roadmap phase | Available today | Still planned or awaiting validation |
|---|---|---|
| Enterprise foundation | Accounting controls, budgets, commitments, assets, cashier close and historical imports | Reconcile legacy loans and member histories, extend spending controls and verify off-site recovery |
| Intelligence foundation | Forecast comparisons, bank matching, board reports and live monitoring | Validate forecasts against real records and measure matching accuracy across banks |
| Competitive differentiation | Cash simulations, construction progress, property layouts, decision tracking and transaction links | Model complex project schedules, process multilingual documents and expand historical replay |
| Enterprise experience | Auditor workflows, partner links, member appointments and offline branch requests | Persistent partner accounts, technician attachment sync and branch-wide data isolation |
| Advanced intelligence | Experimental neural benchmarks, service interval estimates and structured reporting questions | Validate models on operational data, optimize project portfolios and certify additional integrations |

[Explore all 46 capabilities and their remaining work](docs/operations/capability-review.md) · [Review implementation milestones](docs/operations/roadmap-progress.md)

## Workflows to try

| Team | What to try in the pilot |
|---|---|
| Finance | Import a supported credit-only ETB camt.053 statement, review suggested member matches and trace a posted entry back to related records. |
| Managers and board | Compare forecasts with actual results, review a project against its schedule and revisit the alternatives recorded for a decision. |
| Operations | Extract invoice details locally from an English-language image, check the draft and route an operational request through two to six independent reviewers. These reviews cannot authorize spending. |
| Member and property services | Book appointments, follow up on expiring identity documents and share time-limited statements with individual tenants or contractors. |

[Run a pilot review](docs/business/enterprise-desk.md) · [See milestone results](docs/operations/roadmap-progress.md) · [Check release evidence](docs/operations/release-review.md)

## Copper marble gallery

| White marble | Charcoal marble |
| --- | --- |
| [![Light dashboard with copper veining, income trends and current funds](docs/assets/overview.png)](docs/assets/overview.png) | [![Dark dashboard with copper accents, ledger totals and review tasks](docs/assets/overview-dark.png)](docs/assets/overview-dark.png) |

Select either screenshot to inspect it at full size. These training screens use fictional data and deliberately show a trial balance warning. The Wanza rehearsal below uses a separate, balanced ledger.

Use the palette button beside the theme control to choose **Copper marble** or **Classic emerald**. The browser remembers that choice separately from light, dark or system mode.

| Treasury on a phone | Board review on a phone |
| --- | --- |
| <a href="docs/assets/phone.png"><img src="docs/assets/phone.png" width="245" alt="Mobile treasury dashboard in charcoal marble"></a> | <a href="docs/assets/executive-phone.png"><img src="docs/assets/executive-phone.png" width="245" alt="Mobile executive review and board reporting"></a> |

[Sign-in](docs/assets/login.png) · [Treasury](docs/assets/treasury.png) · [Review inbox](docs/assets/approvals.png) · [Mobile leases](docs/assets/leases-mobile.png) · [Desktop board pack](docs/assets/executive-review.png)

## What a manager can review

| Business question | Where to look | What to do |
| --- | --- | --- |
| Which members have paid? | Members and contributions | Review schedules, verified payments, receipts, statements and outstanding cycles. |
| Which deposits need attention? | Bank reconciliation | Import credits, correct rows, review suggested matches and assign exceptions. |
| Who is responsible for a decision? | Approvals | Assign a reviewer, set a deadline and track supporting evidence through month-end. |
| Can a fund cover this expense? | Funds and expenses | Check balances and review vouchers before authorizing spending. |
| What do tenants owe? | Properties and leases | Review occupancy, invoices, rent payments, deposits and maintenance work. |
| What can a contractor be paid? | Capital projects | Check budgets, certified milestones, payments and retention dates. |
| What did the board decide? | Governance and vault | Record meetings and votes, manage supporting documents and publish approved records. |
| Can a figure be explained? | Reports and audit trail | Review period activity, journal entries and recorded actions. |

## A working example with two years of records

[Wanza Cooperative](docs/business/wanza-rehearsal.md) is a fictional Addis Ababa cooperative with 48 members, 10 active leases and an annex project. Its 24 monthly reports cover 1,090 member payments, 62 missed installments, 238 rental payments and 95 expense vouchers.

| Property and maintenance | 13-week cash plan |
| --- | --- |
| [![Wanza floor plan with selectable shop units across two floors](docs/assets/wanza-floor.png)](docs/assets/wanza-floor.png) | [![Weekly cash projection with incoming collections and outgoing payments](docs/assets/wanza-liquidity.png)](docs/assets/wanza-liquidity.png) |
| Select one of 12 units and review its lease and maintenance work. | Change collection assumptions to see when cash could run short. |

**Can Wanza afford another repair?** Start with ETB 4,136,832 in closing cash. Deduct ETB 93,500 in trade payables and ETB 57,500 in open purchase commitments. That leaves **ETB 3,985,832** before other obligations and fund restrictions. The treasurer still needs to check the facilities budget and the timing of collections.

1. **Officer** — [Propose a purchase](docs/business/enterprise-desk.md) against a budget and attach evidence.
2. **Treasurer** — Review the proposal, check cash requirements and follow the approved invoice through settlement.
3. **Auditor** — [Trace the posting](docs/business/executive-review.md) to the decision and supporting records, then download the period’s audit pack.

Historical approvals are simulated. The rehearsal demonstrates how the records fit together. It cannot establish that real reviewers performed those checks.

## Enterprise desk

Track branch allocations, commitments, supplier bills, receivables and fixed assets. Staff can review member requests and issue time-limited response links to tenants, contractors and technicians.

[Rehearse a purchase and review the accounting map](docs/business/enterprise-desk.md). Officers and treasurers can test budgets, commitments, equipment, invoices and settlements. Daily observations and collection scenarios support planning. The guide describes the pilot limits and remaining release checks. The [46-capability review](docs/operations/capability-review.md) tracks implementation separately from operational acceptance.

## Executive review

[Run a board meeting or rehearse a fictional cooperative](docs/business/executive-review.md). Review weekly and monthly snapshots, trace ledger amounts, assign exceptions, compare fund balances, approve policy changes and test cash scenarios. A separate treasurer action seals completed months. The optional strict policy requires independent authorization for sensitive operations.

## Reading the dashboard

Choose a reporting period to compare revenue and expenses. Switch between running totals and bars for individual periods. Use the arrow keys or **View data** to inspect amounts, then open **Financial reports** for the same dates. Fund balances are current snapshots and stay independent of the income period.

The treasurer sees fund allocation first on desktop. Cashiers start with unmatched deposits, officers with members and auditors with the trial balance. Viewers see a limited portfolio summary. Members use their own portal.

## How a deposit becomes a member record

A cashier imports the day’s bank credits and checks the reference and amount. If two members have similar names, staff can leave the deposit unmatched and assign a follow-up. Once staff confirm the correct member and payment, they can check the receipt and statement against the original bank reference. The treasurer can review unresolved items before closing the month.

The interface includes English and Amharic language options, Ethiopian and Gregorian dates, and light and dark themes. Translation coverage and accessibility still require review with staff.

## Run the rehearsal

From the repository root on Windows, use Docker Desktop with Compose, PowerShell 7.2 or newer, Node.js with npm and Chrome. Keep port 47593 free.

```powershell
npm ci --prefix frontend
pwsh -NoProfile -File scripts/wanza.ps1 -CheckBrowser
```

The launcher creates an isolated database, loads fictional records, checks the ledger and audit trail, restores a copy and opens five role workspaces in Chrome. It removes the temporary project on exit. Add `-Keep` to explore the demo afterward. Follow the [Wanza guide](docs/business/wanza-rehearsal.md) for local sign-in and cleanup.

## Seven new Go tools

The [operator guide](tools/ops/README.md) covers installation, commands and limits. The ERP runs independently of these tools. Use `erp help` for the combined CLI or run each tool separately.

| Tool | What it does | Evidence from this round |
|---|---|---|
| **ERP Sentinel** | Checks API health, database access, schema version, disk space and optional vault and backup paths | Detected a stale demo backend and missing read access to the migration record. After repair, the API and database agreed on revision `20261230_0001`. |
| **Vault Guardian** | Checks archive digests and runs a separate synthetic recovery drill | Restored 111 rows and one encrypted document on a second cluster on the same host. Sign-in and authenticated download succeeded. |
| **Ledger Inspector** | Checks journal balance and audit link continuity from a read-only export | Matched 1,475 entries, 4,040 lines and ETB 5,241,568 per side against PostgreSQL. |
| **ERP CLI** | Provides one entry point for operators and local diagnostics | Built standalone Windows executables and verified the command dispatcher. |
| **Simulation Engine** | Models 13 weeks of cash, delayed collections and project overruns | Ran 100,000 synthetic trials. A fixed seed reproduced the same results across worker counts. |
| **Live Operations Monitor** | Displays recent latency, incidents and recoveries in a terminal | Captured the schema alert on consecutive live probes. |
| **Offline Branch Gateway** | Encrypts operational requests locally and syncs them to independent reviewers | Verified delivery from a Windows client to a temporary ERP. Tested lost connections, duplicate retries and changed assignments. |

The gateway requires an approved branch assignment and an authenticated officer to synchronize. Approval decisions, payments and permission changes stay online.

## Automated checks

See the [contributor guide](.github/CONTRIBUTING.md) for local commands and the [security policy](.github/SECURITY.md) for private reports. All four workflows run on pushes to `main` and pull requests targeting `main`. Contributors can open **Checks** on a pull request and expand a failed step to see the command and error. Maintainers can also select **Run workflow** from each workflow page.

| Check | What it verifies |
| --- | --- |
| [API and business rules](.github/workflows/tests.yml) | Selected Python 3.11 regression tests cover sign-in, member records, ledger entries, audit history, reporting, scenarios, enterprise workflows and release review. |
| [Go operations](.github/workflows/operations.yml) | Checks formatting, vet, race tests, Linux, Windows and macOS builds and a branch delivery to a disposable ERP. |
| [Documentation checks](.github/workflows/docs.yml) | A [standalone Go utility](tools/doccheck/) checks local links and image paths. The main ERP runs without the Go toolchain. |
| [Production build and browser tests](.github/workflows/tests.yml) | Node.js 22 builds the TypeScript client. Playwright then checks the built app in Chromium using synthetic API responses. |
| [PostgreSQL checks](.github/workflows/postgres.yml) | A disposable PostgreSQL 16 instance exercises migration upgrades and downgrades, database triggers and the member lifecycle. Skipped integration tests fail the check. |

Weekly [Dependabot checks](.github/dependabot.yml) propose updates for Actions, npm, Python and Docker. Review the changes and test results before merging.

The jobs need no deployment secrets. When reproducing the database checks locally, use a dedicated, disposable test database. The migration tests **remove and recreate tables**. The automated checks cover selected suites. Run the [Wanza rehearsal](#run-the-rehearsal) separately to exercise the full application and database restore.

## Evaluating this release

Local verification for the Go tools included two race-detector passes, Linux, Windows and macOS builds, and 28 affected backend tests. After the Wanza repair, 19 targeted health and migration checks passed and the ERP verified all 2,652 audit records in the running demo.

Earlier local checks passed 56 focused backend tests, 13 PostgreSQL tests, 21 browser tests and the production build. A disposable recovery rehearsal restored 111 application rows and one encrypted document to a separate cluster and vault on the same host. An authenticated download confirmed the document was readable.

The separate two-year Wanza rehearsal verified 2,646 audit records and equal debit and credit totals of ETB 5,241,568. The restored database passed the same checks in the same PostgreSQL cluster. [Review the release findings and remaining checks](docs/operations/release-review.md).

Before using real records, obtain accountant approval for policies and opening balances, verify identity links and role permissions, run a parallel close and complete an independent security assessment. Demonstrate recovery of the database, vault, keys and configuration on the intended host. Record the final decision in the [launch checklist](docs/business/launch-checklist.md).

## Running the software

Start with the [isolated rehearsal or local installation](docs/operations/setup.md). The web client uses React and TypeScript. Nginx serves it and forwards API requests to FastAPI. PostgreSQL stores business records, while the encrypted document vault uses a separate storage directory.

| Location | Contents |
| --- | --- |
| [frontend](frontend/) | Web application, shared controls, translations and browser tests |
| [backend](backend/) | API, business rules, database migrations and tests |
| [tools/ops](tools/ops/) | Go operator tools, example simulation plan and read-only ledger export |
| [scripts](scripts/) | Backup, restoration and release rehearsal |
| [docker-compose.yml](docker-compose.yml) | Current local deployment configuration |
| [docs](docs/README.md) | Business guides, operations, engineering and archived plans |

**Keep private data out of this public repository.** Use fictional examples when reporting issues. See the [reporting guidance](.github/SECURITY.md) for sensitive concerns.
Copyright © 2026 Mikiyas Getnet. Licensed under AGPL-3.0.
