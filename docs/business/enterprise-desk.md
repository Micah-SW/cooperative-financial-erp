# Enterprise desk

Open **Governance & audit → Enterprise desk**. This is a pilot workspace for one cooperative. Use a disposable company until the accountant has signed off the account mapping and the cooperative has completed a parallel close.

[Desktop preview](../assets/enterprise-desk.png) · [Phone preview](../assets/enterprise-phone.png)

## Rehearse a purchase

1. As an officer, submit a branch, then a department linked to that approved branch. Ask a separate treasurer to decide each request. In the register, search for “pending” and expand a proposal to see its evidence and terms.
2. Submit a calendar budget of ETB 10,000 for that department. Against the approved budget, reserve ETB 3,000 as a commitment. The budget has ETB 7,000 remaining. Neither step posts a journal.
3. Submit a bill of ETB 2,000 against the commitment. When approved, the commitment has ETB 1,000 left. The bill adds ETB 2,000 to trade payables. The combined obligation stays at ETB 3,000.
4. Record a settlement of ETB 500 against the bill with the bank and a unique payment reference. Approval records cash already moved by the bank. It cannot instruct the bank to move money. Check the bank statement before approving. The bill now has ETB 1,500 outstanding.
5. Follow **Trace journal** to see the source, approvers and linked evidence. Use Executive review for the board statements, exception assignment and auditor pack. Legacy operational reports may have narrower coverage.
6. To correct an eligible posting, propose a full reversal with a new reference, the original amount, the current date and the reason. Reverse settlements first. Both decisions remain visible. Correct scheduled bills newest first in open periods. The original schedule generates a replacement reference. For equipment scrapped without proceeds, use Retirement with original cost and accumulated depreciation. Post earlier depreciation first. Approval removes asset cost and accumulated depreciation and charges remaining value to 5040. Outstanding payables remain due. Sale proceeds and opening balance corrections require separate handling.

Turn on **Require budget** in the independently approved business rules to require a budget ancestor on new trade bills, equipment, commitments and subscriptions. Subscriptions reserve the scheduled total. Other modules retain their own controls. Trade activity is unallocated. Do not also record the same economic event through expenses, contributions, leases, bank suspense or a manual journal.

## Posting map

| Record | Debit | Credit | When |
| --- | --- | --- | --- |
| Opening cash | 1010 | 3090 | Empty books only, one bank |
| Bill | 5020 | 2020 | Treasury approval |
| Trade invoice | 1020 | 4030 | Treasury approval |
| Equipment | 1060 | 2020 | Treasury approval |
| Monthly depreciation | 5030 | 1065 | Each approved month-end installment |
| Pay supplier | 2020 | 1010 | Approved settlement |
| Collect invoice | 1010 | 1020 | Approved settlement |

Check these reserved account codes before enabling the register on an existing chart. Monthly depreciation starts at the end of the acquisition month. The final charge absorbs any leftover cents above the residual value. Subscriptions propose the next due bill using the original day or the last available day of a shorter month. Review outstanding drafts before locking a period. The browser can read English invoice images, pasted text and UBL Invoice 2 XML. For XML it checks the ETB line sum and requires the payable and tax-inclusive amounts to match. Confirm the vendor, tax and original evidence manually. This is not a fiscal submission connector.

## Daily work

- **Cashier** records opening float, physical receipts and payments, then counted cash. One count closes that account’s drawer for the local day. This is an independent manual cashbook. Treasury can reconcile counted movements in the Drawer tab. Variances appear in Outlook for 30 days.
- **Officer and administrator** can assign requests. Each recipient can submit one reply. Administrators and officers can read every request, so keep sensitive documents in the vault. Only membership requests may go to members.
- **Auditor** can inspect balances, signals, posting decisions, drawers and account readiness. Review signals identify items for investigation. Equal voucher amounts and grouped spending can have legitimate explanations.
- **Operations** shows latest archive, close and policy dates, plus counts for MFA gaps and incomplete addresses. A date alone cannot verify service uptime or backup recovery.

