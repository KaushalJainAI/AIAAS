<#
.SYNOPSIS
  One command to a working local AIAAS world (Windows).

.EXAMPLE
  .\scripts\dev.ps1 up
  .\scripts\dev.ps1 up -NoDocker
  .\scripts\dev.ps1 up -Fresh
  .\scripts\dev.ps1 up -Mock          # frontend only (Phase 4 mock mode is deferred; API calls will fail)
  .\scripts\dev.ps1 down
  .\scripts\dev.ps1 up -DryRun        # print the plan, change nothing

.DESCRIPTION
  `up` makes the venv if missing, installs if needed, generates the two
  local keys into Backend\.env.local if blank, runs check_env (lenient),
  migrates, seeds via `manage.py seed_world`, starts backend + frontend,
  waits for both, and prints URLs + where the demo logins are. Pids and
  logs land in .devsetup\ so `down` stops exactly what `up` started.
  -NoDocker   skip Redis (local settings already default to in-memory
              channels; Docker only adds a shared Redis)
  -Fresh      delete the local SQLite database(s) and reseed from scratch
  -Mock       start the web app only, no backend (Phase 4 is deferred —
              there is no recorded-response mode yet, so API calls fail;
              this exists so the switch is there to fill in honestly)
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet('up', 'down', 'help')]
    [string]$Action = 'help',
    [switch]$NoDocker,
    [switch]$Fresh,
    [switch]$Mock,
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $Root 'Backend'
$FrontendDir = Join-Path $Root 'better-n8n-frontend'
$StateDir = Join-Path $Root '.devsetup'
$EnvLocal = Join-Path $BackendDir '.env.local'
$EnvExample = Join-Path $BackendDir '.env.example'
$BackendUrl = 'http://127.0.0.1:8000'
$FrontendUrl = 'http://localhost:5173'

function Step([string]$Msg) { Write-Host "==> $Msg" -ForegroundColor Cyan }
function Warn([string]$Msg) { Write-Host "WARN: $Msg" -ForegroundColor Yellow }

function Get-Python {
    $venvPy = Join-Path $BackendDir 'venv\Scripts\python.exe'
    if (Test-Path $venvPy) { return $venvPy }
    $py = Get-Command py -ErrorAction SilentlyContinue
    if ($py) { return 'py' }
    $python = Get-Command python -ErrorAction SilentlyContinue
    if ($python) { return 'python' }
    throw 'No python found. Install Python 3.11+ from https://www.python.org and re-run.'
}

function Set-EnvLocalValue([string]$Name, [string]$Value) {
    $lines = @(Get-Content $EnvLocal)
    $found = $false
    for ($i = 0; $i -lt $lines.Count; $i++) {
        if ($lines[$i] -match "^\s*$([regex]::Escape($Name))\s*=") {
            $lines[$i] = "$Name=$Value"
            $found = $true
        }
    }
    if (-not $found) { $lines += "$Name=$Value" }
    Set-Content -Path $EnvLocal -Value $lines -Encoding utf8
}

function Get-EnvLocalValue([string]$Name) {
    if (-not (Test-Path $EnvLocal)) { return '' }
    foreach ($line in (Get-Content $EnvLocal)) {
        if ($line -match "^\s*$([regex]::Escape($Name))\s*=\s*(.*)$") {
            $v = ($Matches[1] -split '\s+#')[0].Trim()
            # `KEY=   # comment` (the .env.example shape) is blank, not set.
            if ($v.StartsWith('#')) { return '' }
            return $v
        }
    }
    return ''
}

function Ensure-EnvLocal([string]$Python) {
    if ($DryRun) { Step "DryRun: would ensure $EnvLocal has SECRET_KEY + CREDENTIAL_ENCRYPTION_KEY"; return }
    if (-not (Test-Path $EnvLocal)) {
        Step 'Creating Backend\.env.local from .env.example'
        Copy-Item $EnvExample $EnvLocal
    }
    if ((Get-EnvLocalValue 'DATABASE_URL') -eq '' -and (Get-Content $EnvLocal -Raw) -match '(?m)^\s*DATABASE_URL\s*=\s*#') {
        # Comment-as-value would parse as a bogus DSN scheme in server and check_env.
        Set-EnvLocalValue 'DATABASE_URL' ''
    }
    if (-not (Get-EnvLocalValue 'SECRET_KEY')) {
        $bytes = New-Object byte[] 48
        [System.Security.Cryptography.RandomNumberGenerator]::Create().GetRandomValues($bytes)
        $secret = [Convert]::ToBase64String($bytes)
        Step 'Generating SECRET_KEY into .env.local'
        Set-EnvLocalValue 'SECRET_KEY' $secret
    }
    if (-not (Get-EnvLocalValue 'CREDENTIAL_ENCRYPTION_KEY')) {
        Step 'Generating CREDENTIAL_ENCRYPTION_KEY into .env.local'
        $fernet = & $Python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
        if ($LASTEXITCODE -ne 0 -or -not $fernet) {
            throw 'Could not generate a Fernet key (is cryptography installed in the venv?). Install requirements first, then re-run.'
        }
        Set-EnvLocalValue 'CREDENTIAL_ENCRYPTION_KEY' ($fernet.Trim())
    }
}

