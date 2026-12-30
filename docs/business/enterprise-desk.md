# Enterprise desk

Open **Governance & audit → Enterprise desk**. This is a pilot workspace for one cooperative. Use a disposable company until the accountant has signed off the account mapping and the cooperative has completed a parallel close.

[Desktop preview](../assets/enterprise-desk.png) · [Phone preview](../assets/enterprise-phone.png)

## Rehearse a purchase

1. As an officer, submit a branch, then a department linked to that approved branch. Ask a separate treasurer to decide each request. In the register, search for “pending” and expand a proposal to see its evidence and terms.
2. Submit a calendar budget of ETB 10,000 for that department. Against the approved budget, reserve ETB 3,000 as a commitment. The budget has ETB 7,000 remaining. Neither step posts a journal.
3. Submit a bill of ETB 2,000 against the commitment. When approved, the commitment has ETB 1,000 left. The bill adds ETB 2,000 to trade payables. The combined obligation stays at ETB 3,000.
4. Record a settlement of ETB 500 against the bill with the bank and a unique payment reference. Approval records cash already moved by the bank. It cannot instruct the bank to move money. Check the bank statement before approving. The bill now has ETB 1,500 outstanding.
5. Follow **Trace journal** to see the source, approvers and linked evidence. Use Executive review for the board statements, exception assignment and auditor pack. Legacy operational reports may have narrower coverage.
6. To correct an eligible posting, propose a full reversal with a new reference, the original amount, the current date and the reason. Reverse settlements first. Both decisions remain visible. Depreciated equipment, opening balances and subscription bills require a separate correction process that is still pending.

A standalone bill or asset can bypass a budget. These are optional planning envelopes. This pilot cannot enforce a company-wide appropriation policy. Trade activity is unallocated. Do not also record the same economic event through expenses, contributions, leases, bank suspense or a manual journal.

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

Check these reserved account codes before enabling the register on an existing chart. Monthly depreciation starts at the end of the acquisition month. The final charge absorbs any leftover cents above the residual value. Subscriptions propose the next due bill using the original day or the last available day of a shorter month. Review outstanding drafts before locking a period. The invoice reader extracts a possible reference and total from pasted text locally. Confirm both against the original.

## Daily work

- **Cashier** records opening float, physical receipts and payments, then counted cash. One count closes that account’s drawer for the local day. This is an independent manual cashbook. Treasury should reconcile it against actual receipts and the ledger. Variances appear in Outlook for 30 days.
- **Officer and administrator** can assign requests. Each recipient can submit one reply. Administrators and officers can read every request, so keep sensitive documents in the vault. Only membership requests may go to members.
- **Auditor** can inspect balances, signals, posting decisions, drawers and account readiness. Review signals identify items for investigation. Equal voucher amounts and grouped spending can have legitimate explanations.
- **Operations** shows latest archive, close and policy dates, plus counts for MFA gaps and incomplete addresses. A date alone cannot verify service uptime or backup recovery.

## Interpret the figures

Cash is the signed balance of 1010. The planning amount subtracts outstanding trade payables and unconverted commitments. It excludes collections, unopened subscriptions and other liabilities. It does not identify unrestricted money. Check fund balances and bank availability separately.

The monthly chart omits the opening month and the current incomplete month. Missing activity inside the time series contributes zero. The main estimate uses the average of the latest three completed months. Mean absolute error is the average size of prior misses in ETB. At 24 months the desk compares a seasonal estimate with the trailing average over the same 12 months. At 48 or more consecutive months of recorded activity in the displayed model window, a small local neural network trains on earlier normalized movements and scores the final 12 months. Its score is experimental. It never selects a forecast or authorizes a transaction. No model data leaves the application.

Run **Scenarios** with a collection probability and proposed spend. Each unpaid invoice either arrives in full or is delayed. The same inputs produce the same 1,000 trials. Common shocks, partial receipts and payment dates are outside this calculation. The range describes the assumptions you supplied. Replay shows up to 90 daily observations captured while the archive worker ran. It cannot reconstruct days before activation.

## Remaining release work

| Phase | Still required |
| --- | --- |
| I | Full signed cutover of member, loan and subledger history, granular role grants, branch enforcement, correction workflows, end-to-end document verification and independent recovery drill |
| II | Reconcile legacy reports, validate matching against real statements, operational alert delivery, missing-data controls and real forecast tracking |
| III | Spatial floor plans, deeper construction progress and cost modelling, linked decision outcomes, broader organizational replay and document recognition |
| IV | Isolated external tenant and contractor accounts, dedicated technician and developer tools, configurable workflow transitions, complete onboarding and branch isolation |
| V | Validate models with representative history, evaluate maintenance predictions by asset category and certify any external connectors. The conversational assistant remains deferred. |

Before live use, test large registers, review access, verify reporting in both languages, complete independent security review, restore on the target host and obtain business-owner approval.
