# ADR-0001: Financial Accounting Model

> **Status:** PROPOSED — pending cooperative, accounting and engineering review. This document is **not approved cooperative policy**.
>
> **Date:** 2026-10-24
>
> **Repository baseline:** `main` at `a447a95`
>
> **Scope:** Design decision for Chapter 05. This ADR does not authorize implementation, migrations, model changes, or production use.
>
> **Related documents:** [`docs/domain_model.md`](../archive/specifications/domain-model.md), [`docs/database_schema.md`](../archive/specifications/database-schema.md), [`docs/service_contracts.md`](../archive/specifications/service-contracts.md), [`docs/implementation_plan.md`](../archive/planning/implementation-plan.md), [`docs/OPEN_QUESTIONS.md`](../archive/specifications/open-questions.md), [`ARCHITECTURE.md`](../archive/specifications/architecture.md), and [`docs/foundation_remediation_plan.md`](../archive/planning/foundation-remediation-plan.md).


> **Historical baseline note:** Sections 1–11 document the repository state,
> design assumptions, and accounting proposal as of 2026-10-24 at commit
> `a447a95`. Subsequent engineering work has provisionally implemented
> elements of Option A, as described in Section 12. That implementation
> does not constitute formal approval of Option A, does not change this
> ADR's PROPOSED status, and does not authorize production use.

---

## 1. Context

Chapter 05 is specified as the point where the cooperative ledger, funds, contributions, withdrawals, and transfers are implemented. The repository does not yet contain those models: `backend/app/models/transaction.py` and `backend/app/models/fund.py` are placeholders, and the registered metadata contains only the Chapter 03/04 tables (`backend/app/models/__init__.py:23-32`, `backend/tests/test_migration.py:34-56`). The accounting model must therefore be decided before the first financial table is written.

The current specification is internally inconsistent:

- `docs/domain_model.md:15` says every monetary movement creates **paired or balanced credit/debit transaction records**.
- `docs/database_schema.md:162-194` defines a `Transaction` with one `fund_id`, one `direction`, one `amount`, and one `balance_after`. There is no counter-account, journal-entry grouping, or second line.
- `docs/service_contracts.md:95-101` records a contribution by creating two separate **credit** transactions, one in the member fund and one in the operating fund. A member deposit is not represented as a balanced movement from a bank/cash account.
- `docs/implementation_plan.md:49-52` requires a “balanced ledger” for Chapter 05, and `docs/implementation_plan.md:59-62` requires an exact trial balance in Chapter 07.
- `docs/OPEN_QUESTIONS.md:131-142` correctly treats the share/contribution relationship, opening balances, exit payout formulas, partial withdrawals, deposit verification, and rental allocation as unresolved.

This means the current design is neither a true balanced journal nor an explicitly single-entry ledger. It is a one-sided fund ledger carrying double-entry claims. Implementing it as written would create a system that cannot honestly produce the trial balance required by the plan.

### 1.1 What has actually been tested

PostgreSQL has been exercised manually in this project, including the member API integration and integrity checks. The manual, rollback-safe smoke test is `backend/scripts/postgres_member_integration.py`. The gap is **automated PostgreSQL regression coverage and CI**, not a total absence of PostgreSQL testing. The ordinary pytest suite uses SQLite (`backend/tests/conftest.py:29-47`), so PostgreSQL-specific triggers, constraint behavior, and role permissions are not currently regression-tested.

### 1.2 Decision scope

This ADR decides only the accounting model and its boundaries. It does not decide:

- whether member balances are legally equity or liabilities;
- the chart of accounts, account codes, or account classifications;
- the contribution recognition point;
- the exit payout formula, deductions, waiting periods, or installment schedule;
- whether partial withdrawals are allowed;
- the rental-income allocation formula or reserve requirement;
- the opening-balance cut-off or import format;
- the fiscal year;
- whether an exited member may be readmitted.

Those remain cooperative decisions. The ADR identifies where they must be resolved and what the software must not assume.

---

## 2. Decision drivers

1. **Member money must remain distinguishable from cooperative money.** Contributions and share capital belong to members only to the extent the cooperative’s rules say they are refundable. Rental and investment profits belong to the cooperative and must never be credited to individual member balances (UBR-3).
2. **The cooperative operates purpose-restricted funds.** Member equity, operating funds, project/mall funding, rental income, and a possible reserve are tracked separately (UBR-18).
3. **Deposits arrive through cooperative bank accounts.** Members deposit directly; the system must reconcile recorded deposits with bank evidence (UBR-9, UBR-16).
4. **Financial history must survive corrections.** Reversals, not edits or deletions, are required for audit integrity.
5. **Member statements and a trial balance are documented reporting requirements.** The current plan explicitly gates Chapter 05 on a balanced ledger and Chapter 07 on `total debits == total credits`.
6. **The cooperative is small.** Approximately 150 members, one currency (ETB), and a modular monolith. The model should be the smallest model that honestly supports the required reporting, not an enterprise accounting platform.
7. **Unresolved policy must not be hardcoded.** The implementation must fail closed or defer a workflow when an unapproved business rule is required.

---

