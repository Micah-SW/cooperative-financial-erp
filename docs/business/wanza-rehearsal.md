# Wanza Cooperative rehearsal

Wanza is a fictional operation in Addis Ababa. It demonstrates how an office can follow a member payment through to the ledger, manage commercial space, supervise an annex project and plan the next quarter. All participants, identifiers, suppliers and transactions are fabricated. Use fictional information throughout this environment.

## Run a full rehearsal

From the project root, with Docker Desktop, PowerShell 7.2 or newer, Chrome and frontend dependencies installed, run the following command in a separate PowerShell process.

```powershell
pwsh -NoProfile -File scripts/wanza.ps1 -CheckBrowser
```

The launcher creates a random Compose project with isolated volumes and an independent PostgreSQL database called `wanza_disposable`. The fixture refuses any other database name or an existing member, bank, lease property, project, schedule, expense or journal register. The normal backend image excludes the fixture. The launcher loads the records before the archive worker starts.

The command checks the audit trail and ledger, restores a dump into another database, verifies the restored books and visits five workspaces in Chrome. Omitting `-CheckBrowser` skips the browser portion. The default command removes the temporary project on exit. No live company credentials are required.

On Windows, add `-Keep` to retain the demo at [the local login](http://127.0.0.1:47593/login). Keep port 47593 free. The launcher reports a unique folder in the current user's Local AppData and writes Windows-encrypted credentials for the administrator and sample officer. The five fictional non-admin accounts share a rehearsal password. Keep this project on loopback and separate from real data. Use the printed Docker stop command when finished.

## Walk through the business

| Account | What to try | Expected evidence |
| --- | --- | --- |
| demoofficer | Open Enterprise desk → Sites, change floors and select a unit. Propose a repair bill against the facilities budget. | Two floors, 12 units, 10 active leases and two open maintenance jobs. The new proposal waits for review. |
| demotreasurer | Review an officer proposal in Register. Inspect Liquidity and vary collections or delay. | The weekly view separates receipts and payments. A posted bill increases obligations before cash moves. |
| demoauditor | Open Operations, then Executive review → Trace. Download an auditor pack for one completed month. | The register, posting, approvals and evidence can be followed without posting authority. |
| democashier | Record an opening float, several movements and a physical count. | Variance is visible. Repeating a reference or recording another movement after the count is blocked. |
| demomember | Open My portal, check scheduled shortfall, submit a statement inquiry and attach a fictional identity document. | Staff can reply in Enterprise desk → Setup. Members see only their own service requests. |
| admin | Review Setup, choose an owner for overdue leases and configure due days. | Existing ownership is preserved. New eligible exceptions are assigned on the next worker cycle. |

## Baseline

The generator uses a fixed random seed and the preceding 24 complete calendar months. Dates and generated IDs change with the run. It uses 48 active members with 12 shares each valued at ETB 5,000. Opening capital is ETB 2,880,000. Contributions split ETB 300 to refundable liabilities and ETB 50 to operating income.

| Measure | Baseline |
| --- | ---: |
| Scheduled member payments | 1,152 |
| Recorded member payments | 1,090 |
| Missed installments | 62 |
| Rent invoices | 240 |
| Rental payments, including a partial payment | 238 |
| Expense vouchers | 95 |
| Archived month-end reports | 24 |
| Closing cash before current-period trade activity | ETB 4,136,832 |
| Current-period supplier bill and equipment payable | ETB 93,500 |
| Trade receivables | ETB 23,500 |
| Unconverted purchase commitment | ETB 57,500 |
| Cash after trade payables and commitments | ETB 3,985,832 |

The fixture uses normal ledger posting and receipt services. It constructs historical operational records and approval fields directly. The audit timestamps represent data generation. The records demonstrate data consistency, and cannot prove that real people performed historical reviews. The current-period branch, department, allocation, asset, invoices, commitment, subscription and decision use the officer and treasurer register workflow.

The opening month contains share capital and is excluded from operating forecasts. This leaves 23 comparable monthly observations. Neither a 24-month seasonal comparison nor the experimental 48-month neural benchmark should appear yet. The application must not invent extra observations to activate them.

## Before operational use

Staff should rehearse an interrupted import, a payment correction, disputed identity evidence and a late supplier invoice before attempting a parallel close. A database restore inside the disposable cluster tests database recoverability only. Separately recover vault files, deployment settings and encryption keys on the intended host. Record an independent security review, accountant acceptance and an owner decision before go-live.
