# Executive review and rehearsal

Use **Executive review** with an administrator, officer, treasurer or auditor account. The examples below describe synthetic records. Business rules require local approval before real use.

[Desktop preview](../assets/executive-review.png) · [Mobile preview](../assets/executive-phone.png)

## Read the board pack

Choose the Board tab, dates and **Apply dates**. Use **Print / PDF** for a board copy. Select an account number in a live statement to see its journals. Trace shows the source reference, cash and counter-entry, receipts or vouchers, linked decisions, accessible agreements, audit activity and reversal pairs where available. A missing link is an item to investigate.

| Question | Interpretation |
| --- | --- |
| Why does profit differ from cash? | Refundable contributions, tenant deposits and suspense receipts affect cash and liabilities. Only the operating part of dues and rent enter revenue. Construction is capitalized. |
| What is included in equity? | The balance sheet adds cumulative unclosed earnings to recorded equity. Check any year-end closing journals before relying on the result. |
| Did the bank confirm the amount? | Cash flow uses ledger account 1010. Reconcile it to external statements. A balanced journal proves arithmetic equality only. |
| What moved between funds? | Fund utilization includes allocation transfers, separately from cash. A positive transfer increases the destination balance. Missing or ambiguous category assignments need review. |
| What is current? | Amounts in the financial statements follow the selected dates. The operations section uses the collection timestamp. Open settlements, retention, vacancies and pending decisions can overlap with recorded liabilities. Avoid subtracting the same obligation twice. |

The API worker checks every 15 minutes outside test mode. It archives the latest completed Monday–Sunday week and calendar month, then catches up missed intervals after downtime. Dates use Addis Ababa time. The first run starts with the most recent completed intervals. An archive preserves the report as collected. Subsequent backdated entries affect live results until the treasurer seals the month. Automatic snapshots do not indicate board approval.

Treasurers and auditors can select **Audit ZIP** on a live report. The download contains six CSV files, a report manifest and eligible linked lease and contractor agreements. Files in the agreements folder use generated names. The manifest maps them to originals. Protect this unencrypted copy as confidential. Limits are 366 days, 5,000 journals and transfers combined and 32 MiB of agreements. Missing agreements, unlinked paper vouchers and private identity records are outside this export.

## Configure a pilot

1. In Rules, review the current version. A treasurer or administrator can propose a change. A second authorized person must approve it. Check the new version before generating schedules.
2. Use a sample of ETB 300 refundable and ETB 50 operating, due on the 28th, a 15-day grace setting, two-thirds quorum, 12 months of retention and 30 days of renewal notice. The two-thirds test uses integer counts. Grace is recorded on each cycle. No late penalties are posted. Guidance fields document procedures for staff.
3. In Members, generate the missing monthly cycles for a year. Existing cycles retain their amounts. Administrators and officers can also review pending identity submissions. Check the original identification before accepting.
4. The optional **strict** switch starts off. Arrange non-admin operators and independent treasurers before enabling it. An administrator cannot post journals or sign off on expenses, settlement approvals, maintenance orders or general approval requests in strict mode. Administrators still manage identities and can participate in policy decisions. Review privileged access separately.
5. In strict mode every internal transfer, manual journal and controlled reversal requires an independent treasurer. Voucher payouts, member settlements, maintenance costs, contractor payments and retention releases use the configured threshold, initially ETB 50,000. A transfer initiated by a treasurer needs a second treasurer. For a threshold payment the first attempt records a request only. The signer reviews the exact terms under Rules. The initiating user retries the same transaction on the same Addis Ababa day. Changed terms, a new policy or another day require fresh authorization. Existing source approvals remain necessary.
6. For imported credits, link an exact existing posting where available. Post a genuinely unrecorded credit to suspense once, then clear it against the confirmed member split or rental unit. A suggestion or a split allocation alone does not establish reconciliation. Investigate a mistaken bank clearance separately. Reversing the member contribution alone would break the statement link.

## Seal a month

Use Exceptions to assign a reviewer, due date and evidence. Resolve outstanding bank credits and recorded contributions, check fund and project differences and reconcile the share register. Other reviewers must complete all five closing items. A treasurer who did not complete those checks selects the last day of the completed month under Rules.

**The first seal locks all earlier dates.** Further seals proceed month by month. Sealing stores the reviewer references, treasurer identity and report. There is no reopen button. Use authorized adjustments in an open period. Evidence references and a recorded sign-off do not replace external signatures or a signed bank reconciliation.

## Rehearse Wanza

Choose Simulator and **Run scenario**. This uses a separate calculation with no posting access. Download the monthly sheet, weekly liquidity, journal lines, membership applications and receipts. Print a sample application and receipt with the rehearsal. The example assumes 60 members, 57 paying per month, five rented units at ETB 4,500, ETB 12,000 monthly costs, ETB 150,000 opening capital and ETB 75,000 construction.

| Default year | ETB |
| --- | ---: |
| Collected dues | 239,400 |
| Refundable portion | 205,200 |
| Operating dues | 34,200 |
| Rental revenue | 270,000 |
| Operating costs | 144,000 |
| Net result | 160,200 |
| Closing cash | 440,400 |
| Cash less refundable dues | 235,200 |
| Missed dues | 12,600 |
| Illustrative reserve with no prior balance | 45,000 |

The reserve calculation is a scenario assumption only. The 13-week stress view delays receipts and pays the first quarter’s costs at the start of each month. Try a 35-day delay and 20% construction overrun. Compare the weekly low with the monthly view, which assumes on-time collections. These are scenarios, not learned forecasts.

Before launch, compare three actual month-ends with the existing books. Reconcile starting balances, individual member histories, bank statements, settlements and all exceptions. Validate permission boundaries and restoration on the intended host. See the [release review](../operations/release-review.md).
