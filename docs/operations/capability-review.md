# Cooperative ERP capability review

## How to read the roadmap

The **implemented today** column includes the seven [Go operations tools](../../tools/ops/README.md). The **remaining work** column identifies the next development or validation step. Items can have a usable workflow and still need more features or field evidence.

The last scored feature roadmap at `3ed9c9d` covered **108 of 184 points (58.7%)**, up from 89 points (48.4%). These historical scores predate the Go tools. Several tools extend the same capability, so the seven deliveries are shown in the roadmap without adding seven points. The percentage measures the breadth and depth of planned features only. Test outcomes and launch approval are recorded in the [release review](release-review.md).

Scores range from 0 (absent) through 1 (early implementation), 2 (working subset), 3 (main workflow with gaps) and 4 (full scope demonstrated). The separate AI assistant is deferred and excluded. Commercial isolation remains conditional and stays in the denominator for consistency.

[Commit notes](roadmap-progress.md) · [Release checks](release-review.md)

| Area | Earlier score | Baseline score | Baseline feature coverage |
|---|---:|---:|---:|
| Enterprise foundation | 33/52 | 36/52 | 69.2% |
| Intelligence foundation | 19/32 | 22/32 | 68.8% |
| Competitive differentiation | 17/36 | 23/36 | 63.9% |
| Enterprise experience | 14/40 | 19/40 | 47.5% |
| Advanced intelligence | 6/24 | 8/24 | 33.3% |

## Enterprise foundation

| Capability | Earlier score | Baseline score | Implemented today | Remaining work |
|---|---:|---:|---|---|
| Role and permission management | 2/4 | 2/4 | Staff roles and restrictions on seven financial actions | Specialist roles, controlled delegation and independent access review across every module |
| Organizational hierarchy | 2/4 | 3/4 | Branch and department positions with supervisor cycle checks | Position vacancies, temporary assignments and effective-dated transfers |
| Visual business rules | 2/4 | 2/4 | Editable policies for contributions, controls and renewal notices | Preview changes against past transactions and schedule effective dates |
| Historical migration | 2/4 | 2/4 | Staged opening journals and outstanding invoices with independent review | Review historical members, loans and subledger opening totals against signed records |
| Commitment register | 3/4 | 3/4 | Approved trade commitments and budget reservations | Extend commitment control beyond the trade register |
| Payables and receivables | 3/4 | 3/4 | Party statements, aging, settlements and CSV export | Use durable customer and supplier identifiers and reconcile imported balances |
| Assets and depreciation | 3/4 | 3/4 | Asset registration, depreciation and reviewed retirement | Record sales proceeds and correct posted depreciation by reversal |
| Budgets | 3/4 | 3/4 | Branch and department allocations with reviewed revisions | Apply revised ceilings consistently across spending modules |
| Recurring obligations | 3/4 | 3/4 | Recurring supplier bills with end dates and depreciation schedules | Extend beyond supplier bills and depreciation to other recurring journals |
| Identity and documents | 2/4 | 3/4 | Identity dates, renewal prompts and encrypted evidence storage | Associate identity evidence and approvals with a specific submitted revision |
| Data quality | 2/4 | 3/4 | Duplicate indicators using normalized names and phone numbers | Track corrections for duplicate groups and extend quality indicators to reports |
| Cashier close | 3/4 | 3/4 | Counted cash compared with posted movements, including grouped matches | Handle cross-day differences and test mandatory reconciliation at period close |
| Financial controls and recovery | 3/4 | 3/4 | Period controls, independent approvals and isolated database and vault restoration | Prove off-site recovery on the actual destination and collect independent sign-off |

## Intelligence foundation

| Capability | Earlier score | Baseline score | Implemented today | Remaining work |
|---|---:|---:|---|---|
| Analytics and snapshots | 3/4 | 3/4 | Daily observations and historical financial summaries | Backfill historical gaps and document definitions for operational metrics |
| Financial forecasting | 2/4 | 3/4 | Cash, income, expense and surplus estimates with historical comparisons | Validate error ranges on held-out cooperative records |
| Bank matching | 2/4 | 3/4 | Suggested matches with account checks and prior manual decisions | Measure precision by bank and language on manually confirmed outcomes |
| Anomaly detection | 2/4 | 2/4 | Supplier patterns and exception flags for review | Review false positives and include patterns across approvers |
| Cash availability | 2/4 | 2/4 | Weekly inflows, obligations and configurable cash buffers | Establish which deposits and reserves may be spent without double counting restrictions |
| Executive briefings | 3/4 | 3/4 | Board reports with supporting statements and operating indicators | Explain material movements and track management follow-up in board archives |
| Operational monitoring | 2/4 | 3/4 | Worker history, stale-job warnings, Sentinel and the terminal monitor | Exercise the real receiver and monitor the deployment independently of the web service |
| Forecast accuracy | 3/4 | 3/4 | Saved forecast comparisons and historical error estimates | Set model acceptance and retirement thresholds |