## 3. Options considered

### Option A — True balanced journal (double-entry)

Every financial posting is a **journal entry** containing two or more **journal lines**. Each line references an approved account and records either a debit or a credit. The entry is valid only when the sum of debits equals the sum of credits. Funds, members, projects, and bank accounts are dimensions on lines, not replacements for accounts.

A minimal shape:

```text
JournalEntry
  id, entry_date, posted_at, source_type, source_id, entry_type,
  idempotency_key, payload_hash, reversal_of_entry_id, created_by

JournalLine
  id, journal_entry_id, line_no, account_id,
  fund_id?, member_id?, project_id?, bank_account_id?,
  debit_amount, credit_amount, description

Account
  id, code, name, account_type, normal_balance, is_active
```

**Strengths**

- Every posting is self-balancing by construction.
- A trial balance by account is meaningful and can be reconciled.
- Bank/cash, member balances, income, expenses, project costs, and fund restrictions have explicit, auditable boundaries.
- Reversals are symmetrical and easy to prove.
- Member statements can be derived from member-tagged lines without inventing a per-member account.
- Reconciliation can compare bank accounts, control accounts, fund views, and member subledgers.
- The model can support the current Chapter 05/07 gates without changing their meaning.

**Costs and risks**

- More tables and more posting discipline.
- The cooperative must approve a chart of accounts and the classification of member balances.
- Every source workflow must define its posting rule before it can go live.
- Incorrect account mapping can produce a balanced but economically wrong ledger, so account mapping needs review.

### Option B — Explicitly single-entry fund ledger

Each financial event creates one or more `Transaction` rows. Each row changes one fund by a positive amount in one direction. A fund transfer creates two rows, one debit and one credit, but they are independent fund movements rather than lines of a balanced journal. Balances are derived from the fund’s transaction history.

A minimal shape:

```text
Transaction
  id, fund_id, transaction_type, amount, direction, balance_after,
  member_id?, project_id?, bank_account_id?, reference_type, reference_id,
  reversal_of, transaction_date, created_by
```

**Strengths**

- Simple to understand and operate.
- Directly matches the existing `docs/database_schema.md` fund-ledger shape.
- Low implementation and training cost.
- Adequate if the cooperative only needs fund inflow/outflow tracking and member contribution history.
- Reversals can still be recorded as opposite fund movements.

**Limits**

- There is no global debit/credit equality, so a “trial balance” cannot be produced honestly.
- There is no account-level balance sheet or income statement. Fund balances are management totals, not accounting controls.
- A member deposit is not visibly connected to a bank/cash account unless that connection is added separately.
- The model cannot prove that every movement has a source and destination; omissions are invisible except through manual reconciliation.
- Fund transfers are pairs of rows, not a single balanced posting. Grouping and idempotency must be added deliberately.
- Member statements are tag-based reports; they cannot be reconciled to a member control account unless one is invented.
- If the cooperative later needs a trial balance or external audit statements, the ledger must be reworked or supplemented outside the ERP.

**Conditions if Option B is selected**

Option B is a valid choice only if the cooperative explicitly narrows the accounting scope. If selected:

- the words “double-entry,” “balanced ledger,” and “trial balance” must be removed from the domain model, service contracts, and implementation gates;
- Chapter 07 must replace the trial-balance gate with a fund reconciliation report;
- the data model must still add idempotency, immutable history, bank-account references, and reversal grouping;
- the cooperative must accept that external accounting statements may need to be prepared outside the ERP.

### Option C — Keep the current hybrid

The current plan is not a third valid model. It labels one-sided fund rows as double-entry and then requires a trial balance. This option is rejected because it makes a false integrity claim and cannot satisfy its own gate.

---

## 4. Comparison by operation

| Operation or concern | Option A — true balanced journal | Option B — explicit single-entry fund ledger |
|---|---|---|
| **Member deposit / contribution split** | One entry: debit bank/cash; credit member refundable control and operating contribution/income accounts. The split is visible in one posting. | Two or more independent credits to funds, with a bank reference. The bank side is not represented unless separately added. |
| **Member refundable balance** | Derived from member-tagged lines on a control account; can be reconciled to the control account total. Classification as equity or liability remains a cooperative decision. | Derived by summing member-tagged fund transactions. No control account; reconciliation is weaker. |
| **Withdrawal / exit payout** | Debit member refundable control; credit bank/cash. Amount must be approved manually until UBR-1 is resolved. | Debit member equity fund; no counter-account. Payout is a fund outflow only. |
| **Expenses** | Debit approved expense account (optionally project/fund dimension); credit bank/cash or payable. | Debit target fund; no expense account or payable distinction. |
| **Funds and fund transfers** | Funds are dimensions or approved fund-balance accounts; a transfer is one balanced reclassification entry. | A transfer is two independent fund rows. Grouping is a convention, not a balance proof. |
| **Project financing** | Debit project/construction asset or approved project account; credit bank/funding source. Project spend is a derived view. | Debit project fund; no asset/expense classification or funding-source line. |
| **Rental income** | Debit bank/receivable; credit rental income account with rental/project dimensions. Allocation to the mall is a separate approved transfer. | Credit rental-income fund; allocation is a separate fund transfer. No income statement. |
| **Reversals** | Mirror entry with debits and credits swapped, linked to the original. One reversal per original can be enforced. | Opposite fund row linked to the original. Pairing across funds is not inherent. |
| **Member statements** | Query member-tagged lines; show share capital and contributions separately until UBR-14 is resolved; show pending documents separately. | Query member-tagged fund transactions; no control-account reconciliation. |
| **Trial balance** | Defined: sum debits and credits by account for a period; equality is enforceable. | Not defined as a true trial balance. A fund summary is possible, but it is not a trial balance. |
| **Bank reconciliation** | Bank account maps to a cash/bank account; match statement lines to journal lines. | Requires a separate bank-account field and matching convention; no account-level cash control. |
| **Fund reconciliation** | Compare derived fund views to underlying lines; compare control accounts to subledgers. | Compare cached fund balance to sum of fund transactions. |
| **Audit and immutability** | Append-only entries and lines; reversal-based corrections; database triggers and least-privilege roles. | Append-only fund rows; reversal-based corrections; same protections can be applied. |
| **Complexity** | Higher initial design and training; manageable with a small chart of accounts. | Lower initial design; higher long-term reconciliation and external-reporting cost if the scope grows. |

