<#
.SYNOPSIS
    Verified PostgreSQL database restoration with decryption and automated ledger reconciliation for Windows.
.DESCRIPTION
    Validates SHA-256 checksum, decrypts AES-256 archives if encrypted, terminates open connections,
    restores database, and executes automated double-entry ledger reconciliation drill.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true, Position=0)]
    [string]$BackupFile,
    [string]$HostName = $(if ($env:PGHOST) { $env:PGHOST } else { "localhost" }),
    [int]$Port = $(if ($env:PGPORT) { [int]$env:PGPORT } else { 5432 }),
    [string]$User = $(if ($env:PGUSER) { $env:PGUSER } else { "coop_user" }),
    [string]$Database = $(if ($env:PGDATABASE) { $env:PGDATABASE } else { "coop_erp" }),
    [string]$EncryptionKey = $env:BACKUP_ENCRYPTION_KEY,
    [string]$EncryptionKeyFile = $env:BACKUP_ENCRYPTION_KEY_FILE,
    [switch]$Force
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path $BackupFile)) {
    Write-Error "Backup file not found: $BackupFile"
    exit 1
}

$BackupFile = (Resolve-Path -LiteralPath $BackupFile).ProviderPath
# 1. Verify companion SHA-256 Checksum
$ChecksumPath = "$BackupFile.sha256"
if (-not (Test-Path -LiteralPath $ChecksumPath)) { throw "Missing companion checksum." }
if (Test-Path -LiteralPath $ChecksumPath) {
    Write-Host "Verifying SHA-256 checksum..." -ForegroundColor Cyan
    $ExpectedHash = (Get-Content $ChecksumPath).Split(" ")[0].Trim().ToLower()
    $ActualHash = (Get-FileHash -Path $BackupFile -Algorithm SHA256).Hash.ToLower()
    if ($ExpectedHash -ne $ActualHash) {
        Write-Error "CHECKSUM MISMATCH! Expected: $ExpectedHash, Got: $ActualHash. Aborting restore."
        exit 1
    }
    Write-Host "SHA-256 Checksum Verified OK." -ForegroundColor Green
}

# 2. Confirmation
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

if ($Database -notmatch '^[A-Za-z_][A-Za-z0-9_-]*$') { throw "Invalid target database name." }
$WorkGzip = $BackupFile
$TempGzip = $null
$TempSql = Join-Path ([System.IO.Path]::GetTempPath()) ("restore_" + [System.Guid]::NewGuid().ToString() + ".sql")

try {
    # 3. Decrypt if file ends with .enc
    if ($BackupFile.EndsWith(".enc")) {
        Write-Host "=== Decrypting AES-256 Archive ===" -ForegroundColor Cyan
        $Passphrase = $EncryptionKey
        if (-not $Passphrase -and $EncryptionKeyFile -and (Test-Path $EncryptionKeyFile)) {
            $Passphrase = (Get-Content $EncryptionKeyFile -Raw).Trim()
        }
        if (-not $Passphrase) {
            $Passphrase = Read-Host "Enter backup archive decryption passphrase" -MaskInput
        }

        $TempGzip = Join-Path ([System.IO.Path]::GetTempPath()) ("restore_" + [System.Guid]::NewGuid().ToString() + ".sql.gz")
        if (Get-Command openssl -ErrorAction SilentlyContinue) {
            $PreviousSecret = $env:COOP_ARCHIVE_KEY
            try {
                $env:COOP_ARCHIVE_KEY = $Passphrase
                & openssl enc -d -aes-256-cbc -salt -pbkdf2 -iter 100000 -in $BackupFile -out $TempGzip -pass env:COOP_ARCHIVE_KEY
            } finally { $env:COOP_ARCHIVE_KEY = $PreviousSecret }
            if ($LASTEXITCODE -ne 0) { throw "Decryption failed via openssl" }
        } else {
            # Pure .NET AES-256 Decryption fallback
            $fsIn = [System.IO.File]::OpenRead($BackupFile)
            $header = [byte[]]::new(8)
            $fsIn.Read($header, 0, 8) | Out-Null
            $salt = [byte[]]::new(16)
            $fsIn.Read($salt, 0, 16) | Out-Null

            $derive = New-Object System.Security.Cryptography.Rfc2898DeriveBytes($Passphrase, $salt, 100000, [System.Security.Cryptography.HashAlgorithmName]::SHA256)
            $aes = [System.Security.Cryptography.Aes]::Create()
            $aes.KeySize = 256
            $aes.Key = $derive.GetBytes(32)
            $aes.IV = $derive.GetBytes(16)

            $cs = New-Object System.Security.Cryptography.CryptoStream($fsIn, $aes.CreateDecryptor(), [System.Security.Cryptography.CryptoStreamMode]::Read)
            $fsOut = [System.IO.File]::Create($TempGzip)
            $cs.CopyTo($fsOut)
            $fsOut.Close()
            $cs.Close()
            $fsIn.Close()
        }
        $WorkGzip = $TempGzip
    }

    # 4. Decompress and Stream to psql
    Write-Host "=== Restoring Database from $BackupFile ===" -ForegroundColor Cyan
    $inFile = [System.IO.File]::OpenRead($WorkGzip)
    $gzip = New-Object System.IO.Compression.GZipStream($inFile, [System.IO.Compression.CompressionMode]::Decompress)
    $outFile = [System.IO.File]::Create($TempSql)
    $gzip.CopyTo($outFile)
    $gzip.Close()
    $outFile.Close()
    $inFile.Close()

    Write-Host "=== Terminating Open Connections ===" -ForegroundColor Cyan
    & psql -h $HostName -p $Port -U $User -d postgres -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '$Database' AND pid <> pg_backend_pid();"
    if ($LASTEXITCODE) { throw "Unable to disconnect target sessions" }
    & psql -h $HostName -p $Port -U $User -d $Database -X --single-transaction -v ON_ERROR_STOP=1 -f $TempSql
    if ($LASTEXITCODE -ne 0) { throw "psql restore failed with exit code $LASTEXITCODE" }

    Write-Host "=== Post-Restoration Sanity Check ===" -ForegroundColor Green
    & psql -h $HostName -p $Port -U $User -d $Database -c "SELECT schema_name FROM information_schema.schemata WHERE schema_name = 'coop'; SELECT version_num AS current_migration_revision FROM coop.alembic_version; SELECT count(*) AS total_users FROM coop.users; SELECT count(*) AS total_accounts FROM coop.accounts; SELECT count(*) AS total_journal_entries FROM coop.journal_entries;"

    if ($LASTEXITCODE) { throw "Restored database inventory failed" }
    $PythonExe = Join-Path $PSScriptRoot "..\backend\.venv\Scripts\python.exe"
    if (-not (Test-Path $PythonExe)) { throw "Restore verification requires the backend virtual environment." }
    Push-Location (Join-Path $PSScriptRoot "..\backend")
    try {
        & $PythonExe -m app.verify_restore $HostName $Port $User $Database
        if ($LASTEXITCODE) { throw "Post-restore audit or ledger verification failed." }
    } finally { Pop-Location }
    Write-Host "=== Restoration and Financial Reconciliation Complete (PASS) ===" -ForegroundColor Green
}
finally {
    if ($TempGzip -and (Test-Path $TempGzip)) { Remove-Item -Path $TempGzip -Force }
    if (Test-Path $TempSql) { Remove-Item -Path $TempSql -Force }
}
