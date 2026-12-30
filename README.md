# Ethiopian Women’s Cooperative ERP

A self-hosted workspace for cooperatives that manage member savings, rental income and capital projects in Ethiopian birr. Staff can follow a payment from the bank statement to a member record, see who needs to approve an expense and bring the supporting documents to a board meeting.

**Release status · Staging candidate** &nbsp; · &nbsp; [Owner’s guide](docs/business/owners-guide.md) &nbsp; · &nbsp; [Launch checklist](docs/business/launch-checklist.md) &nbsp; · &nbsp; [Installation](docs/operations/setup.md) &nbsp; · &nbsp; [All documentation](docs/README.md)

![Staff dashboard showing income, fund balances, pending decisions and recent entries](docs/assets/overview.png)

*Example workspace with synthetic data. The red trial balance warning illustrates an exception for staff to investigate.*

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

[Dark marble overview](docs/assets/overview-dark.png) · [Treasury dashboard in dark mode](docs/assets/treasury.png) · [Mobile dashboard](docs/assets/phone.png) · [See the review inbox](docs/assets/approvals.png) · [Explore a lease on mobile](docs/assets/leases-mobile.png) · [View sign-in](docs/assets/login.png)

## Enterprise desk

[Explore Wanza Cooperative across two years](docs/business/wanza-rehearsal.md). The isolated demo includes 48 members, 12 units, a construction project and 24 archived month ends. [View the floor plan](docs/assets/wanza-floor.png) or [inspect the quarterly cash plan](docs/assets/wanza-liquidity.png).

[Rehearse a purchase and review the accounting map](docs/business/enterprise-desk.md). Officers and treasurers can test budgets, commitments, equipment, invoices and settlements. Daily observations and collection scenarios support planning. The guide describes the pilot limits and remaining release checks.

## Executive review

[Run a board meeting or rehearse a fictional cooperative](docs/business/executive-review.md). Review weekly and monthly snapshots, trace ledger amounts, assign exceptions, compare fund balances, approve policy changes and test cash scenarios. A separate treasurer action seals completed months. The optional strict policy requires independent authorization for sensitive operations.

[Desktop board pack](docs/assets/executive-review.png) · [Mobile board pack](docs/assets/executive-phone.png)

## Reading the dashboard

Use the palette button next to the theme control to switch between copper marble and classic emerald. This browser remembers your finish separately from light, dark or system mode.

Choose a reporting period to compare revenue and expenses. Switch between running totals and bars for individual periods. Use the arrow keys or **View data** to inspect amounts, then open **Financial reports** for the same dates. Fund balances are current snapshots and stay independent of the income period.

The treasurer sees fund allocation first on desktop. Cashiers start with unmatched deposits, officers with members and auditors with the trial balance. Viewers see a limited portfolio summary. Members use their own portal.

## How a deposit becomes a member record

A cashier imports the day’s bank credits and checks the reference and amount. If two members have similar names, staff can leave the deposit unmatched and assign a follow-up. Once staff confirm the correct member and payment, they can check the receipt and statement against the original bank reference. The treasurer can review unresolved items before closing the month.

The interface includes English and Amharic language options, Ethiopian and Gregorian dates, and light and dark themes. Translation coverage and accessibility still require review with staff.

## Evaluating this release

The dashboard update passed **14 browser tests** and a focused income report test. The earlier release rehearsal covered **220 selected backend tests** and **14 screens at two viewport sizes**. The team also tested a duplicate rent payment and an encrypted database restore using synthetic records. [Read the results and limitations](docs/operations/release-review.md).

Before using real records, agree on financial policies, verify access for each role, reconcile opening balances and demonstrate recovery on the intended host. The [launch checklist](docs/business/launch-checklist.md) identifies who should approve each step.

## Running the software

Start with the [isolated rehearsal or local installation](docs/operations/setup.md). The web client uses React and TypeScript. Nginx serves it and forwards API requests to FastAPI. PostgreSQL stores business records, while the encrypted document vault uses a separate storage directory.

| Location | Contents |
| --- | --- |
| [frontend](frontend/) | Web application, shared controls, translations and browser tests |
| [backend](backend/) | API, business rules, database migrations and tests |
| [scripts](scripts/) | Backup, restoration and release rehearsal |
| [docker-compose.yml](docker-compose.yml) | Current local deployment configuration |
| [docs](docs/README.md) | Business guides, operations, engineering and archived plans |

**Keep private data out of this public repository.** Use fictional examples when reporting issues. See the [reporting guidance](.github/SECURITY.md) for sensitive concerns.
