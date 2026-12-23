<#
Local development helper. Uses a private PostgreSQL cluster in .tools\pgdata on port 54329,
trusting connections from this machine only. Never use this cluster for real data.

  .\scripts\dev.ps1 setup | db-start | db-stop | api | web | check
#>
param([Parameter(Mandatory)][ValidateSet('setup','db-start','db-stop','api','web','check')][string]$Task)

$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$tools = Join-Path $root '.tools'
$pg = Join-Path $tools 'pgsql\bin'
$data = Join-Path $tools 'pgdata'
$api = Join-Path $root 'apps\api'
$py = Join-Path $api '.venv\Scripts\python.exe'
$port = 54329

function Assert-Success { if ($LASTEXITCODE -ne 0) { throw "command failed with exit code $LASTEXITCODE" } }

function Start-Database {
    & "$pg\pg_ctl.exe" -D $data status *> $null
    if ($LASTEXITCODE -ne 0) {
        # Hidden window: the server must not hold this console's output open.
        # WaitForExit, not -Wait: -Wait also waits for the server process that pg_ctl leaves running.
        $launcher = Start-Process "$pg\pg_ctl.exe" -WindowStyle Hidden -PassThru -ArgumentList @(
            '-D', "`"$data`"", '-l', "`"$tools\postgres.log`"",
            '-o', "`"-p $port -c listen_addresses=127.0.0.1`"", '-w', 'start')
        $launcher.WaitForExit()
    }
    & "$pg\pg_isready.exe" -h 127.0.0.1 -p $port -q
    Assert-Success
}

function Set-MigrationUrl {
    $env:HS_MIGRATION_DATABASE_URL = "postgresql+psycopg://postgres@127.0.0.1:$port/huntscout"
}

switch ($Task) {
    'setup' {
        if (-not (Test-Path "$pg\initdb.exe")) { throw "PostgreSQL binaries not found in $pg (see README)" }
        if (-not (Test-Path $py)) { python -m venv "$api\.venv"; Assert-Success }
        & $py -m pip install -q -r "$api\requirements.lock"; Assert-Success
        & $py -m pip install -q --no-deps -e $api; Assert-Success
        if (-not (Test-Path "$data\PG_VERSION")) {
            & "$pg\initdb.exe" -D $data -U postgres -A trust -E UTF8 --no-locale; Assert-Success
        }
        Start-Database
        $exists = & "$pg\psql.exe" -h 127.0.0.1 -p $port -U postgres -tAc "select 1 from pg_database where datname='huntscout'"
        if ($exists -ne '1') { & "$pg\createdb.exe" -h 127.0.0.1 -p $port -U postgres huntscout; Assert-Success }
        if (-not (Test-Path "$api\.env")) {
            $secret = & $py -c "import secrets; print(secrets.token_urlsafe(48))"
            @("HS_ENV=local", "HS_AUTH_MODE=dev", "HS_DEV_JWT_SECRET=$secret",
              "HS_DATABASE_URL=postgresql+psycopg://huntscout_app@127.0.0.1:$port/huntscout") |
                Set-Content -Encoding ascii "$api\.env"
        }
        # The key that encrypts stored data-source credentials. Losing it means entering
        # those credentials again, so it is created once and never replaced.
        if (-not (Select-String -Path "$api\.env" -Pattern '^HS_SECRET_KEY=' -Quiet)) {
            $key = & $py -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
            Assert-Success
            Add-Content -Encoding ascii "$api\.env" "HS_SECRET_KEY=$key"
        }
        Set-MigrationUrl
        Push-Location $api; try { & $py -m alembic upgrade head; Assert-Success } finally { Pop-Location }
        Push-Location "$root\apps\web"; try { npm ci; Assert-Success } finally { Pop-Location }
    }
    'db-start' { Start-Database }
    'db-stop' { & "$pg\pg_ctl.exe" -D $data -w stop; Assert-Success }
    'api' {
        Start-Database
        Push-Location $api
        try { & $py -m uvicorn huntscout.main:create_app --factory --host 127.0.0.1 --port 8000 --reload }
        finally { Pop-Location }
    }
    'web' { Push-Location "$root\apps\web"; try { npm run dev } finally { Pop-Location } }
    'check' {
        Start-Database
        Push-Location $api
        try {
            & $py -m ruff check .; Assert-Success
            & $py -m ruff format --check .; Assert-Success
            & $py -m mypy; Assert-Success
            & $py -m pytest -q; Assert-Success
        } finally { Pop-Location }
        Push-Location "$root\apps\web"
        try { npm run lint; Assert-Success; npm run typecheck; Assert-Success; npm test; Assert-Success; npm run build; Assert-Success }
        finally { Pop-Location }
    }
}
