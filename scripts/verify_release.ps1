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
    volumes:
      - transfer:/transfer
  recovery:
    image: postgres:16-alpine
    environment:
      POSTGRES_USER: coop_user
      POSTGRES_PASSWORD: `${POSTGRES_PASSWORD}
      POSTGRES_DB: recovered
    networks: [backend_net]
    volumes:
      - restored:/var/lib/postgresql/data
      - transfer:/transfer:ro
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U coop_user -d recovered"]
      interval: 3s
      timeout: 5s
      retries: 20
  backend:
    container_name: $project-backend
    volumes: !override
      - documents:/app/storage
  frontend:
    container_name: $project-frontend
    ports: !override
      - "127.0.0.1:47592:80"
volumes:
  transfer:
  restored:
  restored_docs:
    name: $project-restored-docs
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
    # Freeze all writers before taking both parts of the disposable backup.
    Invoke-ReleaseCompose stop frontend backend
    $before = Invoke-ReleaseCompose run --rm -T --no-deps backend python -m app.verify_recovery |
        Where-Object { $_ -like 'RECOVERY *' }
    if (!$before) { throw 'Missing source inventory' }
    Invoke-ReleaseCompose exec -T db pg_dump -U coop_user -Fc --no-acl -f /transfer/erp.dump coop_erp
    Invoke-ReleaseCompose stop db
    $clock = [Diagnostics.Stopwatch]::StartNew()
    Invoke-ReleaseCompose exec -T recovery pg_restore -U coop_user --no-acl --no-owner --exit-on-error --single-transaction -d recovered /transfer/erp.dump
    Invoke-ReleaseCompose run --rm -T --no-deps --entrypoint sh migrate -ec 'export DATABASE_URL="${DATABASE_URL%@*}@recovery:5432/recovered"; python -m app.provision_runtime'
    # Copy encrypted files into an independent volume. Never mount original documents on the verifier.
    & docker volume inspect "$project-documents" | Out-Null
    if ($LASTEXITCODE) { throw 'Source vault volume missing' }
    & docker run --rm --network none -v "${project}-documents:/source:ro" -v "${project}-restored-docs:/restore" --entrypoint sh postgres:16-alpine -ec 'cp -a /source/. /restore/'
    if ($LASTEXITCODE) { throw 'Vault copy failed' }
    $after = Invoke-ReleaseCompose run --rm -T --no-deps -v "${project}-restored-docs:/app/storage" backend sh -ec 'export DATABASE_URL="${DATABASE_URL%@*}@recovery:5432/recovered"; python -m app.cli verify-ledger && python -m app.cli verify-audit && python -m app.verify_recovery' |
        Where-Object { $_ -like 'RECOVERY *' }
    if (!$after -or $after -ne $before) { throw 'Restored rows or vault inventory differ' }
    Invoke-ReleaseCompose run --rm -T --no-deps -e COOP_DISPOSABLE -e BOOTSTRAP_ADMIN_PASSWORD -v "${project}-restored-docs:/app/storage" backend sh -ec 'export DATABASE_URL="${DATABASE_URL%@*}@recovery:5432/recovered"; python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 & python -m app.verify_recovery --smoke'
    Write-Host "Independent cluster and vault verified in $($clock.Elapsed.TotalSeconds) seconds. $after"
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