## Competitive differentiation

| Capability | Earlier score | Baseline score | Implemented today | Remaining work |
|---|---:|---:|---|---|
| Digital twin | 2/4 | 2/4 | A 13-week cash model with proposed spending and collection delays | Synchronize financing, projects and tenant operations in a shared scenario |
| Monte Carlo simulation | 3/4 | 3/4 | Reproducible parallel trials with linked delay and cost shocks | Validate distributions against actual cash delays, overruns and financing events |
| Decision register | 2/4 | 3/4 | Recorded alternatives and comparisons with signed outcomes | Compare multiple alternatives and track effects across a portfolio |
| Floor plans | 2/4 | 3/4 | Unit layouts with arrears indicators and invoice history | Add inspection evidence and historical occupancy comparisons |
| Construction intelligence | 2/4 | 3/4 | Dated earned-value estimates against linear schedules | Track changes to approved scope and non-linear milestone baselines |
| Document processing | 1/4 | 2/4 | Local English invoice image extraction with manual review | Validate multilingual scans and multipage documents |
| Continuous auditing | 2/4 | 2/4 | Audit verification, exception review and a separate journal inspector | Plan engagements, evidence sampling and scoped investigation access |
| Transaction visualization | 2/4 | 3/4 | Linked journals and related trade records across multiple steps | Extend the trade network across receipts, rent, projects and approvals |
| Historical replay | 1/4 | 2/4 | Journal replay by effective date or posting date | Reconstruct nonfinancial status and historical names alongside journal balances |

## Enterprise experience

| Capability | Earlier score | Baseline score | Implemented today | Remaining work |
|---|---:|---:|---|---|
| Auditor workspace | 3/4 | 3/4 | Finding assignment, responses and independent verification | Add controlled evidence rooms and engagement planning |
| Developer operations | 2/4 | 2/4 | Standalone diagnostics, live probes and recovery rehearsals | Separate diagnostics access from administration and add job-level error triage |
| Technician workspace | 1/4 | 1/4 | Time-limited inspection requests and recorded outcomes | Support durable field identities, offline work and attachment sync |
| Tenant portal | 1/4 | 2/4 | Time-limited statement access and tenant responses | Replace single-use requests with verified persistent tenant accounts |
| Contractor portal | 1/4 | 2/4 | Time-limited statement access and contractor responses | Support ongoing submissions and certificates behind verified partner identity |
| Member application | 2/4 | 3/4 | Personal statements, identity updates and appointment booking | Add verifiable member credentials and broader account self-service |
| Workflow automation | 1/4 | 2/4 | Two to six independent reviewers for operational cases | Add conditional transitions, escalation and substitution with separation of duties |
| Organization onboarding | 2/4 | 3/4 | Organization profile, setup checks and pilot evidence tracking | Connect profile changes to approved calendar configuration and pilot acceptance |
| Multi-branch operations | 1/4 | 1/4 | Branch positions, budgets and encrypted offline submission of review requests | Enforce branch boundaries on reads, writes, exports and background jobs |
| Multi-organization isolation | 0/4 | 0/4 | Single-organization deployments only | Define commercial tenancy and prove isolation across data, jobs and storage |

## Advanced intelligence

| Capability | Earlier score | Baseline score | Implemented today | Remaining work |
|---|---:|---:|---|---|
| Neural forecasting | 1/4 | 1/4 | Evaluation-only neural benchmark with sufficient history | Adopt a model only after adequate data and comparison with the simpler forecast |
| Predictive maintenance | 1/4 | 1/4 | Service interval estimates based on repeated maintenance records | Evaluate actual equipment failure events against predicted service intervals |
| Advanced document understanding | 1/4 | 1/4 | Draft invoice field extraction from supported images | Extend beyond supported invoice formats to document classification and validation |
| Natural-language reporting | 1/4 | 2/4 | Predefined reporting questions and account variance explanations | Broaden governed reporting grammar while keeping the assistant deferred |
| Organization-specific optimization | 1/4 | 1/4 | Payment timing comparisons under cash constraints | Optimize a portfolio of projects with competing constraints |
| External integrations | 1/4 | 2/4 | Limited credit-only ETB camt.053 imports and optional monitoring delivery | Validate real bank extracts and other approved external services |