---

## 5. Recommendation

**Recommend Option A — a true balanced journal — conditionally, for v1.**

The cooperative’s intended operations include member refundable balances, cooperative-owned rental income, restricted project/mall funding, bank deposits, reversals, member statements, trial balance, and reconciliation. Those are not just fund-balance questions; they require a ledger that can distinguish cash, claims, income, expenses, and restrictions. A small true journal supports all of them without per-member accounts or a large enterprise chart of accounts.

The recommendation is conditional on the cooperative approving:

1. a minimal chart of accounts and the classification of member balances;
2. the contribution recognition point (recorded versus verified);
3. the account mapping for contributions, withdrawals, expenses, rental income, project financing, and fund transfers;
4. the treatment of unverified or unidentified bank deposits;
5. the reporting scope (trial balance and financial statements, not just fund summaries).

If those approvals cannot be obtained, **Option B is the honest alternative**. The cooperative should then explicitly choose fund tracking only and remove all double-entry and trial-balance claims. The project must not implement the current hybrid.

### 5.1 What is explicitly not recommended

- Per-member general-ledger accounts. Members should be a dimension/subledger, not an account explosion.
- Event sourcing, CQRS, microservices, or a generic posting-plugin framework. A modular monolith with one posting service is sufficient.
- A full self-balancing fund-accounting system with due-to/due-from accounts in v1 unless the cooperative’s auditor requires it. Fund dimensions are the smaller design.
- Automatic payout formulas, contribution penalties, or rental allocation splits while the corresponding UBRs remain unresolved.
- Treating `Member.status = EXITED` as proof that settlement is complete.

---

## 6. Proposed domain boundaries (Option A)

| Entity | Responsibility | Must not become |
|---|---|---|
| **JournalEntry** | The immutable header of one balanced posting. Links to the source document, carries the accounting date, idempotency key, and reversal link. | A mutable business workflow object, an approval record, or a replacement for `Contribution`/`Withdrawal`. |
| **JournalLine** | One debit or credit to one approved account, with optional fund/member/project/bank dimensions. | A free-form ledger row with an account name in text, or a row with both debit and credit populated. |
| **Account** | The approved chart-of-accounts classification used for financial reporting. | A fund, a member, a project, or a bank account. |
| **Fund** | A purpose/restriction dimension used for management reporting and fund reconciliation. | A general-ledger account, a bank account, or an independently mutable balance authority. |
| **Member** | The cooperative member and the party dimension for member-related lines and statements. | A general-ledger account or a settlement status. |
| **Project** | A cost/revenue dimension for project and mall reporting. | A fund, an account, or an authoritative `spent` balance. |
| **BankAccount** | A specific cooperative bank account and its reconciliation reference, mapped to a cash/bank ledger account. | A fund or a place to store a manually edited “current balance” as the ledger authority. |
| **Source documents** | `Contribution`, `Withdrawal`, `Expense`, `RentalIncome`, `FundTransfer`, and a proposed member-settlement aggregate. They own business workflow and approval state. | Ledger entries. A source document becomes financial history only when posted. |
| **AuditLog** | Append-only evidence of who changed what and when. | A substitute for the ledger or a mutable event store. |

### 6.1 Journal entry boundary

A journal entry is the unit of posting and the unit of balance. Proposed fields:

- `id`
- `entry_date` — accounting date
- `posted_at` — system timestamp
- `source_type` and `source_id` — the business document that caused the posting
- `entry_type` — e.g. contribution, withdrawal, expense, rental income, transfer, opening balance, reversal
- `description`
- `idempotency_key` — unique
- `payload_hash` — detects reuse of a key with different content
- `reversal_of_entry_id` — nullable, unique when present
- `created_by`

The entry is inserted only when it is ready to post. There is no mutable “draft ledger entry” in the core ledger; approval workflows belong to the source document. A source event should normally produce one entry with multiple lines. If a future workflow needs multiple entries, each entry still balances independently and carries its own idempotency key.

