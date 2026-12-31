# Cooperative operations tools

Build with Go 1.25 on Windows, Linux or macOS. From this directory run `go test ./...` and `go build -o bin/ ./cmd/...`. Add .exe to Windows binary names. Use a private folder outside the repository for all operational data.

## 1. ERP Sentinel

Run `bin/sentinel -url https://erp.example.org -disk /srv -vault /srv/vault -daily /srv/backups/daily -min-mib 1024 -max-age 26h -json` from a scheduler. A nonzero exit means a failed check or configuration error. Point probes at trusted endpoints. Use HTTPS off loopback. The service user needs directory listing access.

The API, database connectivity and migration status come from /api/v1/health. An unknown revision triggers an alert. The disk is local to the probe. Vault and daily checks run only when paths are supplied. They check a populated directory and modification time of a nonempty encrypted archive respectively. They cannot certify decryption, worker status or recovery.

## 2. Vault Guardian

Run `bin/guardian -archive /private/daily/coop_erp_backup_SAMPLE.sql.gz.enc` after each backup. It checks the encrypted file header and streams a SHA-256 comparison with the adjacent .sha256 file. Supply `-sha256 HEX` from a separately protected record to avoid trusting the sidecar. A matching digest alone cannot prove authenticity or recoverability.

Run `bin/guardian -rehearse ../..` only from this directory in a trusted checkout. This executes the repository's PowerShell 7.2+ release drill, builds disposable Docker services on port 47592 and uses the [release rehearsal prerequisites](../../docs/operations/setup.md). Schedule it separately from archive checks. It restores synthetic PostgreSQL data and encrypted documents into a second cluster and volume and verifies retrieval. It never restores the selected archive. Keep rehearsal logs private and test actual off-site recovery separately.

## 3. Ledger Inspector

Use a restricted read-only connection to a consistent PostgreSQL snapshot. From this directory run `psql -X -q -v ON_ERROR_STOP=1 -f snapshot.sql | bin/inspector` with pipeline failure propagation, or use `-file /private/snapshot.csv`. Add `-head HEX` to require an independently recorded audit head for the same snapshot. No credentials are consumed by Inspector.

Checks cover ordered entries, contiguous line numbers starting at one, one positive side per line, two-decimal ETB arithmetic, balancing per journal, audit sequence and predecessor links. The export omits names and payloads. Run the backend's full verify-audit and verify-ledger checks as well. Link checks alone cannot authenticate payloads or prove snapshot completeness.

## 4. Operator CLI

`bin/erp help` lists the same commands bundled in one executable. Use `bin/erp sentinel -h` for flags and `bin/erp doctor` to report the platform, build revision when available and presence of optional tools on PATH. Doctor does not contact services or print environment values. All commands preserve their standalone exit status.

## 5. Simulation engine

Run `bin/erp simulate -plan example.plan -runs 100000 -workers 4 -seed 817`. Supply 13 weekly start dates and nonnegative ETB strings. Cash minus the buffer is the initial available amount. The baseline excludes the proposed payment. The stressed path pays it in the selected week with maximum percentage overrun and maximum collection delay in weeks. EarliestFeasible searches all 13 payment weeks. An empty date means none.

Each seeded trial uses a common stress percentile for delay and cost. BreachPercent is the share of paths with a negative week-end available balance. P05 and Median summarize trial minima. These are assumption-driven scenarios. The Go generator differs from the backend generator. Increasing concurrency preserves Go results for a fixed seed.

## 6. Live operations monitor

Use `bin/erp monitor -url https://erp.example.org -interval 10s` in an ANSI terminal. All Sentinel probe options apply. Submit an empty line to refresh, c to reset history or q to quit. The display retains 30 samples and four state transitions in memory. An exclamation mark indicates a sample with alerts. For logs use `-plain -count 6`. A bounded run exits unsuccessfully when the last sample has active alerts.
