<#
.SYNOPSIS
    Verified PostgreSQL database restoration for Windows.
.DESCRIPTION
    Validates SHA-256 checksum and gzip archive integrity, prompts for confirmation,
    terminates open connections, and restores data with post-restore verification.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true, Position=0)]
    [string]$BackupFile,
    [string]$HostName = $(if ($env:PGHOST) { $env:PGHOST } else { "localhost" }),
    [int]$Port = $(if ($env:PGPORT) { [int]$env:PGPORT } else { 5432 }),
    [string]$User = $(if ($env:PGUSER) { $env:PGUSER } else { "coop_user" }),
    [string]$Database = $(if ($env:PGDATABASE) { $env:PGDATABASE } else { "coop_erp" }),
    [switch]$Force
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path $BackupFile)) {
    Write-Error "Backup file not found: $BackupFile"
    exit 1
}

# Verify SHA-256 Checksum companion if present
$ChecksumPath = "$BackupFile.sha256"
if (Test-Path $ChecksumPath) {
    Write-Host "Verifying SHA-256 checksum..." -ForegroundColor Cyan
    $ExpectedHash = (Get-Content $ChecksumPath).Split(" ")[0].Trim().ToLower()
    $ActualHash = (Get-FileHash -Path $BackupFile -Algorithm SHA256).Hash.ToLower()
    if ($ExpectedHash -ne $ActualHash) {
        Write-Error "CHECKSUM MISMATCH! Expected: $ExpectedHash, Got: $ActualHash. Aborting restore."
        exit 1
    }
    Write-Host "SHA-256 Checksum Verified OK." -ForegroundColor Green
}

# Confirmation
if (-not $Force) {
    Write-Host "======================================================================" -ForegroundColor Yellow
    Write-Host "WARNING: DATABASE RESTORE OVERWRITE" -ForegroundColor Red
    Write-Host "Target: $Database on $HostName`:$Port"
    Write-Host "======================================================================" -ForegroundColor Yellow
    $Confirmation = Read-Host "To confirm restore, type the database name '$Database'"
    if ($Confirmation -ne $Database) {
        Write-Host "Aborted. Confirmation mismatch." -ForegroundColor Red
        exit 1
    }
}

Write-Host "=== Terminating Open Connections ===" -ForegroundColor Cyan
& psql -h $HostName -p $Port -U $User -d postgres -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '$Database' AND pid <> pg_backend_pid();"

# Decompress and Stream to psql
Write-Host "=== Restoring Database from $BackupFile ===" -ForegroundColor Cyan
$TempSql = Join-Path ([System.IO.Path]::GetTempPath()) ("restore_" + [System.Guid]::NewGuid().ToString() + ".sql")

try {
    $inFile = [System.IO.File]::OpenRead($BackupFile)
    $gzip = New-Object System.IO.Compression.GZipStream($inFile, [System.IO.Compression.CompressionMode]::Decompress)
    $outFile = [System.IO.File]::Create($TempSql)
    $gzip.CopyTo($outFile)
    $gzip.Close()
    $outFile.Close()
    $inFile.Close()

    & psql -h $HostName -p $Port -U $User -d $Database -v ON_ERROR_STOP=1 -f $TempSql
    if ($LASTEXITCODE -ne 0) { throw "psql restore failed with exit code $LASTEXITCODE" }

    Write-Host "=== Post-Restoration Sanity Check ===" -ForegroundColor Green
    & psql -h $HostName -p $Port -U $User -d $Database -c "SELECT schema_name FROM information_schema.schemata WHERE schema_name = 'coop'; SELECT version_num AS current_migration_revision FROM coop.alembic_version; SELECT count(*) AS total_users FROM coop.users; SELECT count(*) AS total_configs FROM coop.system_config; SELECT count(*) AS total_accounts FROM coop.accounts; SELECT count(*) AS total_journal_entries FROM coop.journal_entries;"
    Write-Host "=== Restoration Complete ===" -ForegroundColor Green
}
finally {
    if (Test-Path $TempSql) { Remove-Item -Path $TempSql -Force }
}