### 6.2 Journal line boundary

A journal line is one side of one account movement. Proposed fields:

- `journal_entry_id`
- `line_no` — unique within the entry
- `account_id` — required
- `fund_id`, `member_id`, `project_id`, `bank_account_id` — optional dimensions, validated when present
- `debit_amount`, `credit_amount` — `NUMERIC(15,2)`, non-negative
- `description`

Technical rules:

- exactly one of debit or credit is greater than zero;
- amounts are positive and stored to two decimal places;
- a line cannot have both sides populated or both sides zero;
- an entry has at least two lines;
- the sum of debits equals the sum of credits for each entry;
- dimensions refer to active records at posting time;
- account, fund, member, project, and bank-account references use restrictive foreign keys.

### 6.3 Account boundary

The account is the only entity that determines the economic classification used by the trial balance and financial statements. The chart of accounts is **not defined in this ADR**. Account codes, names, types, normal balances, and whether member balances are equity or liabilities require cooperative/accountant approval before seeding.

The implementation may use approved account **roles** so that business services do not embed account codes:

| Illustrative role | Purpose | Classification status |
|---|---|---|
| Bank/cash control | One per bank account or pooled cash account | Accounting fact, mapping approved per bank account |
| Member refundable balance control | Member share/contribution balances, with member dimension | **Pending cooperative/accountant approval** |
| Operating contribution/income | The ETB 50 operating portion | **Pending** |
| Rental income | Cooperative rental earnings | **Pending** |
| Operating expense | Expense categories and approvals | **Pending** |
| Project construction/asset | Mall/project capital and costs | **Pending capitalization policy** |
| Interfund transfer/equity | Reclassification between fund purposes | **Pending** |
| Opening balance equity | Historical cut-off import | **Pending UBR-15** |

These are candidate roles, not a proposed chart of accounts. The implementation must fail closed if a required mapping has not been approved.

### 6.4 Fund boundary

A fund is a purpose or restriction, not a general-ledger account. The same bank account can hold money for several funds, and one fund can span more than one bank account. Fund balances are derived reporting views over approved fund-affecting lines. If a `current_balance` cache is retained for performance, it is a projection that must reconcile to the journal; it is never the authority. The old `Transaction.balance_after` field must not survive as an independently calculated running balance that can drift from the journal; if a running balance is retained, it is a derived projection with the same reconciliation rule.

A fund transfer is a **balanced journal entry**, not two disconnected one-sided rows. The exact account mapping for a transfer is part of the chart-of-accounts approval. A transfer must not be used to hide an expense, income, or member payout.

If the cooperative later requires self-balancing fund accounting with due-to/due-from accounts, that is a separate design decision and should not be improvised inside Chapter 05.

### 6.5 Member boundary

A member is a party dimension, not a general-ledger account. Member-related journal lines carry `member_id`; the member statement is derived from those lines and the member’s share history. A single member control account can be reconciled to the sum of member subledger lines.

The member statement must keep these separate until UBR-14 is resolved:

- share capital (12 shares at the approved nominal value);
- recurring member/project contributions;
- operating contributions (where attributable);
- withdrawals/payouts;
- pending or unverified documents that have not posted.

It must not display a single “refundable balance” or imply a payout formula that the cooperative has not approved.

### 6.6 Project boundary

A project is a cost/revenue dimension, not a fund and not an account. Project spend is derived from project-tagged journal lines. `project.spent` may be a cache, but it is not the authority. A project budget is a planning figure, not a ledger balance.

Project financing is a source event with an approved posting rule: it may be a fund transfer, a cooperative contribution, or another approved funding movement. The capitalization policy (asset versus expense) is unresolved and must be approved before project postings go live.

### 6.7 Bank account boundary

A bank account is a specific cooperative account mapped to a cash/bank ledger account. Journal lines that affect that account carry `bank_account_id`. Bank reconciliation compares the ledger account balance and tagged lines to the bank statement.

A bank account is not a fund. A bank account balance is not a fund balance. The system must support more than one bank account and must not assume that all cooperative money sits in one account.

### 6.8 Source-document boundary

Business documents own workflow and approval state. The ledger owns posted financial history. The proposed relationship is:

```text
Contribution (RECORDED/VERIFIED/DISPUTED)
        └── posting rule ──> JournalEntry + JournalLines

Withdrawal (PENDING/APPROVED/PAID/REJECTED)
        └── payment posting ──> JournalEntry + JournalLines

Expense / RentalIncome / FundTransfer
        └── posting rule ──> JournalEntry + JournalLines

MemberSettlement (proposed separate aggregate)
        └── payment posting(s) ──> JournalEntry + JournalLines
```

No service other than the posting service may insert journal entries or lines. A source document must not be marked financially complete merely because its status changed; the posting must exist.

### 6.9 Member exit versus financial settlement

Membership exit and settlement completion are separate domain concerns.

