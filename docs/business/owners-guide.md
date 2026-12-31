# Owner’s guide

[Home](../../README.md) · [Current capabilities and gaps](../operations/capability-review.md) · [Pilot walkthrough](enterprise-desk.md) · [Launch checklist](launch-checklist.md) · [Release evidence](../operations/release-review.md)

The ERP was built for a cooperative that handles both member money and income from shared assets. Its main purpose is to let the people who collect money, approve spending and review accounts work from the same records.

## A working day

| When | Suggested lead | Review and action |
| --- | --- | --- |
| Opening | Manager | Review pending decisions, overdue assignments, unmatched credits and balance warnings. Give each exception an owner and a follow-up date. |
| Collections | Cashier | Check bank references and amounts against the original statement. Review imported credits before matching. Confirm the member number before issuing a receipt. |
| Member service | Officer | Check the member’s identity, schedule and verified contributions. Explain the difference between period payments, current savings and shares. |
| Spending | Treasurer | Check the voucher, available fund, approval authority and supporting evidence. Escalate requests that would put the same person on both sides of a decision. |
| Property review | Property lead | Compare rent due with payments and review deposits separately. Assign outstanding repair work. |
| Close of day | Independent reviewer | Compare posted collections with the bank statement. List timing differences and unresolved items. Preserve the reconciliation evidence. |

These are suggested responsibilities. Job titles in this guide do not grant software permissions. Approve a named access list for the administrator, officer, cashier, treasurer, auditor, viewer and member roles.

## What to ask in a demonstration

1. **A member disputes a payment.** Find the member by number, compare the receipt to a bank reference and review the statement. Ask what happens when no reference matches.
2. **A tenant pays part of an invoice.** Show the outstanding amount, then repeat the payment reference. Confirm that the second submission does not increase the amount collected.
3. **A contractor requests early release of retention.** Review the certification, fund and release date. Demonstrate the response before the due date.
4. **A member leaves.** Check the approved calculation and reason. Show that a failed settlement request leaves the exit uncommitted. Distinguish recording the request from paying it.
5. **A meeting record is confidential.** Inspect a draft with an authorized staff account. Use a separate member account to verify what becomes visible after publication.

## Monthly board pack

Use the same reporting period for comparisons and record the date of every balance snapshot. The table describes a suggested management pack assembled from the registers and supporting records. Some measures require manual calculation.

| Measure | Calculation or evidence | Decision |
| --- | --- | --- |
| Operating result | Period revenue less period expenses | Explain unusual changes against the prior period. |
| Collection progress | Verified dues applied to scheduled cycles divided by dues payable for those cycles | Investigate missed cycles. Treat a zero denominator as unassessed. |
| Unresolved cash | Count and value of unmatched credits, grouped by age | Escalate older items and record owners. |
| Rent arrears | Outstanding amounts on invoices past their due date | Agree tenant follow-up. Keep deposits separate. |
| Project exposure | Approved budget, certified work, payments and outstanding retention by project | Review variances before another commitment. |
| Review backlog | Open assignments past their due dates | Reassign or escalate delayed decisions. |
| Financial integrity | Trial balance, reconciled bank statements and supporting ledger entries | Investigate unexplained differences before signing. Balanced entries alone do not prove that every payment is correct. |

Attach evidence to the month-end checklist and retain the signed pack privately. A separate treasurer must [seal the month](executive-review.md#seal-a-month) to prevent later postings. Correct errors in an open period.

## Ownership and cost

Ask for local quotes in ETB. Record quantities, unit rates, renewal dates and the person responsible for each supplier. Use this worksheet to compare self-hosting with managed support.

| One-time investment | Recurring expense |
| --- | --- |
| Data cleanup, mapping, reconciliation and migration rehearsal | Hosting, storage growth, domain, connectivity and power |
| Hardware, initial configuration and security review | Off-site backups, monitoring, maintenance and recovery exercises |
| Training in staff languages and time spent running both systems | User support, refresher training, access reviews and independent assurance |

**First-year estimate** = one-time costs + 12 × monthly costs + annual fees. Include internal staff hours at an agreed rate. Compare the estimate with measured time spent reconciling deposits, preparing reports and resolving exceptions during the pilot.

## Fit and limits

- The demonstrated bank workflow uses CSV credit imports of up to 2 MB and 2,000 rows. Confirm the bank’s actual export columns. Direct bank synchronization and payment execution are outside the demonstrated scope.
- Payroll, statutory filings, inventory and offline operation have no acceptance evidence in this release. Keep existing arrangements for required activities until verified.
- The cooperative needs a named operator for updates, backup monitoring, account recovery and incident response. Agree on support hours and escalation contacts before committing to a launch date.