## Interpret the figures

Cash is the signed balance of 1010. The planning amount subtracts outstanding trade payables and unconverted commitments. It excludes collections, unopened subscriptions and other liabilities. It does not identify unrestricted money. Check fund balances and bank availability separately.

The monthly chart omits the opening month and the current incomplete month. Missing activity inside the time series contributes zero. The main estimate uses the average of the latest three completed months. Mean absolute error is the average size of prior misses in ETB. At 24 months the desk compares a seasonal estimate with the trailing average over the same 12 months. At 48 or more consecutive months of recorded activity in the displayed model window, a small local neural network trains on earlier normalized movements and scores the final 12 months. Its score is experimental. It never selects a forecast or authorizes a transaction. No model data leaves the application.

Run **Scenarios** with a collection probability and proposed spend. Each unpaid invoice either arrives in full or is delayed. The same inputs produce the same 1,000 trials. Common shocks, partial receipts and payment dates are outside this calculation. The range describes the assumptions you supplied. Replay shows up to 90 daily observations captured while the archive worker ran. It cannot reconstruct days before activation.


## New controls and workspaces

**Setup** displays branches and departments, current budget capacity, upcoming management decisions and their outcomes. Department budgets roll up to the parent branch. Branch accounting is an organizational view inside a single cooperative. The current permission model is company-wide.

**Access review** is an optional business rule. An administrator requests a privileged account change. A different treasurer reviews the details in Setup. The administrator then retries the same request that day. The authorization is single-use and excludes passwords. Confirm separate working administrator and treasurer accounts before enabling it. Deactivation remains available in emergencies.

**Identity evidence** can be required before staff verify a pending application. Members upload documents from their own portal. A reviewer opens the linked files from Executive review → Members. A file's presence does not establish that it is genuine or current. Review it manually. A member can also submit a payment dispute, request a statement or seek a profile correction. A staff reply has no posting authority.

**History import** accepts CSV with member, date, refundable, operating and reference columns. Preview the import using an independent source total. Only active existing members and open periods are supported. The treasurer's approval repeats validation and posts the batch atomically. Do not use this to import an amount already included in opening cash. Use the ordinary controlled correction workflow for an error after posting.

**Routing** assigns new exception items to a named reviewer and sets a due date. The worker considers up to 100 unsaved items per run. Reviewed items stay with their existing owner. Operations shows the latest daily ledger, audit and record-quality checks. The diagnostic export contains aggregate figures. Only administrators and auditors can retrieve it.

**Liquidity** combines approved trade activity, open rent invoices, estimated future rent, approved expenses, outstanding approved settlements and retentions into a 13-week projection. Apply delays, collection and vacancy assumptions, a cash buffer and proposed spend. Upcoming subscription drafts, future dues, unrecorded obligations and unapproved costs are outside this plan. Reserve and liability balances are displayed for consideration. They are not automatically deducted.

**Sites** lets office staff place units on a 12 × 20 schematic grid by property and floor. The system rejects overlaps and stale edits. A survey records physical progress, cost to finish and a certificate reference. The forecast is spending to date plus the estimate to finish. A survey cannot authorize payment.

**Field work** supports a narrowly scoped exchange with a tenant, technician or contractor. Office staff request access against a single active lease, work order or contract. Treasury issues a private 48-hour link. Anyone holding that link can read the request and submit one reply. Verify the recipient outside the application, share it privately and revoke it promptly if misdirected. Replies do not change operational or financial status. On loopback, test links only in another browser on the same computer.

**Reports** supports an explicit vocabulary of metrics and time periods, including “What was revenue last year?” and “Show balance sheet last quarter”. It produces a live ledger answer with a JSON export and print option. Monthly replay reads the saved reports. It does not rebuild an entire historical database. See the [two-year rehearsal](wanza-rehearsal.md).

## Reconcile a drawer

