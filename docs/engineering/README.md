# Engineering map

[Documentation](../README.md) · [Setup](../operations/setup.md) · [Release review](../operations/release-review.md)

```mermaid
flowchart LR
  Browser --> Web["Nginx and React"]
  Web -->|/api/v1| API["FastAPI"]
  API -->|coop_app| DB[(PostgreSQL)]
  API --> Vault["Document storage"]
  Init["Migration job"] -->|owner| DB
```

| Concern | Start with | Related implementation |
| --- | --- | --- |
| Navigation and permissions | [React routes](../../frontend/src/App.tsx) | [API routing](../../backend/app/api/router.py) and [dependencies](../../backend/app/core/dependencies.py) |
| User experience | [Pages](../../frontend/src/pages/) and [shared components](../../frontend/src/components/) | [Styling](../../frontend/src/index.css) and [language files](../../frontend/src/locales/) |
| Requests and validation | [Browser API clients](../../frontend/src/api/) | [API handlers](../../backend/app/api/v1/) and [schemas](../../backend/app/schemas/) |
| Financial behavior | [Services](../../backend/app/services/) | [Models](../../backend/app/models/) and [migrations](../../backend/alembic/versions/) |
| Initialization | [Container startup](../../backend/docker-entrypoint.sh) | [Runtime role](../../backend/app/provision_runtime.py) and [MFA rotation](../../backend/app/rotate_mfa.py) |
| Verification | [Backend tests](../../backend/tests/) | [Browser tests](../../frontend/tests/) and [Compose rehearsal](../../scripts/verify_release.ps1) |

## Before merging

- Use synthetic records. Point both `TEST_DATABASE_URL` and `DATABASE_URL` at a dedicated, disposable PostgreSQL test database before backend integration tests. Run from `backend/` with its development environment activated.
- From `frontend/`, run `npm ci`, `npm run build` and `npm run test:ui`. Run the [isolated rehearsal](../operations/setup.md) for cross-service changes.
- Include evidence for authorization failures, retries and financial reconciliation when changing a posting workflow. Record any untested paths.
- Update the relevant operating guide when configuration or user behavior changes. Keep keys, financial records and production screenshots out of Git.
