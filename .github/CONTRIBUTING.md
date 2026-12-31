# Contributing to the cooperative ERP

Start with the [engineering map](../docs/engineering/README.md) and [local setup](../docs/operations/setup.md). Use a short-lived branch and open a focused pull request against main. Include a reproducible example with invented records. Report sensitive issues [privately](SECURITY.md).

## Choose checks for your change

| Change | Local verification |
| --- | --- |
| Backend | In a disposable Python 3.11 environment under `backend`, install with `python -m pip install ".[dev]"`. Set `ENVIRONMENT=test` and `TEST_DATABASE_URL=sqlite+aiosqlite:///:memory:`. Run `python -m pytest -q -m "not postgres"` or the [CI selection](workflows/tests.yml). |
| PostgreSQL | Use the [isolated workflow](workflows/postgres.yml). Migration tests drop tables. Never use a shared database. |
| Frontend | Under `frontend` with Node 22, run `npm ci`, `npm run build` and `npx playwright install chromium`. Set `PW_CHANNEL=chromium` and run `npm run test:ui`. Check desktop, mobile and both themes for interface changes. |
| Documentation | With Go 1.25 under `tools/doccheck`, run `go test ./...` and `go run . ../..`. The checker reads inline local file and image links in root Markdown, active docs and GitHub guides. It skips archived pages, fenced examples, heading anchors and external sites. |

For changes to money movement, include a balanced posting or reversal example, a retry test and a rejected unauthorized attempt. Describe migration and rollback steps for persistent changes. Keep deployment credentials out of tests and workflows. Review dependency proposals against the affected business workflows before merging.