- `Member.status` describes the membership relationship: `ACTIVE`, `EXITED`, `SUSPENDED`.
- A separate settlement aggregate (working name `MemberSettlement` or `ExitSettlement`) describes the financial settlement: amount approved, approval state, payment state, and payment references.
- A member can be `EXITED` while a settlement is still open. The cooperative may then owe money to an exited member; that must be visible as an outstanding liability/obligation, not hidden by the member status.
- A settlement can be paid after exit. A settlement should not be marked complete merely because the member row changed.
- The current contract couples them: `docs/service_contracts.md:119-123` says `mark_paid()` calls `member_service.exit_member()` for an exit payout. The current service also exits a member without creating any settlement record (`backend/app/services/member_service.py:329-430`). Both behaviors assume a coupling that has not been approved.
- The recommended technical model is two state machines with an explicit link. Whether cooperative policy requires payment before exit is an unresolved policy decision; it should be configurable or enforced by an explicit approval rule, not by overloading `Member.status`.
- The ledger records a payout when it is paid. The member statement shows membership status and settlement status separately.

Proposed settlement states are illustrative only: `OPEN`, `PENDING_APPROVAL`, `APPROVED`, `PARTIALLY_PAID`, `PAID`, `CLOSED`, `CANCELLED`. The cooperative must approve the actual states and whether installments are allowed (UBR-1). The amount must be entered/approved under cooperative rules; no formula is assumed.

### 6.10 Posting lifecycle

1. The business service validates the source document and its state transition.
2. It resolves the approved posting rule and account/dimension IDs.
3. It builds an entry with at least two lines.
4. It validates amounts, dates, active accounts, active dimensions, and debit/credit equality.
5. It acquires the necessary locks and checks the idempotency key.
6. It inserts the entry and lines in the caller’s database transaction.
7. It updates any permitted projections (for example a fund view cache) in the same transaction.
8. It writes the audit event and returns the posted entry.

The posting service does not commit independently; the API/application transaction boundary owns commit and rollback. If any step fails, no partial posting is visible.

### 6.11 Balancing validation

Balancing must be validated twice:

- **Service validation** for a clear domain error before SQL is issued.
- **PostgreSQL validation** as a defense against direct SQL or a future service bug.

PostgreSQL cannot express “sum of child rows equals the sibling sum” as a simple `CHECK` constraint. The proposed database mechanism is a deferred constraint trigger on `journal_lines` that checks each affected entry at transaction commit, plus a trigger/constraint that an entry has at least two lines. The service must still perform the same check so users receive a useful error.

The database must also enforce:

- `debit_amount >= 0` and `credit_amount >= 0`;
- exactly one side is strictly positive;
- `NUMERIC(15,2)` amounts, never floating point;
- unique `line_no` per entry;
- at least two lines per entry;
- a valid account reference;
- valid dimension references.

### 6.12 Corrections and reversals

Posted entries and lines are never updated or deleted.

To correct a posting:

1. Insert a reversal entry that mirrors the original: each debit becomes a credit, each credit becomes a debit, with the same accounts and dimensions and the same amounts.
2. Set `reversal_of_entry_id` to the original entry.
3. Record a reason and audit event.
4. If a corrected value is needed, post a new entry with the corrected values and link it to the same source document.

Proposed safeguards:

- at most one reversal per original entry, enforced by a partial unique index on `reversal_of_entry_id`;
- a reversal cannot itself be reversed; a new correction entry is required;
- the reversal entry date is not earlier than the original entry date (proposed safeguard, not approved accounting policy);
- the original remains visible and unchanged;
- the source document’s status may change (for example a contribution becomes `DISPUTED`), but that does not rewrite the ledger.

### 6.13 Idempotency and concurrency

Every posting command must carry an idempotency key. For service-generated postings, the key should be deterministic from the source aggregate and action, for example `contribution:<id>:post:v1`. For manual entries, the client supplies a key. The database enforces a unique constraint on `idempotency_key`.

The service stores a payload hash. If the same key is replayed with the same payload, it returns the existing entry. If the same key is replayed with a different payload, it raises a conflict. This prevents retries from double-posting.

Additional safeguards:

- lock the source document row and check its state before posting;
- use conditional updates such as `UPDATE ... WHERE status = 'APPROVED'` for payment transitions;
- enforce one posting per source event with a unique source/entry-type constraint where the workflow is one-to-one;
- lock any projection row that is updated in the same transaction;
- use PostgreSQL transactions and unique constraints rather than application-only checks.

For approximately 150 members, row locks plus unique constraints are sufficient. Serializable isolation or event sourcing is not required.

### 6.14 Historical protection

- Posted journal entries and lines are append-only.
- PostgreSQL triggers reject `UPDATE`, `DELETE`, and `TRUNCATE` on journal entries/lines, audit logs, and share history.
- Foreign keys use `RESTRICT`; financial tables do not cascade-delete.
- The runtime database role receives only the privileges it needs: `SELECT`/`INSERT` on ledger and audit tables, with no `UPDATE`/`DELETE`/`TRUNCATE` on protected history.
- Account codes are stable identifiers. Display-name changes are audited; historical lines keep their account IDs.
- Effective-dated configuration is read as of the relevant business date. A config change must not rewrite historical postings.
- Share history is append-only snapshots; member exit appends an extinguishing record rather than deleting or rewriting prior shares.
- Member, fund, project, and bank-account records are deactivated, not deleted.

