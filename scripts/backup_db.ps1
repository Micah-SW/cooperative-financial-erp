<#
.SYNOPSIS
    Automated PostgreSQL backup with gzip compression, optional AES-256-CBC encryption,
    and SHA-256 checksum for Windows.
.DESCRIPTION
    Dumps the cooperative database, applies gzip compression, optionally encrypts via AES-256,
    generates companion SHA-256 checksums, and manages archive directory structures.
#>
[CmdletBinding()]
param(
    [string]$BackupDir = "./backups",
    [string]$HostName = $(if ($env:PGHOST) { $env:PGHOST } else { "localhost" }),
    [int]$Port = $(if ($env:PGPORT) { [int]$env:PGPORT } else { 5432 }),
    [string]$User = $(if ($env:PGUSER) { $env:PGUSER } else { "coop_backup" }),
    [string]$Database = $(if ($env:PGDATABASE) { $env:PGDATABASE } else { "coop_erp" }),
    [switch]$AllowPlaintext,
    [int]$RetentionDays = 30,
    [string]$EncryptionKey = $env:BACKUP_ENCRYPTION_KEY,
    [string]$EncryptionKeyFile = $env:BACKUP_ENCRYPTION_KEY_FILE
)

$ErrorActionPreference = "Stop"

$Passphrase = $EncryptionKey
if (-not $Passphrase -and $EncryptionKeyFile -and (Test-Path $EncryptionKeyFile)) {
    $Passphrase = (Get-Content $EncryptionKeyFile -Raw).Trim()
}

if ($EncryptionKeyFile -and !$Passphrase) { throw "Backup key file missing or empty" }
if (!$Passphrase -and !$AllowPlaintext) { throw "Backup encryption key required. Use -AllowPlaintext only for disposable fixtures." }
$BackupDir = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($BackupDir)
$DailyDir = Join-Path $BackupDir "daily"
$WalDir = Join-Path $BackupDir "wal_archive"
$CheckpointDir = Join-Path $BackupDir "checkpoints"

foreach ($dir in @($BackupDir, $DailyDir, $WalDir, $CheckpointDir)) {
    if (-not (Test-Path $dir)) {
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
    }
}

$Timestamp = Get-Date -Format "yyyyMMdd_HHmmss_fffffff"
$BaseFileName = "coop_erp_backup_${Timestamp}"
$GzipPath = Join-Path $DailyDir "${BaseFileName}.sql.gz"
$TempSqlPath = Join-Path $BackupDir "temp_${Timestamp}.sql"

Write-Host "=== [$(Get-Date -Format o)] Starting Database Backup ===" -ForegroundColor Cyan
Write-Host "Target Cluster : $User@$HostName`:$Port/$Database"
Write-Host "Backup Root    : $BackupDir"
Write-Host "Daily Archives : $DailyDir"

try {
    # 1. Run pg_dump to temporary uncompressed file
    & pg_dump -h $HostName -p $Port -U $User -d $Database --clean --if-exists --no-owner --no-privileges -f $TempSqlPath
    if ($LASTEXITCODE -ne 0) { throw "pg_dump failed with exit code $LASTEXITCODE" }

    # 2. Compress with .NET GZipStream
    $inFile = [System.IO.File]::OpenRead($TempSqlPath)
    $outFile = [System.IO.File]::Create($GzipPath)
    $gzip = New-Object System.IO.Compression.GZipStream($outFile, [System.IO.Compression.CompressionLevel]::Optimal)
    $inFile.CopyTo($gzip)
    $gzip.Close()
    $outFile.Close()
    $inFile.Close()
    Remove-Item -Path $TempSqlPath -Force

    # 3. Optional AES-256-CBC Encryption
    $FinalArtifactPath = $GzipPath
    if ($Passphrase) {
        Write-Host "Applying AES-256 Archive Encryption..." -ForegroundColor Cyan
        $EncryptedPath = "${GzipPath}.enc"
        if (Get-Command openssl -ErrorAction SilentlyContinue) {
            $PreviousSecret = $env:COOP_ARCHIVE_KEY
            try {
                $env:COOP_ARCHIVE_KEY = $Passphrase
                & openssl enc -aes-256-cbc -salt -pbkdf2 -iter 100000 -in $GzipPath -out $EncryptedPath -pass env:COOP_ARCHIVE_KEY
            } finally { $env:COOP_ARCHIVE_KEY = $PreviousSecret }
            if ($LASTEXITCODE -ne 0) { throw "openssl encryption failed" }
            Remove-Item -Path $GzipPath -Force
            $FinalArtifactPath = $EncryptedPath
        } else {
            # Pure .NET AES-256 CBC Fallback
            $salt = [byte[]]::new(16)
            [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($salt)
            $derive = New-Object System.Security.Cryptography.Rfc2898DeriveBytes($Passphrase, $salt, 100000, [System.Security.Cryptography.HashAlgorithmName]::SHA256)
            $aes = [System.Security.Cryptography.Aes]::Create()
            $aes.KeySize = 256
            $aes.Key = $derive.GetBytes(32)
            $aes.IV = $derive.GetBytes(16)

            $fsOut = [System.IO.File]::Create($EncryptedPath)
            # Write "Salted__" header + salt
            $header = [System.Text.Encoding]::ASCII.GetBytes("Salted__")
            $fsOut.Write($header, 0, 8)
            $fsOut.Write($salt, 0, 16)

            $cs = New-Object System.Security.Cryptography.CryptoStream($fsOut, $aes.CreateEncryptor(), [System.Security.Cryptography.CryptoStreamMode]::Write)
            $fsIn = [System.IO.File]::OpenRead($GzipPath)
            $fsIn.CopyTo($cs)
            $cs.Close()
            $fsOut.Close()
            $fsIn.Close()
            Remove-Item -Path $GzipPath -Force
            $FinalArtifactPath = $EncryptedPath
        }
    }

    # 4. Compute SHA-256 Checksum on final artifact
    $ChecksumPath = "$FinalArtifactPath.sha256"
    $FinalFileName = Split-Path -Leaf $FinalArtifactPath
    $Hash = (Get-FileHash -Path $FinalArtifactPath -Algorithm SHA256).Hash.ToLower()
    "$Hash  $FinalFileName" | Out-File -FilePath $ChecksumPath -Encoding ascii

    $FileSize = (Get-Item $FinalArtifactPath).Length / 1MB
    Write-Host "=== Backup Completed Successfully ===" -ForegroundColor Green
    Write-Host "Artifact      : $FinalArtifactPath"
    Write-Host ("Size          : {0:N2} MB" -f $FileSize)
    Write-Host "SHA-256 Hash  : $Hash"
    Write-Host "Checksum File : $ChecksumPath"

    Write-Warning "Database archive only. Preserve the matched vault files and keys separately. Verify off-site copies, immutability and restoration independently."

    # 6. Retention Pruning
    if ($RetentionDays -gt 0) {
        $Cutoff = (Get-Date).AddDays(-$RetentionDays)
        Get-ChildItem -Path $DailyDir -Filter "coop_erp_backup_*" | Where-Object { $_.LastWriteTime -lt $Cutoff } | Remove-Item -Force
    }
}
catch {
    if (Test-Path $TempSqlPath) { Remove-Item -Path $TempSqlPath -Force }
    if (Test-Path $GzipPath) { Remove-Item -LiteralPath $GzipPath -Force }
    Write-Error "Backup failed: $_"
    exit 1
}