1. The cashier records a float, each receipt and payment, then a physical count. The business day uses Addis Ababa time. A count closes that cashier’s drawer even when there is a variance.
2. The treasurer opens **Enterprise desk → Drawer** and selects the business day. Compare the original receipt or voucher with the posting before selecting a cash line. An equal amount alone cannot establish a match.
3. Enter the evidence reference and choose **Match cash line**. For a split receipt or grouped posting, open **Split or group cash movements** and select both sides. Each group must use one cashier, one day and one direction. Combined amounts must agree exactly. Only unused, unreversed lines on account 1010 qualify. Bank-tagged lines and the treasurer’s own postings are excluded. Floats and counts remain separate from journal matching.
4. For an incorrect match, enter the reason and choose **Release match**. Auditors can inspect previous reviews, including timestamps, reviewer IDs and journal references. Releasing any movement releases the full group. A reversal flags the entire group for review. Sealed periods are read-only.

These reviews never post or reverse money. Investigate variances, missing counts and unmatched lines before sealing a month. The seal does not enforce this manual step. Transfers involving different days, cashiers or bank-tagged deposits require separate investigation.

## Historical journal cutover

An officer selects **Setup → Historical financial records → Balanced journals**. Export the CSV template and keep a signed source report. One batch accepts 100 lines and one active bank. All dates must be in open periods through today. Repeat the date and description on every line of the same source reference.

```csv
reference,date,description,account,debit,credit
R-001,2025-04-01,Historical shop rent,1010,400.25,0
R-001,2025-04-01,Historical shop rent,4020,0,400.25
```

Enter 400.25 as the source debit total for this example. Validate, inspect the rows and submit. A treasurer compares the batch with the signed report before posting. Follow each **Trace** link and reconcile the trial balance. Each journal reference must be unique across historical journal imports. Cross-check bank and opening records manually to avoid overlapping imports. Declined batch references remain reserved.

Use general journals only for ledger activity on bank/cash, suspense, operating income, rental income and operating expense. This route does not create invoices, individual rent receipts, loans, member savings or fixed asset records. Use contribution history when importing actual member payments.

### Unpaid trade items

For invoices and bills still outstanding in full, choose the appropriate import type. Enter one source document per line. The final column holds an approved budget reference for bills where required. Leave it empty for customer invoices.

```csv
reference,date,due,description,amount,budget
SUP-001,2025-04-01,2025-05-01,Unpaid cleaning service,250.00,FAC-25
```

The approval creates a trade record and the original cost or income posting for each document. Cash changes later through settlement. Confirm dates, budget capacity and amounts before approving. Exclude previously posted costs or income, partially settled items and balances already included in opening journals. These batches require both historical import and trade permissions.

## Individual permissions

In **Setup → Individual permissions**, an administrator can restrict officer submissions for trade or history, cashier drawer recording, or treasurer review of trade, history posting, drawer matching or period closing. Restoring a restricted action requires a separate administrator or treasurer after an administrator requests restoration. Nobody can restore their own access. Restrictions apply to these actions only. They never grant a role, restrict equivalent activity in unrelated modules or replace account suspension.

## Remaining release work

| Phase | What still needs acceptance or implementation |
| --- | --- |
| I | Full legacy member, loan and subledger cutover, permission controls beyond the seven covered actions, correction of depreciated or scheduled items, cross-day cash reconciliation and deployment-host recovery |
| II | Reconcile remaining report definitions, validate matching on real bank statements, handle gaps in source history and validate delivery with the cooperative’s monitoring service |
| III | Validate scenarios against observed cooperative outcomes, validate multilingual and multipage scans, expand equipment lifecycle and project change-order controls, support deeper point-in-time replay |
| IV | Long-lived external identities and authenticated partner accounts, dedicated developer role, full workflow transitions, branch-level access boundaries and commercial multi-organization isolation |
| V | Validate forecasting and maintenance estimates on representative records, select optimization targets and integrate certified third-party services. The conversational assistant remains deferred. |

Before live use, test large registers, review access, verify reporting in both languages, complete independent security review, recover the vault and database on the target host and obtain business-owner approval.


## Bank statement exchange