---

## 7. Operational walkthroughs

The following entries are illustrative. Bracketed account names are placeholders pending chart-of-accounts approval. They are not approved classifications.

### 7.1 Member deposit / contribution

When a deposit is recognized under the approved verification rule:

```text
Dr  [Bank/cash]                         350.00
    Cr  [Member refundable control]              300.00   member dimension
    Cr  [Operating contribution/income]           50.00   operating dimension
```

The current ETB 300 + ETB 50 split is a confirmed current arrangement, not a permanent formula. If the cooperative decides that `RECORDED` contributions must not affect the authoritative ledger, the deposit remains a non-ledger pending document until verification; if it decides to recognize at recording, the posting rule must say so. This is UBR-9/UBR-16 and is not decided here.

### 7.2 Withdrawal or exit payout

After approval and payment:

```text
Dr  [Member refundable control]          X.XX    member dimension
    Cr  [Bank/cash]                              X.XX
```

`X.XX` is the manually approved amount under cooperative rules. No payout formula, deduction, waiting period, or installment schedule is assumed (UBR-1). Partial withdrawals remain disabled unless the cooperative enables them (UBR-8). The member exit event and the settlement/payment event are separate; see §6.9.

### 7.3 Expense

```text
Dr  [Approved expense account]           X.XX    fund/project dimensions as approved
    Cr  [Bank/cash or payable]                   X.XX
```

Expense approval thresholds and category policy remain unresolved (UBR-13). The ledger records the approved expense; it does not invent an approval chain.

### 7.4 Fund transfer

A fund transfer is one balanced reclassification entry between the source and destination fund dimensions. The exact accounts depend on the approved chart; for example, if the cooperative models fund balances as approved equity/transfer accounts:

```text
Dr  [Destination fund balance/transfer account]   X.XX   destination fund
    Cr  [Source fund balance/transfer account]           X.XX   source fund
```

It must not be posted as two independent one-sided rows that merely happen to share a date and amount.

### 7.5 Project financing

```text
Dr  [Project construction/asset account]  X.XX    project dimension
    Cr  [Bank/cash or approved funding account]   X.XX
```

Whether project spending is capitalized as an asset or expensed is an unresolved accounting policy. A fund transfer into a project fund is a separate reclassification, not a substitute for the project cost entry.

### 7.6 Rental income

```text
Dr  [Bank/cash or receivable]             X.XX    rental/bank dimensions
    Cr  [Rental income]                            X.XX   rental/project dimensions
```

Rental income belongs to the cooperative, not to individual members (UBR-3). The allocation between operating expenses, maintenance, mall construction, and any reserve is unresolved (UBR-18); it must be an explicit approved transfer, not an automatic split.

### 7.7 Reversal

If the original entry was:

```text
Dr  [Bank/cash]                          100.00
    Cr  [Rental income]                          100.00
```

the reversal is:

```text
Dr  [Rental income]                      100.00
    Cr  [Bank/cash]                              100.00
```

The reversal links to the original and is audited. The original is not edited.

### 7.8 Member statement

A member statement is a query over posted lines tagged with the member ID, plus separate share-history and settlement-status information. It must show:

- share capital and recurring contributions separately until UBR-14 is resolved;
- posted transactions only in the ledger section;
- pending/unverified documents in a clearly separate section;
- settlement status separate from membership status;
- no implied payout formula or combined refundable balance.

### 7.9 Trial balance

A trial balance lists each account’s total debits and credits for the selected period. Because every posted entry is balanced, the sum of all debit balances equals the sum of all credit balances. If the equality fails, the ledger is corrupt and must be investigated; it must not be “fixed” by editing entries.

### 7.10 Reconciliation

The proposed reconciliation set is:

1. **Trial balance:** total debits = total credits by account.
2. **Bank reconciliation:** bank account ledger balance and tagged lines vs bank statement.
3. **Member control reconciliation:** member control account balance vs sum of member subledger lines.
4. **Fund reconciliation:** derived fund view vs underlying fund-tagged lines; any cached `current_balance` vs the same.
5. **Source-document reconciliation:** posted entries vs approved source documents; detect missing or duplicate postings.

A single-entry ledger can perform only a fund-total reconciliation; it cannot honestly perform items 1, 3, or 4 as accounting controls.

---

## 8. Required classification

### 8.1 Confirmed business rules

These are established facts from the current cooperative requirements. “Current” means the value may change by cooperative decision; it is not a permanent formula.

1. The cooperative has approximately 150 members and membership is currently closed.
2. Each member currently holds 12 shares associated with a paid-up balance of ETB 60,000, based on a current nominal value of ETB 5,000 per share.
3. Members currently contribute ETB 300 toward member/project equity and ETB 50 toward union operating expenses.
4. Members deposit funds directly into the cooperative union’s commercial bank account.
5. Investment and property profits do not belong to individual members. Cooperative income supports normal union operating expenses, and remaining rental-project income is intended for the mall project.
6. Members may leave the cooperative, receive their refundable money under the cooperative’s applicable rules, and have their shares extinguished. Their historical records must remain available and must not be deleted.
7. All financial accounts, shares, and contributions operate in Ethiopian Birr (ETB).
8. Member contribution balances do not accrue interest.
9. No profit or dividend is distributed to individual members.
10. The cooperative currently has no approved payout formula, contribution penalty schedule, partial-withdrawal policy, or rental-allocation formula.

