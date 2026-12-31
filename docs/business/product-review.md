# Ethiopian Women’s Cooperative ERP
## Product capabilities, operating limits and investment priorities

**Decision brief for the owner, board and implementation team**

This is the baseline assessment of Git revision `1eab61e` before the financial control changes. For current coverage and remaining gaps, see the [46-capability assessment](../operations/capability-review.md). To rehearse a board meeting, use the [executive guide](executive-review.md).

[Overview](#1-what-the-product-does) · [Workflow inventory](#2-workflow-inventory) · [Roles](#3-who-uses-it) · [Risks](#4-where-to-be-careful) · [Roadmap](#5-what-to-build-next) · [Research](#6-what-to-research) · [Acceptance](#7-how-to-decide-whether-to-launch)

## 1. What the product does

The ERP connects three parts of a cooperative’s work. It records what belongs to members, what the cooperative earns and spends, and how shared property and construction projects are managed. The same system holds meeting decisions, supporting documents and a history of actions.

Its strongest use case is a cooperative managing regular member collections alongside rental properties and a capital project. An owner can review income, see who owes money, identify decisions waiting for staff and ask for supporting evidence. Several steps still require a technical operator or an agreed manual procedure.

**Recommendation.** Approve a controlled pilot using synthetic or appropriately prepared test records. Keep the existing books authoritative until the cooperative can complete a parallel close, trace balances to their sources, restore the records and sign off on every material difference.

![Executive dashboard using fictional records](../assets/overview.png)

[Dark dashboard](../assets/overview-dark.png) · [Treasury](../assets/treasury.png) · [Phone](../assets/phone.png)

### Four distinctions every manager should know

- **Recorded and verified are different states.** A contribution can exist before its journal entry. A printed acknowledgment alone does not establish that the money was posted.
- **Collections and income differ.** Member-refundable amounts and tenant deposits have different ledger treatment from operating income and rent. The dashboard’s income chart does not represent all bank activity.
- **Approval and payment are separate events.** An approved request is evidence of a decision. Payment still needs its own business record, bank evidence and posting.
- **A balanced ledger has a limited meaning.** Equal debits and credits cannot tell you whether the right member, property, fund or date was used. Compare the ledger with independent records.

### Three examples to demonstrate

**A member deposits ETB 350.** Under the current example split, staff record ETB 300 as refundable and ETB 50 as operating. Verification debits the bank control for ETB 350, credits the member control for ETB 300 and credits operating income for ETB 50. The manager should see ETB 50 in income and be able to trace the other ETB 300 to that member. Confirm the amounts and treatment with the cooperative before configuration.

**A tenant pays ETB 100 against a larger invoice.** Record a partial payment, confirm the remaining amount and check the rental income line. Watch what happens when the same reference is submitted twice. A separate security deposit should remain visible as a liability. A rent collection entered through a different screen requires a separate duplicate check.

**An officer records an exit.** Staff select the reason and can include an explicitly calculated settlement request. A failed request rolls back the combined operation. An accepted request still needs approval, payment and confirmation that the member balance and fund records agree. This is a priority gap in the browser workflow.

## 2. Workflow inventory

**Screen** means I found a browser workflow and supporting code. **Service** means an API or operator command exists, but I did not find a complete staff-facing path. **Partial** flags a consequential gap. These labels describe implementation coverage. They do not certify business acceptance.

### Membership and collections

| Area | Available today | Limits and next step |
| --- | --- | --- |
| Member register · Screen | Register members, search and filter the directory, open individual records and export across pages to CSV. Review status, share information, contributions and statements. | Establish a controlled process for duplicate members, historical corrections, bulk migration and approval of sensitive profile changes. |
| Member portal · Partial | Explicitly link a login to a member. Members can view their profile, passbook and statement and submit identity, emergency contact and payout details. | Staff verification exists in the API. Add a review queue, reason for changes, resubmission and a member-visible decision history. Verify bank-detail changes independently. |
| Shares and savings · Partial | Track share records, current holdings and refundable balances separately. Statements support date filters, printing and CSV export. Exit records extinguish current shares. | An activity date range does not turn every current holding into a historical balance. Add opening, movements and closing positions as of a date and an approved share change register. |
| Contributions · Screen | Single and batch entry, bank references, member and operating split, verification, journal posting, reversal and printable preview. | Distinguish provisional from final evidence. Give each batch a recoverable status, row-level exceptions and a retry action that skips accepted rows. |
| Receipts · Partial | A separate service can generate and verify numbered digital receipts for verified contributions. | The printed preview can use a locally derived identifier. Use one official number across print, reprint, verification and reversal. |
| Schedules and arrears · Partial | Compliance reporting uses scheduled dues and verified payments. Services generate cycles and calculate aging, including 31–60, 61–90 and over 90 days. | Add a staff schedule editor and aging worklist. Confirm calendar, allocation, exemptions, partial payments and grace periods. No due schedule means unassessed. |
| Exit and settlements · Partial | Record exit reason and optional settlement together. The settlement service supports independent approval, waiting dates, partial payments, remaining amounts and payment journals. | Staff screens show the request and history. Finish approval and disbursement in the browser. The amount needs a documented calculation. Partial withdrawals are disabled by default. |

[Member screens](../../frontend/src/pages/MemberDetailPage.tsx) · [Portal](../../frontend/src/pages/MemberPortalPage.tsx) · [Contribution posting](../../backend/app/services/contribution_service.py) · [Settlement rules](../../backend/app/services/settlement_service.py) · [Arrears](../../backend/app/services/arrears_service.py)

### Banking, spending and financial control

| Area | Available today | Limits and next step |
| --- | --- | --- |
| Banking · Partial | Add bank accounts. Preview, correct and import CSV credits. Review batch history and scored matching suggestions. Current preview limits are 2 MB and 2,000 rows. | The suggestion screen displays candidates. Split allocation exists separately in the API. Complete the staff path from source line to confirmed allocation and journal. No live bank feed or payment execution was demonstrated. |
| Suspense · Screen | Park an unidentified deposit, then clear it to a member contribution or rental unit with a posted reclassification. | Keep imported and manually parked lines traceable to the same bank event. Add fees, debits, transfers, reversals and opening-to-closing statement reconciliation. |
| Expenses · Screen | Enter vendor, expense details and references, choose a fund or project, submit, approve or reject, and record disbursement. Creator self-approval is blocked in the expense flow. | Add supplier records, duplicate invoice checks, purchase commitments and separate evidence of bank settlement. A recorded disbursement alone does not prove the bank executed a payment. |
| Funds · Partial | Five seeded categories cover member refundable amounts, operations, construction, rental income and reserves. Review current balances and transfer between funded active accounts. | Reconcile each balance to an approved accounting definition. Separate earmarking money from posting a journal or moving cash. Add a movement statement for each fund. |
| Approvals · Partial | Review and decide requests. The separate approval service supports amount policies, distinct approvers and a second stage. | Different modules also have their own approval paths. Prove that an approved, rejected or changed request holds the correct source transaction in the right state. |
| Review inbox · Screen | Assign owners and due dates to pending vouchers, approval requests, unresolved bank lines and settlements. Conflicting edits are detected. | Add a direct link to the exact record, delegation, overdue escalation and a durable activity history for each assignment. |
| Month-end · Partial | Five checklist items cover bank reconciliation, dues, vouchers, trial balance and board review. Staff can record evidence. | Completing the list does not lock the period. Add controlled close, signed report snapshots, late-entry handling and a documented reopen process. |
| Ledger and reporting · Partial | Double-entry posting, source references, reversal operations, trial balance, income statement, contribution compliance, member statements and recent journal inspection. | Journal entry and reversal services exceed what is exposed on the dashboard. Add a searchable full ledger, account drill-down and controlled correction workflow. |
| Additional analytics · Service | Comparative periods, cash-flow calculations, fund summary and equilibrium checks have API routes. | The standard reports screen has four main tabs. Validate account classifications and exceptions before presenting the additional analyses in a board pack. |

[Bank import](../../frontend/src/components/BankImport.tsx) · [Bank reconciliation](../../backend/app/services/bank_service.py) · [Expenses](../../backend/app/services/expense_service.py) · [Review rules](../../backend/app/api/v1/reviews.py) · [Reports](../../frontend/src/pages/ReportsPage.tsx) · [Advanced reports](../../backend/app/services/advanced_report_service.py)

### Assets, construction and governance

| Area | Available today | Limits and next step |
| --- | --- | --- |
| Properties and units · Screen | Register properties, create rental units, inspect occupancy and record rental income. | Connect all collection paths to the lease and invoice history. Add vacancy duration, inspections, asset condition and cost history. |
| Commercial leases · Partial | Create agreements, hold security deposits, generate invoices and record partial or full rent payments. Repeated references are checked on the invoice payment path. | Complete renewals, rent changes, termination, inspection deductions, deposit return, credit notes and recurring billing. Test duplicates across channels. |
| Maintenance · Screen | Record work, approve it, complete it and capture cost. Paid completion can create an expense and journal. | Add technician assignment, work queues, before-and-after evidence, preventive schedules and resolution times. Reconcile completed work to spending by property and fund. |
| Capital projects · Screen | Create projects and phases, attach contracts, certify milestones, record payments, retain amounts and release them when eligible. Check budgets and funding. | Add change orders, commitments, revised forecasts, variations, evidence of completion and a final cost-to-ledger reconciliation. |
| Governance · Partial | Record attendance, meeting minutes, quorum, approval and publication. Enter votes and resolutions. Members have a publication boundary. | Confirm quorum and voting rules for each decision type. Add attendance evidence, conflict declarations, action owners and a visible process to amend or rescind decisions. |
| Document vault · Screen | Upload, classify, register and retrieve encrypted files linked to business entities. The service limits files to 10 MiB. Checklist evidence can reference a vault record. | Add versions, expiry reminders, document requirements, retention and controlled disposal. Test restoration of files alongside their database links and keys. |

[Leases](../../backend/app/services/lease_service.py) · [Work orders](../../frontend/src/components/WorkOrders.tsx) · [Contract delivery](../../frontend/src/components/ProjectDelivery.tsx) · [Governance](../../backend/app/services/governance_service.py) · [Vault](../../backend/app/services/document_vault_service.py)

### Experience, administration and continuity

- **Dashboard.** Seven, 30 and 90 days or all time. Compare cumulative revenue and expenses, switch to period bars, inspect exact values and carry the date range into the statement. Longer ranges group dates. Fund balances remain current. The recent journal search covers the latest 100 entries.
- **Access and identity.** Staff can manage users, deactivate accounts, link profiles and inspect configuration history. Password changes, authenticator enrollment, recovery codes, login throttling and server-side session invalidation are implemented. Enrollment availability does not prove every staff member uses MFA.
- **Audit and recovery.** Audit history, integrity checks and checkpoint creation are available. Emergency trustee recovery and ledger verification also have operator tools. Rehearse them with actual custodians and preserve independent evidence of checkpoints.
- **Daily usability.** English and Amharic options, dual dates, light and dark mode, classic and marble finishes, mobile layouts, search, print and selected CSV exports. Some screens contain English-only content. Search covers navigation and selected records. Alerts poll selected sources and are not a durable case or delivery system.
- **Deployment.** React and TypeScript in the browser, Nginx, FastAPI, PostgreSQL, an initialization job, a separate runtime database account and an encrypted file store. Docker Compose supports local rehearsal. Database backup scripts do not capture the vault or independently establish off-site recovery.
- **Scope.** Treat this as a single cooperative installation. I found no complete supported workflow for isolated multi-company hosting, group consolidation, payroll, inventory, purchase-to-pay, lending, statutory filing, direct payment initiation or offline synchronization. Validate any such requirement before promising it.

[Dashboard](../../frontend/src/pages/DashboardPage.tsx) · [Search](../../frontend/src/components/ui/GlobalSearchModal.tsx) · [Notifications](../../frontend/src/components/ui/NotificationBell.tsx) · [API map](../../backend/app/api/router.py) · [Operating guide](../operations/setup.md)

## 3. Who uses it

These are starting points for a permissions review. A menu tells us what users can navigate to. The server decides whether a specific action is allowed.

| Account | Current emphasis | Acceptance question |
| --- | --- | --- |
| Administrator | Cooperative overview, review inbox, accounts, settings and audit | Who reviews privileged changes and handles emergency access? |
| Officer | Member operations, admission, contributions and verification | Which actions need a second person? |
| Cashier | Collections, unmatched deposits, receipts and authorized payout recording | Can a cashier resolve a routine exception without an administrator? |
| Treasurer | Funds, budgets, approval requests and financial oversight | Can the treasurer explain available money after commitments and unpaid obligations? |
| Auditor | Trial balance, reports, review visibility and audit evidence | Can the auditor reconstruct a transaction without altering the underlying business record? |
| Viewer | Limited portfolio, fund, member and asset information | Does each viewer need all the individual records shown? |
| Member | Linked profile, passbook, personal statements and published governance | Can members identify an error and track their request to correction? |

**Specialization recommendation.** Give analysts a saved reporting view and technicians an assigned work-order view. Start with a list of needed actions and data fields. A technician may need a unit number and fault description without financial or member information. Introduce separate permissions where existing roles cannot deliver that boundary. Neither specialization is a current account type.

## 4. Where to be careful

These findings come from reading the implementation. They identify product and control questions. They are not claims that real transactions were lost or misposted.

| Priority | Evidence and consequence | Acceptance criterion |
| --- | --- | --- |
| Before issuing receipts | [Single entry](../../frontend/src/pages/ContributionsPage.tsx) opens a preview immediately. The [receipt template](../../frontend/src/components/ui/ContributionReceiptModal.tsx) says “General Ledger Verified” regardless of status. The list and preview can construct different fallback numbers. | Recorded items say pending. Only verified items with the official server identifier receive final receipts. Reprints keep the number and reversals show cancellation. |
| Before relying on fund totals | [Fund detail](../../frontend/src/pages/FundDetailPage.tsx) displays “Double-Entry Verified”. The [ledger service](../../backend/app/services/ledger_service.py) still has unimplemented fund and project reconciliation methods. The [transfer service](../../backend/app/services/fund_service.py) changes balances and logs the transfer without directly posting a general journal. | Define movements that change only internal allocations. Compare opening amount plus movements with closing amount and ledger controls. Show last check, variance and source evidence. An unrun check says unchecked. |
| Before enforcing spending limits | [Approval requests](../../backend/app/services/maker_checker_service.py) and direct expense or project decisions use different paths. A displayed second-stage threshold does not establish universal enforcement. | Test each money-moving action below, at and above the chosen limit. Confirm who can initiate, approve, post, amend and cancel. Revisions invalidate prior approval where required. |
| Before a member exit | Exit can extinguish shares while payout remains outstanding. The [settlement service](../../backend/app/services/settlement_service.py) accepts an explicitly supplied amount and handles payment separately. | Agree on the exit calculation, retain the pre-exit snapshot and demonstrate a full and partial payout with outstanding amounts visible until settled. Reconcile to both the member and fund records. |
| Before adopting policy defaults | [Schedules](../../backend/app/services/arrears_service.py) use 12 cycles and ETB 300 + 50. [Bank matching](../../backend/app/services/bank_matching_service.py) also uses an ETB 350 heuristic. [Meeting logic](../../backend/app/services/governance_service.py) rounds the percentage and tests at least 67%. | Get written decisions about the calendar, dues, exceptions and voting thresholds. With two of three present, 66.67% fails a 67% minimum. Confirm whether the intended rule is exactly two-thirds. Preserve old rules for old records. |
| Before bank close | Imported credits, parked suspense, direct rent and invoice payments have distinct entry paths. A suggested match and an assigned review are separate from a reconciled posting. | Reuse one source reference across the pilot scenarios. Require one economic event, an explicit allocation and a traceable correction. Close the statement against external bank totals. |
| Before claiming period close | [Review checklist](../../backend/app/api/v1/reviews.py) tracks responsibility and evidence. It does not freeze financial entries. | Attempt a late entry into the signed period. Require the approved adjustment or reopen path and retain both versions of affected reports. |

## 5. What to build next

The order below reflects risk, frequency and dependencies. Effort is relative. It is not a time or cost quote.

| Sequence | Investment | Benefit | Relative work | Proof of value |
| --- | --- | --- | --- | --- |
| 1 | Correct receipt and verification labels, unify identifiers, distinguish unknown from zero | Staff can trust status labels | Small to medium | Every receipt and verification badge points to a real event or clearly says pending |
| 2 | Connect approval decisions to actual disbursements, transfers and project payments | Owners can establish who authorized the specific amount | Large | All agreed role and amount boundary tests pass |
| 3 | Add transaction tracing and reconciliation of members, funds, projects and bank statements | Finance can explain discrepancies instead of searching several registers | Large | No unexplained difference in a parallel close |
| 4 | Complete settlement, identity review, bank allocation and schedule management screens | Operators can finish recurring tasks without technical intervention | Medium to large | Pilot staff complete the four workflows using normal accounts |
| 5 | Lock periods, record exceptions and produce a signed monthly board pack | Owners can reproduce what the board saw | Large | Archived pack stays reproducible after a later adjustment |
| 6 | Automate daily follow-up, scheduled billing, renewal reminders, arrears outreach and work assignments | Fewer missed collections and handoffs | Medium to large | Declining unassigned exceptions, overdue rent and repair delays against a measured baseline |
| 7 | Build planning and scenario tools | Better decisions about commitments and funding | Medium after reconciliation | Forecasts explain assumptions and are compared with actual results |
| 8 | Expand to external integrations or new business lines | Reduce repeated entry where the business case warrants it | Depends on partners | A representative pilot shows lower total effort including exception handling |

### Three features worth differentiating on

**Trace any amount.** From a board report, open the account, posting, original deposit or invoice, approval, receipt, document and reversal history. Respect the viewer’s permissions at every step. Show missing evidence explicitly.

**Show what can be committed.** Present bank funds, member obligations, tenant deposits, restricted reserves, unpaid approvals, retentions and future commitments separately. Let finance define how to avoid counting the same restriction twice. Offer a 13-week scenario view with collection delays, vacancy and construction overruns. Keep forecasts separate from booked amounts.

**Make exceptions actionable.** Replace disconnected alerts with one durable queue. Each item needs a source record, owner, due date, reason, next action and completion evidence. Group recurring problems so the manager sees which process is generating avoidable work.

### What I would defer

A full payroll engine, inventory, a custom banking network and generalized AI assistant would expand the support burden before the core handoffs are proven. If research supports AI, start with permission-aware document retrieval, draft explanations linked to original entries and suggested classifications. Keep posting, payout and approval with accountable people.

## 6. What to research

For each interview ask the person to show a recent ordinary case, a difficult exception and the evidence they keep. Use redacted examples in development. Keep real financial and identity documents outside this public repository.

| Interview | Ask for | Decision to bring back |
| --- | --- | --- |
| Owner and board secretary | Bylaws, delegation schedule, last board pack, attendance and voting examples | Which decisions depend on amount, fund, meeting type, quorum or a second signer? |
| Treasurer and independent accountant | Chart of accounts, fund register, bank reconciliations, month-end adjustments and signed statements | Which balances are obligations, earnings, restricted allocations or cash? What precisely closes the period? |
| Cashiers and banking partners | Redacted statement exports from each bank, including charges, duplicates, reversals and shared deposits | Which fields identify a transaction, what can be imported, and which payment channels matter enough to integrate? |
| Membership staff and members | Enrollment forms, correction requests, passbooks and worked examples of exit, arrears and partial payment | How should share value, refund eligibility, dues and grace periods change over time? |
| Property lead, tenants and maintenance staff | Lease, inspection sheet, repair log, deposit return and renewal examples | How are vacancies, increases, late rent, repair approvals and deductions handled? |
| Project lead and contractor | Contract, variation, certificate, retention release and disputed invoice | Which evidence releases each payment? Who can revise the budget? |
| IT operator and support staff | Hosting plan, network interruptions, printer models, incident contacts and restore records | What maximum interruption and data loss can the organization tolerate? Who is available to respond? |
| Local professional advisers | Current applicable reporting, recordkeeping, privacy, payroll and tax requirements for the actual entity | Which outputs and controls must be validated before launch? Which require an external system or specialist? |

### How to compare potential improvements

Observe at least one complete working cycle before assigning targets. Record per workflow the number of cases, minutes per case, handoffs, errors, rework, outside tools used and unresolved value. Ask staff to rank both inconvenience and consequence. A rare payout error may outrank a frequent formatting complaint.

For each proposed integration, estimate **monthly hours recovered** as case volume × minutes saved ÷ 60, less time spent reviewing exceptions. Compare against implementation, provider, support, connectivity and training costs. Avoid projecting savings before measuring them.

| Owner’s indicator | Definition | Review |
| --- | --- | --- |
| Unresolved bank money | Count, value and oldest age of unallocated lines, excluding duplicate imports | Daily |
| Approval delay | Median and longest elapsed time from submission to decision, by workflow | Weekly |
| Overdue obligations | Report unpaid settlements, overdue tenant invoices and member dues separately | Weekly |
| Project exposure | Approved budget, committed work, payments and unreleased retention, with overlaps explained | Monthly |
| Confidence in close | Unexplained differences, adjustments after sign-off and days to close | Monthly |
| Staff independence | Percentage of sampled cases finished without external spreadsheets or administrator intervention | During pilot |
| Recovery readiness | Time to restore, last transaction recovered and successful document retrieval | Each drill |

These are proposed measures. Several require new history, report definitions or manual sampling.

## 7. How to decide whether to launch

The [release review](../operations/release-review.md) records a successful local Docker rehearsal, 14 routes at two screen sizes, 14 browser tests with synthetic responses and an encrypted Windows database restore. The earlier 220 selected backend tests predate the dashboard redesign. A focused income test covered the updated calculations. The fixtures were small and contained no audit checkpoints. These results do not establish production capacity or regulatory acceptance.

Before live cutover, ask for a witnessed demonstration of the following.

1. A new member can be linked, contribute, receive a verified receipt, view a statement, dispute an entry and have a correction traced.
2. A single bank credit cannot be counted twice across imports, suspense, rent and direct entry. A split can be followed to every resulting record.
3. A voucher above the agreed threshold receives the required distinct decisions and only one payment. A rejected voucher cannot be paid.
4. Exit, staged payout, lease termination, deposit return, project change and retention release each have a complete evidence trail or a signed interim procedure.
5. A complete month runs in parallel. The cooperative reconciles bank, members, funds, projects, outstanding obligations and reports. The board signs a reproducible pack.
6. Staff test real devices, long Amharic names, bilingual dates, keyboard access, printing, peak loads and interrupted requests.
7. The operator demonstrates private hosting configuration, independent permission review, monitored jobs, recovery of database and vault, key custody and rollback against agreed recovery targets.

Use the [owner’s guide](owners-guide.md) for daily routines and costs, the [launch record](launch-checklist.md) for named decisions and the [engineering map](../engineering/README.md) for implementation ownership.

**First decision meeting.** Put a real, redacted bank statement, receipt, member exit calculation and monthly board pack on the table. Trace each one through the pilot with the people who do the work. Turn each unresolved handoff into a named requirement with an example, an owner and a pass condition.