Select an active account before choosing a camt.053 XML file. The importer accepts one UTF-8 ETB account statement with an exact account identifier, booked opening and closing balances (OPBD and CLBD), chronological booking dates, and up to 2,000 positive individual booked credits. Use one bank reference per entry. The upload must fit within 2 MB.

Mixed debit statements, reversals, batches of transactions inside an entry, missing references, and differences in the closing balance require reconciliation outside this importer. Never remove debits to make a bank statement pass. Request a supported extract or use the separate CSV credit workflow. The XML adapter supports a subset of the format. It has been exercised with synthetic statements only.

Import creates items for human review. A suggestion score expresses a rule match. It does not authorize a payment. Shared names, phone numbers or conflicting identities require investigation. The history rule looks for three distinct earlier confirmed days with the same account, amount and normalized narrative in the recent history window.


## Run a pilot review

| Task | Where to work | What to verify |
| --- | --- | --- |
| Prepare the cooperative | Setup → Organization setup | Check the nine indicators against signed records. The fiscal start is descriptive. Report calendars stay unchanged. |
| Assign responsibilities | Setup → Positions and reporting lines | Assign the supervisor before the employee. Position changes leave account privileges unchanged. |
| Set a review path | Setup → Operational review workflows | An administrator names two to six separate reviewers. A different person submits a case. Retirement stops new submissions. Existing cases retain their stages. |
| Revise a budget | Register → Revision | Select the current budget and enter the full replacement ceiling. Treasury must approve on the same business day. A later proposal may be needed if the ceiling or reservations change. |
| Check invoices | Register → Read an invoice | Read a clear English PNG or JPEG, text or UBL file locally. Compare every digit and confirm supplier, tax and currency before submitting. A confidence score cannot verify a supplier. |
| Reconcile trading parties | Register → Customer and supplier statements | Use consistent party codes. Exact labels group approved records by side. Match the aging total to the remaining balance and inspect each payment reference. Unnamed items stay separate. |
| Review an older balance | Replay → Compare ledger balances | Compare two day-ends. Recorded mode uses posting timestamps. Restated mode includes later postings effective by each cutoff. Investigate any debit less credit difference. |
| Explain a change | Reports → Ask the ledger | Try “Compare expenses 2025-12 with 2025-11”. The movements explain the arithmetic. Review source documents to establish the business cause. |
| Follow the evidence | Executive review → Trace | Adjust the link depth, select a related trade record and open its journal. A partial graph includes at most 80 approved records. |
| Investigate a finding | Findings | The auditor assigns a finding. The owner responds with evidence. The auditor returns the response or verifies the correction. |
| Inspect operations | Operations | Review duplicate groups, worker delays and outstanding evidence. The deployment checklist requires a separate auditor to record review decisions. |

## Interpret models conservatively

**Liquidity** uses a trailing three-month baseline. The historical range uses the largest observed absolute error from six to twelve prior comparisons. Missing activity can suppress a forecast. The range has no guaranteed probability of containing the next result.

**Scenarios** compares existing obligations with one proposed payment over 13 weeks. Model protected amounts in the buffer. The earliest feasible week considers all week-end balances under the maximum selected delay and overrun. Check intraweek obligations and cash restrictions separately. A displayed trial percentage describes the assumptions selected by the operator.

**Sites** shows full unit invoice history, service intervals and project performance. Repeat service requires four distinct dates within a category and no open job in that category. A service date is a planning prompt. Project schedule variance uses a linear baseline where the saved survey includes both start and target dates.

## Member and partner service

Members can update identity dates and book one upcoming appointment in a half-hour slot. The cooperative's renewal notice period controls the identity reminder. Staff can cancel a visit or record completion once the appointment begins. A cancelled slot must be offered again.

For partner links, include a financial statement only when needed. Check the intended recipient and record before a separate treasurer issues the link. The link is a bearer credential and closes after a reply or expiry. A technician's inspection outcome is a report for staff review. It does not close the underlying work order.

See the [capability review](../operations/capability-review.md) for the remaining work and [release review](../operations/release-review.md) for deployment evidence.
