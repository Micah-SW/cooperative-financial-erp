#Requires -Version 7.2
# Run in its own PowerShell process. All names, keys and data are disposable.
$env:ERP_ALERT_URL = ''
$env:ERP_ALERT_TOKEN = ''
$ErrorActionPreference = 'Stop'
$project = 'erptest' + [guid]::NewGuid().ToString('N').Substring(0,12)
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
    $env:DRILL_ORIGIN = 'http://127.0.0.1:47592'
    $env:COMPOSE_PROGRESS = 'plain'
    @"
services:
  db:
    container_name: $project-db
  backend:
    container_name: $project-backend
    volumes: !override
      - documents:/app/storage
  frontend:
    container_name: $project-frontend
    ports: !override
      - "127.0.0.1:47592:80"
volumes:
  pgdata:
    name: $project-postgres
  documents:
    name: $project-documents
"@ | Set-Content -LiteralPath $override
    Invoke-ReleaseCompose config --quiet
    $attempted = $true
    Invoke-ReleaseCompose up --detach --build --wait --wait-timeout 300
    Invoke-ReleaseCompose exec -T frontend nginx -t
    $probe = Invoke-WebRequest "$env:DRILL_ORIGIN/ready"
    if (($probe.Content | ConvertFrom-Json).status -ne 'ready' -or !$probe.Headers['Content-Security-Policy']) {
        throw 'Readiness or headers failed'
    }
    Push-Location backend
    try {
        & node ../frontend/tests/stage.mjs
        if ($LASTEXITCODE) { throw 'Workspace verification failed' }
    } finally { Pop-Location }
    Invoke-ReleaseCompose exec -T backend python -m app.cli verify-audit
    Invoke-ReleaseCompose exec -T backend python -m app.cli verify-ledger
} catch {
    if ($attempted) {
        Invoke-ReleaseCompose ps -a
        Invoke-ReleaseCompose logs --tail 20 migrate backend frontend
    }
    throw
} finally {
    try {
        if ($attempted) { Invoke-ReleaseCompose down --volumes --rmi local }
    } finally {
        Remove-Item -LiteralPath $override -ErrorAction SilentlyContinue
        Pop-Location
    }
}