function Wait-Http([string]$Url, [int]$Seconds = 60) {
    $deadline = (Get-Date).AddSeconds($Seconds)
    while ((Get-Date) -lt $deadline) {
        try {
            $r = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 5
            if ($r.StatusCode -lt 500) { return $true }
        } catch {
            if ($_.Exception.Response -and [int]$_.Exception.Response.StatusCode -lt 500) { return $true }
        }
        Start-Sleep -Seconds 2
    }
    return $false
}

function Stop-PidFile([string]$Name) {
    $pidFile = Join-Path $StateDir "$Name.pid"
    if (-not (Test-Path $pidFile)) { return }
    $pidValue = (Get-Content $pidFile -Raw).Trim()
    if ($pidValue -match '^\d+$') {
        $proc = Get-Process -Id ([int]$pidValue) -ErrorAction SilentlyContinue
        if ($proc) {
            Step "Stopping $Name (pid $pidValue)"
            # /T kills the process tree (npm -> vite), not just the wrapper.
            & taskkill.exe /PID $pidValue /T /F 2>$null | Out-Null
        }
    }
    Remove-Item $pidFile -ErrorAction SilentlyContinue
}

function Invoke-Down {
    Step 'dev down'
    if (Test-Path $StateDir) {
        Stop-PidFile 'frontend'
        Stop-PidFile 'backend'
        $redisMarker = Join-Path $StateDir 'redis-started.txt'
        if (Test-Path $redisMarker) {
            Step 'Removing dev Redis container started by dev up'
            & docker rm -f aiaas-devsetup-redis 2>$null | Out-Null
            Remove-Item $redisMarker -ErrorAction SilentlyContinue
        }
    } else {
        Write-Host 'Nothing to stop (no .devsetup state).'
    }
    Write-Host 'dev down: done.'
}

