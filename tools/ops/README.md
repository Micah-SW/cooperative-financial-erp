# Cooperative operations tools

Build with Go 1.25 on Windows, Linux or macOS. From this directory run `go test ./...` and `go build -o bin/ ./cmd/...`. Add .exe to Windows binary names. Use a private folder outside the repository for all operational data.

## 1. ERP Sentinel

Run `bin/sentinel -url https://erp.example.org -disk /srv -vault /srv/vault -daily /srv/backups/daily -min-mib 1024 -max-age 26h -json` from a scheduler. A nonzero exit means a failed check or configuration error. Point probes at trusted endpoints. Use HTTPS off loopback. The service user needs directory listing access.

The API, database connectivity and migration status come from /api/v1/health. An unknown revision triggers an alert. The disk is local to the probe. Vault and daily checks run only when paths are supplied. They check a populated directory and modification time of a nonempty encrypted archive respectively. They cannot certify decryption, worker status or recovery.