Rules 1–9 are confirmed requirements. Rule 10 is a statement about the current decision state, not a policy.

### 8.2 Unresolved decisions requiring cooperative approval

The following must be resolved before the corresponding workflow is implemented or enabled. They are not engineering choices.

| ID | Decision | Why it matters to the accounting model |
|---|---|---|
| **UBR-1** | Exit payout formula, deductions, waiting period, installments | Determines the approved settlement amount and payment schedule. The ledger must not calculate it. |
| **UBR-2** | Contribution frequency, due dates, arrears, penalties | Determines whether contribution documents represent obligations or only received deposits. |
| **UBR-8** | Partial withdrawal without exit | Determines whether an active member may reduce a refundable balance. Feature remains disabled by default. |
| **UBR-9 / UBR-16** | Deposit verification and unidentified inflows | Determines the recognition point and whether a pending/clearing account is needed. |
| **UBR-10** | Fiscal year definition | Determines reporting periods and period-close reports. |
| **UBR-11** | Suspension status and sanctions | Determines whether suspended members can contribute or be paid. |
| **UBR-12** | Maximum/voluntary contributions | Determines how excess deposits are classified. |
| **UBR-13** | Expense approval thresholds | Determines who may approve a posting and whether multi-signature approval is required. |
| **UBR-14** | Share capital vs recurring contribution relationship | Determines whether member balances are combined, how statements present them, and what is refundable. |
| **UBR-15** | Opening balance cut-off and import format | Determines the opening journal entries and historical completeness. |
| **UBR-17** | Exit permanence and readmission | Determines whether `EXITED` is permanent and how a returning member is represented. |
| **UBR-18** | Rental allocation, reserve, mall funding | Determines the approved transfer/allocation entries and whether a reserve account exists. |
| **Chart of accounts** | Account codes, names, types, normal balances | Required before any posting rule can be seeded. |
| **Member balance classification** | Equity vs liability vs another approved classification | Required for the balance sheet and member control reporting. |
| **Contribution classification** | Revenue vs equity vs another approved classification | Required for the income statement and fund reporting. |
| **Exit vs settlement sequencing** | May a member exit before settlement is paid? | Determines whether the two state machines are independent by default or linked by policy. |
| **Fund model** | Are funds management dimensions or self-balancing accounting entities? | Determines whether a simple dimension model is sufficient or due-to/due-from accounts are required. |
| **Reporting scope** | Is a true trial balance/financial statement required? | Determines whether Option A is necessary or Option B is an honest scope reduction. |

### 8.3 Proposed technical and domain invariants enforceable in code and/or PostgreSQL

These are proposed safeguards. They do not create cooperative policy.

**Journal integrity**

1. Every posted journal entry has at least two lines.
2. Each line has exactly one positive side: debit or credit.
3. All journal amounts are `NUMERIC(15,2)`; no floating point.
4. For every entry, `SUM(debit_amount) = SUM(credit_amount)`.
5. An entry’s lines reference valid, active accounts and valid dimensions.
6. A posted entry and its lines cannot be updated, deleted, or truncated.
7. A reversal mirrors the original amounts and dimensions, links to the original, and is unique per original.
8. A reversal cannot itself be reversed.
9. Every posting has a unique idempotency key; replay with the same payload returns the existing entry, while a different payload conflicts.
10. A source event cannot produce duplicate postings; one-to-one source workflows enforce this with a unique constraint or a locked state transition.

**Business-document integrity**

11. A ledger posting is created only by the posting service, never directly by an API route or unrelated service.
12. A source document must be in a valid state before posting; invalid transitions are rejected.
13. Member exit and settlement are separate state machines; neither status is used as proof of the other.
14. A payout is posted only after the approved payment event; no formula is calculated while UBR-1 is unresolved.
15. Partial withdrawals are blocked unless the cooperative enables them.
16. Unverified or unidentified deposits are never assigned to a member automatically.

**Configuration and money**

17. Monetary config values must be finite decimals with approved scale; `NaN`, infinity, and malformed values are rejected.
18. Effective-dated config records cannot overlap for the same key.
19. “Current” config means the record effective on the query date, not merely the row with `effective_to IS NULL`.
20. Missing required config fails closed; no silent share-value, share-count, contribution, or payout fallback exists.
21. Business values are not hardcoded in application code; approved values are effective-dated configuration or approved posting rules.

**Historical protection**

22. Audit logs and share history are append-only and protected against `UPDATE`, `DELETE`, and `TRUNCATE`.
23. Financial foreign keys use `RESTRICT`; no cascade deletion.
24. The runtime database role has no `UPDATE`/`DELETE`/`TRUNCATE` privilege on protected history.
25. Opening balances are posted only from an approved cut-off import; no automatic opening-balance seeding is permitted while UBR-15 is unresolved.