function Invoke-Up {
    if (-not (Test-Path $BackendDir)) { throw "Backend folder not found at $BackendDir" }
    $Python = Get-Python
    $VenvPy = Join-Path $BackendDir 'venv\Scripts\python.exe'

    if ($DryRun) {
        Step 'DryRun plan:'
        Write-Host "  python:          $Python"
        Write-Host "  venv:            $(if (Test-Path $VenvPy) { $VenvPy } else { '(would create Backend\venv)' })"
        Write-Host "  env file:        $EnvLocal (generated keys if blank)"
        Write-Host "  docker/redis:    $(if ($NoDocker) { 'skipped (-NoDocker)' } else { 'docker compose redis if Docker is available' })"
        Write-Host "  fresh:           $Fresh"
        Write-Host "  mock (no backend): $Mock"
        Write-Host '  then: check_env --lenient, migrate, seed_world, start backend+frontend, wait, print URLs'
        return
    }

    if ($Fresh) {
        $dbUrl = Get-EnvLocalValue 'DATABASE_URL'
        if ($dbUrl -match 'postgres') {
            throw '-Fresh refuses to touch a Postgres DATABASE_URL. Unset DATABASE_URL in Backend\.env.local to use local SQLite.'
        }
        Step 'Fresh: removing local SQLite databases'
        foreach ($db in @('db.sqlite3', 'checkpoints.sqlite3')) {
            $p = Join-Path $BackendDir $db
            if (Test-Path $p) { Remove-Item $p -Force }
            foreach ($extra in @("$p-wal", "$p-shm")) {
                if (Test-Path $extra) { Remove-Item $extra -Force }
            }
        }
    }

    # Venv + dependencies.
    if (-not (Test-Path $VenvPy)) {
        Step 'Creating Backend\venv'
        & $Python -m venv (Join-Path $BackendDir 'venv')
        if ($LASTEXITCODE -ne 0) { throw 'venv creation failed.' }
    }
    $venvCreated = -not (Test-Path (Join-Path $BackendDir 'venv\Lib\site-packages\django'))
    if ($venvCreated) {
        Step 'Installing backend requirements (first run)'
        & $VenvPy -m pip install -r (Join-Path $BackendDir 'requirements.txt')
        if ($LASTEXITCODE -ne 0) { throw 'pip install failed.' }
    }

    Ensure-EnvLocal $VenvPy

    # Redis via Docker unless -NoDocker. Local settings default to in-memory
    # channels, so Docker being absent is a warning, not a failure.
    $useRedis = $false
    if (-not $NoDocker -and -not $Mock) {
        if (Get-Command docker -ErrorAction SilentlyContinue) {
            Step 'Starting dev Redis container (aiaas-devsetup-redis)'
            & docker run -d --name aiaas-devsetup-redis -p 6379:6379 redis:7-alpine 2>$null | Out-Null
            if ($LASTEXITCODE -eq 0) {
                $useRedis = $true
                New-Item -ItemType Directory -Force $StateDir | Out-Null
                Set-Content -Path (Join-Path $StateDir 'redis-started.txt') -Value 'docker run aiaas-devsetup-redis'
            } else { Warn 'Docker present but Redis container did not start; continuing without Redis.' }
        } else {
            Warn 'Docker not found; continuing without Redis (in-memory channels). Pass -NoDocker to silence this.'
        }
    }

    New-Item -ItemType Directory -Force $StateDir | Out-Null
    Push-Location $BackendDir
    try {
        Step 'check_env (lenient for dev; strict form is what deploy uses)'
        & $VenvPy manage.py check_env --lenient
        if ($LASTEXITCODE -ne 0) { Warn 'check_env --lenient still failed; keys are probably missing. Continuing anyway.' }

        if (-not $Mock) {
            Step 'Migrating'
            & $VenvPy manage.py migrate --noinput
            if ($LASTEXITCODE -ne 0) { throw 'migrate failed (see output above).' }
            Step 'Seeding demo world'
            & $VenvPy manage.py seed_world
            if ($LASTEXITCODE -ne 0) { throw 'seed_world failed (see output above).' }
        }
    } finally { Pop-Location }

    if (-not $Mock) {
        Step 'Starting backend'
        $env:USE_REDIS_CHANNEL_LAYER = $(if ($useRedis) { 'True' } else { 'False' })
        if ($useRedis) { $env:REDIS_URL = 'redis://127.0.0.1:6379/0' }
        $backendLog = Join-Path $StateDir 'backend.log'
        $backendErr = Join-Path $StateDir 'backend.err.log'
        $backend = Start-Process -FilePath $VenvPy `
            -ArgumentList 'manage.py', 'runserver', '127.0.0.1:8000', '--noreload' `
            -WorkingDirectory $BackendDir -RedirectStandardOutput $backendLog `
            -RedirectStandardError $backendErr -PassThru -WindowStyle Hidden
        Set-Content -Path (Join-Path $StateDir 'backend.pid') -Value $backend.Id
        if (-not (Wait-Http "$BackendUrl/api/health/")) {
            throw "Backend did not answer at $BackendUrl/api/health/ within 60s. Log: $backendErr"
        }
    } else {
        Warn '-Mock: Phase 4 (recorded mock mode) is deferred, so the web app will call a backend that is not running.'
    }

    # Frontend.
    if (-not (Test-Path (Join-Path $FrontendDir 'node_modules'))) {
        Step 'Installing frontend dependencies (first run)'
        # npm.cmd, not npm.ps1: under $ErrorActionPreference='Stop' the .ps1
        # shim turns npm's stderr warnings into terminating errors.
        $npmCmd = if (Get-Command npm.cmd -ErrorAction SilentlyContinue) { 'npm.cmd' } else { 'npm' }
        Push-Location $FrontendDir
        try { & $npmCmd install; if ($LASTEXITCODE -ne 0) { throw 'npm install failed.' } }
        finally { Pop-Location }
    }
    Step 'Starting frontend'
    $frontLog = Join-Path $StateDir 'frontend.log'
    $frontErr = Join-Path $StateDir 'frontend.err.log'
    $npm = Start-Process -FilePath 'npm.cmd' -ArgumentList 'run', 'dev', '--', '--host', '127.0.0.1' `
        -WorkingDirectory $FrontendDir -RedirectStandardOutput $frontLog `
        -RedirectStandardError $frontErr -PassThru -WindowStyle Hidden
    Set-Content -Path (Join-Path $StateDir 'frontend.pid') -Value $npm.Id
    if (-not (Wait-Http $FrontendUrl)) {
        Warn "Frontend did not answer at $FrontendUrl within 60s. Log: $frontErr"
    }

    Write-Host ''
    Write-Host 'AIAAS is up:' -ForegroundColor Green
    if (-not $Mock) { Write-Host "  Backend:  $BackendUrl/api/health/" }
    Write-Host "  Frontend: $FrontendUrl"
    $logins = Join-Path $BackendDir 'DEMO_LOGINS.md'
    if (Test-Path $logins) {
        Write-Host "  Demo logins: $logins"
        Get-Content $logins | Select-String -Pattern '^\| .*@aiaas\.local' | ForEach-Object { Write-Host "    $($_.Line)" }
    } else {
        Write-Host '  Demo logins: run manage.py seed_world (backend only mode skipped it).'
    }
    Write-Host '  Stop with: .\scripts\dev.ps1 down'
    Write-Host "  Logs: $StateDir\backend.log, $StateDir\frontend.log"
}

switch ($Action) {
    'up' { Invoke-Up }
    'down' { Invoke-Down }
    default {
        Get-Help $PSCommandPath
    }
}
