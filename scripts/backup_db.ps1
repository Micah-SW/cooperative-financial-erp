<#
.SYNOPSIS
    Automated PostgreSQL backup with gzip compression and SHA-256 checksum for Windows.
.DESCRIPTION
    Dumps the cooperative database, applies gzip compression, generates a SHA-256 hash file,
    and applies retention pruning.
#>
[CmdletBinding()]
param(
    [string]$BackupDir = "./backups",
    [string]$HostName = $(if ($env:PGHOST) { $env:PGHOST } else { "localhost" }),
    [int]$Port = $(if ($env:PGPORT) { [int]$env:PGPORT } else { 5432 }),
    [string]$User = $(if ($env:PGUSER) { $env:PGUSER } else { "coop_user" }),
    [string]$Database = $(if ($env:PGDATABASE) { $env:PGDATABASE } else { "coop_erp" }),
    [int]$RetentionDays = 30
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path $BackupDir)) {
    New-Item -ItemType Directory -Path $BackupDir -Force | Out-Null
}

$Timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
$BackupFileName = "coop_erp_backup_${Timestamp}.sql.gz"
$BackupPath = Join-Path $BackupDir $BackupFileName
$ChecksumPath = "$BackupPath.sha256"
$TempSqlPath = Join-Path $BackupDir "temp_${Timestamp}.sql"

Write-Host "=== [$(Get-Date -Format o)] Starting Database Backup ===" -ForegroundColor Cyan
Write-Host "Target: $User@$HostName`:$Port/$Database"
Write-Host "Output: $BackupPath"

try {
    # Run pg_dump to temporary uncompressed file
    & pg_dump -h $HostName -p $Port -U $User -d $Database --clean --if-exists --no-owner --no-privileges -f $TempSqlPath
    if ($LASTEXITCODE -ne 0) { throw "pg_dump failed with exit code $LASTEXITCODE" }

    # Compress with .NET GZipStream
    $inFile = [System.IO.File]::OpenRead($TempSqlPath)
    $outFile = [System.IO.File]::Create($BackupPath)
    $gzip = New-Object System.IO.Compression.GZipStream($outFile, [System.IO.Compression.CompressionLevel]::Optimal)
    $inFile.CopyTo($gzip)
    $gzip.Close()
    $outFile.Close()
    $inFile.Close()
    Remove-Item -Path $TempSqlPath -Force

    # Compute SHA-256
    $Hash = (Get-FileHash -Path $BackupPath -Algorithm SHA256).Hash.ToLower()
    "$Hash  $BackupFileName" | Out-File -FilePath $ChecksumPath -Encoding ascii

    $FileSize = (Get-Item $BackupPath).Length / 1MB
    Write-Host "=== Backup Completed Successfully ===" -ForegroundColor Green
    Write-Host ("Size: {0:N2} MB" -f $FileSize)
    Write-Host "SHA-256: $Hash"
    Write-Host "Checksum file: $ChecksumPath"

    # Retention Pruning
    if ($RetentionDays -gt 0) {
        $Cutoff = (Get-Date).AddDays(-$RetentionDays)
        Get-ChildItem -Path $BackupDir -Filter "coop_erp_backup_*" | Where-Object { $_.LastWriteTime -lt $Cutoff } | Remove-Item -Force
    }
}
catch {
    if (Test-Path $TempSqlPath) { Remove-Item -Path $TempSqlPath -Force }
    Write-Error "Backup failed: $_"
    exit 1
}
