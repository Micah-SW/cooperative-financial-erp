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

## Daily control notifications

Set `ERP_ALERT_URL` on the backend to the cooperative’s approved HTTPS receiver. Supply `ERP_ALERT_TOKEN` separately for bearer authentication if required. Keep both values out of Git. Delivery defaults to disabled. A receiver must accept JSON POST requests, acknowledge with HTTP 2xx, deduplicate by the Idempotency-Key header and avoid redirects. Confirm the operator has approved the destination before enabling it.

The worker checks every 15 minutes and delivers up to five unacknowledged daily assurance reports, newest first, including historical reports. Each message contains a day, status, failed check names and nonzero issue counts. A failed delivery stops that cycle and is retried later. **Enterprise desk → Operations** shows whether delivery is configured and the latest success and failure times. Confirm a clear report, a synthetic incident and recovery in the receiving system. Monitor missed daily reports from outside the application because a stopped worker cannot notify its own outage.

## Independent database and vault rehearsal

Run `pwsh -NoProfile -File scripts/verify_release.ps1` in a separate process with Docker, Chrome and frontend dependencies installed. The rehearsal freezes the synthetic application, inventories database rows and verifies vault decryption. It stops the original database, restores a custom dump into another PostgreSQL cluster, provisions runtime privileges again and copies encrypted documents to a fresh volume. The restricted application identity verifies audit integrity, ledger totals, every document and the row digest. A restarted API must report the expected schema, accept the fictional administrator login and return a matching authenticated download. On upgrade, rerun the migration service before starting the API to grant the runtime role read access to the version table. Production readiness rejects an outdated or unreadable schema. Synthetic containers and volumes are disposable, including the unencrypted transfer dump.

Both clusters run on the same Docker host with rehearsal keys. The rehearsal does not recover escrowed keys, off-site storage, proxy configuration or a lost host. For deployment, recover onto a separate machine, compare the latest recovered transaction and elapsed time with agreed objectives and obtain operator sign-off before redirecting traffic.
