# Setup and operations

[Documentation](../README.md) · [Release review and recovery](release-review.md) · [Launch checklist](../business/launch-checklist.md)

Run commands from the repository root. Use the [root Compose file](../../docker-compose.yml). The earlier configuration under `infrastructure/` is outside the verified deployment path.

## Option A · Disposable rehearsal

Use a test workstation with Docker running Linux containers, Compose supporting `!override`, PowerShell 7.2 or newer, Node.js 22 with npm, and Google Chrome. Keep loopback port 47592 free. The [verification script](../../scripts/verify_release.ps1) supplies temporary secrets and separate database and document volumes.

```powershell
npm --prefix frontend ci
pwsh -NoProfile -File scripts/verify_release.ps1
```

The script builds the stack, checks readiness and Nginx, exercises synthetic workflows, opens desktop and phone views, then checks the audit chain and ledger. It tears down its temporary project including its volumes. Browser screenshots go to `frontend/test-results/stage/`. A failed run should be investigated before continuing.

## Option B · Persistent local installation

For a fresh evaluation, use an isolated Docker host. Check that the fixed volume `coop_pgdata`, container names and port 3000 are available. An existing volume could contain real records. For an upgrade, first read the [migration and key preservation instructions](release-review.md).

1. Copy [the environment template](../../.env.example) to a new private `.env` at the root. Never overwrite an existing environment. Store a separate protected recovery copy.
2. Fill all six fields using independent generated values. For a new installation, 32 random bytes encoded as 64 hexadecimal characters work for each field except `MFA_KEYS`. For that field use a Fernet key. A local Python installation can generate one with `python -c "import secrets,base64; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"`. Keep terminal output private.
3. Ensure the container user with UID 1000 can write to `backend/storage`. Start the application.

```sh
docker compose config --quiet
docker compose up --build --detach --wait
docker compose ps --all
```

4. Expect the migration service to exit successfully. The database, API and frontend should be healthy. Visit [readiness](http://127.0.0.1:3000/ready) and [the local workspace](http://127.0.0.1:3000/). Sign in as `admin` using the bootstrap password. Set a new password, enroll MFA and secure the recovery codes.
5. Remove the bootstrap value from the private environment. Run `docker compose up --detach --wait` to refresh the initialization container. Verify a fresh sign-in and create individual accounts for the pilot.

## Routine checks

```sh
docker compose exec -T backend python -m app.cli verify-audit
docker compose exec -T backend python -m app.cli verify-ledger
```

Investigate any failed check before posting further entries. For startup problems use `docker compose logs --tail 50 migrate backend frontend` locally. Redact logs before sharing. Stop with `docker compose stop` and resume with `docker compose start` for an unchanged installation. Avoid volume deletion.

## Backup and recovery

The PostgreSQL service is internal. Run maintenance tools from an authorized environment with database connectivity, PostgreSQL clients, OpenSSL and the backend Python environment. Supply the database connection and key file as described in the [release review](release-review.md).

| Task | Windows | Linux |
| --- | --- | --- |
| Archive database | [backup_db.ps1](../../scripts/backup_db.ps1) | [backup_db.sh](../../scripts/backup_db.sh) |
| Restore to a separate database | [restore_db.ps1](../../scripts/restore_db.ps1) | [restore_db.sh](../../scripts/restore_db.sh) |

Capture a matching copy of the vault directory and preserve the corresponding keys independently. Limit writes during the snapshot. Store the encrypted archive, checksum and vault copy off-site. Rehearse the restore on an isolated target, verify the ledger and open a known document. Record elapsed time and the latest transaction recovered. The local rehearsal does not establish a recovery guarantee.