**Reconciliation**

26. Cached fund/project balances are derived projections and must reconcile to journal lines.
27. Trial balance equality is checked and reported; a failure is an integrity incident, not a correction by editing.
28. Bank reconciliation matches bank-account-tagged lines to statement evidence.

---

## 9. Consequences

### If Option A is approved

- Chapter 05 gains a small journal schema, posting service, chart-of-accounts bootstrap, and posting rules.
- Chapter 07 can implement a true trial balance and member statements.
- The cooperative must approve account classifications and posting rules before financial go-live.
- The implementation must include PostgreSQL tests for the deferred balance trigger, immutability triggers, idempotency, and reconciliation.
- Documentation must be updated so it no longer describes the one-sided `Transaction` table as double-entry.

### If Option B is approved

- The existing fund-ledger shape can be retained, with added grouping, idempotency, bank-account references, and immutability.
- The domain model, service contracts, and implementation plan must explicitly describe single-entry semantics.
- Chapter 07’s trial-balance gate must be replaced with a fund reconciliation gate.
- The cooperative must accept that account-level financial statements may be prepared outside the ERP.
- The system must not claim double-entry integrity.

### In either case

- No payout formula, contribution penalty, or rental allocation is implemented while the relevant UBR is unresolved.
- No opening balances are imported without an approved cut-off.
- Production remains **NO-GO** until the foundation remediation plan’s production-blocking items are complete.
- Chapter 05 remains **CONDITIONAL GO** after the accounting model and foundation gates are accepted.

---

## 10. Decision requested

**Proposed decision:** adopt Option A, a true balanced journal with a small approved chart of accounts and fund/member/project/bank dimensions, subject to the cooperative approvals listed in §8.2.

**If Option A is not approved:** adopt Option B explicitly, remove all double-entry and trial-balance claims, and revise the Chapter 05/07 gates before implementation.

**If neither is approved:** do not implement Chapter 05. The current hybrid must not proceed.

### Human review checklist

- [ ] Accounting model: Option A or Option B.
- [ ] Chart of accounts and account classifications.
- [ ] Member refundable balance classification (equity/liability/other).
- [ ] Contribution recognition point and treatment of unverified deposits.
- [ ] Exit settlement state model and whether exit may precede settlement.
- [ ] Payout formula, deductions, waiting period, and installments (UBR-1).
- [ ] Partial withdrawal policy (UBR-8).
- [ ] Share capital vs recurring contribution relationship (UBR-14).
- [ ] Opening balance cut-off and import format (UBR-15).
- [ ] Rental allocation and reserve policy (UBR-18).
- [ ] Fiscal year and reporting scope (UBR-10).
- [ ] Fund model: dimensions or self-balancing funds.

---

## 11. References

- `docs/domain_model.md:14-15` — immutability and double-entry claim.
- `docs/database_schema.md:162-194` — one-sided `Transaction` table.
- `docs/service_contracts.md:81-101` — transaction and contribution contracts.
- `docs/service_contracts.md:111-134` — withdrawal, fund transfer, and reconciliation contracts.
- `docs/implementation_plan.md:49-62` — Chapter 05/07 gates.
- `docs/OPEN_QUESTIONS.md:25-59` — confirmed requirements and UBR register.
- `docs/OPEN_QUESTIONS.md:131-142` — implementation blocking matrix.
- `ARCHITECTURE.md:314-393` — money movement, fund rules, and balance formulas.
- `ARCHITECTURE.md:968-986` — database principles and seed claim.
- `ARCHITECTURE.md:1043-1119` — business-rule classification and configurable decisions.
- `backend/app/models/transaction.py:1-33` and `backend/app/models/fund.py:1-42` — unimplemented ledger placeholders.
- `backend/app/models/__init__.py:23-32` — downstream models not registered.
- `backend/app/services/member_service.py:329-430` — current exit behavior without settlement.
- `backend/tests/conftest.py:29-47` — SQLite test engine.
- `backend/scripts/postgres_member_integration.py:1-10` — manual PostgreSQL smoke test.



## 12. Implementation Status and Policy Approval

**Implementation Status:** Implemented provisionally in the application.

**Decision Status:** PROPOSED — Pending Cooperative and Accounting Review.

The application currently implements the proposed double-entry accounting
architecture, including journal entries, a chart of accounts, and ledger
services.

The implementation of this architecture does not constitute formal approval
of the cooperative's accounting policies.

The following financial classifications and policies remain subject to
validation by the cooperative's authorized representatives and a qualified
accounting professional:

- Member contributions and refundable member balances.
- Share capital and the treatment of member shares.
- Operating contributions and operating expenses.
- Project funds and property-related assets.
- Rental income and its allocation.
- Opening balances and historical financial records.
- Member exit, settlement, and refund calculations.

The software implementation must not be interpreted as confirmation that
these classifications comply with the cooperative's bylaws or applicable
accounting requirements.

The ADR must remain PROPOSED until the accounting model has been reviewed
and formally approved through the cooperative's authorized decision-making
process.
