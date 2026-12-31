#Requires -Version 7.2
param([switch]$Keep,[switch]$CheckBrowser)
if ($Keep -and !$IsWindows) { throw 'Retained credentials require Windows DPAPI.' }
$retained = $false
$env:ERP_ALERT_URL = ''
$env:ERP_ALERT_TOKEN = ''
$ErrorActionPreference = 'Stop'
$project = 'wanza' + [guid]::NewGuid().ToString('N').Substring(0,12)
$override = Join-Path ([IO.Path]::GetTempPath()) "$project.yml"
$root = Split-Path $PSScriptRoot -Parent
Push-Location $root
function Invoke-ReleaseCompose {
    & docker compose --project-name $project -f docker-compose.yml -f $override @args
    if ($LASTEXITCODE) { throw "Compose failed during $($args[0])" }
}
$attempted = $false
try {
    foreach ($key in 'POSTGRES_PASSWORD','SECRET_KEY','RUNTIME_DB_PASSWORD','COOP_VAULT_MASTER_KEY','BOOTSTRAP_ADMIN_PASSWORD') {
        Set-Item "env:$key" ([Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32)))
    }
    $env:MFA_KEYS = ([Convert]::ToBase64String([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))).Replace('/','_').Replace('+','-')
    $env:COOP_DISPOSABLE = 'yes'
    $env:DRILL_ORIGIN = 'http://127.0.0.1:47593'
    $env:COMPOSE_PROGRESS = 'plain'
    @"
services:
  db:
    container_name: $project-db
    environment:
      POSTGRES_DB: wanza_disposable
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U coop_user -d wanza_disposable"]
  migrate:
    environment:
      DATABASE_URL: postgresql+asyncpg://coop_user:`${POSTGRES_PASSWORD}@db:5432/wanza_disposable
  backend:
    container_name: $project-backend
    environment:
      DATABASE_URL: postgresql+asyncpg://coop_app:`${RUNTIME_DB_PASSWORD}@db:5432/wanza_disposable
    volumes: !override
      - documents:/app/storage
  frontend:
    container_name: $project-frontend
    ports: !override
      - "127.0.0.1:47593:80"
volumes:
  pgdata:
    name: $project-postgres
  documents:
    name: $project-documents
"@ | Set-Content -LiteralPath $override
    Invoke-ReleaseCompose config --quiet
    $attempted = $true
    Invoke-ReleaseCompose build backend migrate frontend
    Invoke-ReleaseCompose up --detach --wait db
    Invoke-ReleaseCompose run --rm --no-deps migrate
    $env:WANZA_PASSWORD = 'Wt7!' + [guid]::NewGuid().ToString('N')
    Get-Content -Raw -Encoding utf8 backend/tests/company_fixture.py | docker compose --project-name $project -f docker-compose.yml -f $override run --no-deps --rm -T --env WANZA_PASSWORD --env COOP_DISPOSABLE --entrypoint python backend -
    if ($LASTEXITCODE) { throw 'Company setup failed' }
    Invoke-ReleaseCompose up --detach --no-deps --wait backend frontend
    $health = Invoke-RestMethod "$env:DRILL_ORIGIN/api/v1/health" -TimeoutSec 10
    if ($health.migration.status -ne 'up_to_date' -or !$health.migration.current_revision -or
        $health.migration.current_revision -ne $health.migration.expected_head) {
        throw 'Wanza schema verification failed. Check the backend image and runtime migration-table access.'
    }
    Invoke-ReleaseCompose exec -T backend python -m app.cli verify-audit
    Invoke-ReleaseCompose exec -T backend python -m app.cli verify-ledger
    # A separate database inside this new disposable cluster proves the dump can be restored.
    Invoke-ReleaseCompose exec -T db pg_dump -U coop_user -Fc -f /tmp/wanza.dump wanza_disposable
    Invoke-ReleaseCompose exec -T db createdb -U coop_user wanza_recovery
    Invoke-ReleaseCompose exec -T db pg_restore -U coop_user --exit-on-error --single-transaction -d wanza_recovery /tmp/wanza.dump
    Invoke-ReleaseCompose exec -T backend sh -ec 'export DATABASE_URL="${DATABASE_URL%/*}/wanza_recovery"; python -m app.cli verify-ledger; python -m app.cli verify-audit'
    Invoke-ReleaseCompose exec -T db dropdb -U coop_user wanza_recovery
    Invoke-ReleaseCompose exec -T db rm /tmp/wanza.dump
    Write-Host 'Verified isolated PostgreSQL backup and recovery.'
    if ($CheckBrowser) {
        Push-Location frontend
        try {
            & node tests/wanza.mjs
            if ($LASTEXITCODE) { throw 'Browser rehearsal failed' }
        } finally { Pop-Location }
    }
    if ($Keep) {
        $dir = Join-Path $env:LOCALAPPDATA $project
        New-Item -ItemType Directory -Path $dir -ErrorAction Stop | Out-Null
        foreach ($name in 'admin','demoofficer') {
            $password = if ($name -eq 'admin') { $env:BOOTSTRAP_ADMIN_PASSWORD } else { $env:WANZA_PASSWORD }
            [pscredential]::new($name,(ConvertTo-SecureString $password -AsPlainText -Force)) | Export-Clixml -LiteralPath (Join-Path $dir "$name.xml")
        }
        Write-Host "Wanza simulation available at $env:DRILL_ORIGIN. Windows credentials saved in $dir"
        Write-Host "To stop the demo run docker stop $project-frontend $project-backend $project-db"
        $retained = $true
    }
} catch {
    if ($attempted) {
        Invoke-ReleaseCompose ps -a
        Invoke-ReleaseCompose logs --tail 20 migrate backend frontend
    }
    throw
} finally {
    try {
        if ($attempted -and !$retained) { Invoke-ReleaseCompose down --volumes --rmi local }
    } finally {
        Remove-Item -LiteralPath $override -ErrorAction SilentlyContinue
        Pop-Location
    }
}
