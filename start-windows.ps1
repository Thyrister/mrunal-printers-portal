<#
.SYNOPSIS
  Sets up (first run) and starts Mrunal Printers Portal on Windows.

.DESCRIPTION
  First run: creates the Python virtual environment and installs the backend
  packages, creates the database and a backend\.env with generated secrets,
  runs the database migrations and installs the frontend packages.
  Every run: starts the backend (http://localhost:8000) and the frontend
  (http://localhost:5173) in their own windows and opens the browser.

  Needs: Python 3.11 or 3.12, Node.js 20 or newer, and a running PostgreSQL
  (version 13 or newer). See README.md, "Running on Windows".

.PARAMETER PgHost
  PostgreSQL host. Default: localhost.
.PARAMETER PgPort
  PostgreSQL port. Default: 5432.
.PARAMETER PgAdminUser
  PostgreSQL administrator used once to create the application's database user
  and database. Default: postgres.
.PARAMETER PgAdminPassword
  Password of that administrator (asked for if not given).
.PARAMETER NoBrowser
  Do not open the browser when ready.
.PARAMETER SetupOnly
  Install and migrate, but do not start the servers.
#>
[CmdletBinding()]
param(
  [string]$PgHost = 'localhost',
  [int]$PgPort = 5432,
  [string]$PgAdminUser = 'postgres',
  [string]$PgAdminPassword = '',
  [switch]$NoBrowser,
  [switch]$SetupOnly
)

$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Backend = Join-Path $Root 'backend'
$Frontend = Join-Path $Root 'frontend'
$VenvPython = Join-Path $Backend 'venv\Scripts\python.exe'
$EnvFile = Join-Path $Backend '.env'
$BackendPort = 8000
$FrontendPort = 5173

function Step([string]$Message) { Write-Host ''; Write-Host "==> $Message" -ForegroundColor Cyan }
function Info([string]$Message) { Write-Host "    $Message" }
function Fail([string]$Message) {
  Write-Host ''
  Write-Host "ERROR: $Message" -ForegroundColor Red
  exit 1
}

# Run a program and stop the script if it fails.
function Invoke-Checked([string]$What, [scriptblock]$Command) {
  & $Command
  if ($LASTEXITCODE -ne 0) { Fail "$What failed (exit code $LASTEXITCODE). See the messages above." }
}

function New-Secret([int]$Bytes) {
  $buffer = New-Object 'byte[]' $Bytes
  $rng = New-Object System.Security.Cryptography.RNGCryptoServiceProvider
  $rng.GetBytes($buffer)
  $rng.Dispose()
  return (($buffer | ForEach-Object { $_.ToString('x2') }) -join '')
}

function Test-PortFree([int]$Port) {
  $listeners = [System.Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners()
  return -not ($listeners | Where-Object { $_.Port -eq $Port })
}

function Get-FileStamp([string]$Path) { return (Get-FileHash -Algorithm SHA256 -Path $Path).Hash }

# Python 3.11 or 3.12: the pinned packages have no builds for newer versions.
function Find-Python {
  $ErrorActionPreference = 'Continue'   # a missing interpreter prints to stderr
  $launcher = Get-Command py -ErrorAction SilentlyContinue
  if ($launcher) {
    foreach ($version in @('3.11', '3.12')) {
      $found = & py "-$version" -c "import sys; print(sys.executable)" 2>$null
      if ($LASTEXITCODE -eq 0 -and $found) { return ([string]$found).Trim() }
    }
  }
  $python = Get-Command python -ErrorAction SilentlyContinue
  if ($python) {
    $ok = & $python.Source -c "import sys; print(1 if (3, 11) <= sys.version_info[:2] <= (3, 12) else 0)" 2>$null
    if ($LASTEXITCODE -eq 0 -and "$ok".Trim() -eq '1') { return $python.Source }
  }
  return $null
}

function Read-PlainPassword([string]$Prompt) {
  $secure = Read-Host -Prompt $Prompt -AsSecureString
  $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
  try { return [Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr) }
  finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
}

# Write text as UTF-8 WITHOUT a byte order mark (a BOM breaks .env parsing).
function Write-TextFile([string]$Path, [string[]]$Lines) {
  [System.IO.File]::WriteAllLines($Path, $Lines, (New-Object System.Text.UTF8Encoding($false)))
}

Write-Host ''
Write-Host 'Mrunal Printers Portal' -ForegroundColor Green

# ---------------------------------------------------------------- prerequisites
Step 'Checking prerequisites'

$basePython = Find-Python
if (-not $basePython) {
  Fail ("Python 3.11 or 3.12 was not found.`n" +
    "    Install it:  winget install Python.Python.3.12   (or from https://www.python.org/downloads/)`n" +
    "    Tick 'Add python.exe to PATH' in the installer, then open a NEW window and run this again.`n" +
    "    Python 3.13 and newer are not supported by the pinned packages.")
}
Info "Python: $basePython"

$node = Get-Command node -ErrorAction SilentlyContinue
if (-not $node) {
  Fail ("Node.js was not found.`n" +
    "    Install it:  winget install OpenJS.NodeJS.LTS   (or from https://nodejs.org/)`n" +
    "    Then open a NEW window and run this again.")
}
$nodeVersion = (& node --version).Trim()
if ([int]($nodeVersion.TrimStart('v').Split('.')[0]) -lt 20) {
  Fail "Node.js 20 or newer is required (found $nodeVersion). Install the LTS version from https://nodejs.org/"
}
Info "Node.js: $nodeVersion"

foreach ($port in @($BackendPort, $FrontendPort)) {
  if (-not (Test-PortFree $port)) {
    Fail ("Port $port is already in use. If the portal is already running, use it, or run .\stop-windows.ps1 first.")
  }
}

# ---------------------------------------------------------------- backend
Step 'Backend: Python environment'
if (-not (Test-Path $VenvPython)) {
  Info 'Creating the virtual environment (backend\venv) ...'
  Invoke-Checked 'Creating the virtual environment' { & $basePython -m venv (Join-Path $Backend 'venv') }
}
$requirements = Join-Path $Backend 'requirements.txt'
$requirementsStamp = Join-Path $Backend 'venv\requirements.stamp'
$currentStamp = Get-FileStamp $requirements
if (-not (Test-Path $requirementsStamp) -or ((Get-Content $requirementsStamp -Raw).Trim() -ne $currentStamp)) {
  Info 'Installing backend packages (a few minutes the first time) ...'
  Invoke-Checked 'Upgrading pip' { & $VenvPython -m pip install --quiet --upgrade pip }
  Invoke-Checked 'Installing backend packages' { & $VenvPython -m pip install --quiet -r $requirements }
  Set-Content -Path $requirementsStamp -Value $currentStamp
} else {
  Info 'Backend packages are up to date.'
}

Step 'Backend: configuration and database'
if (-not (Test-Path $EnvFile)) {
  $appPassword = New-Secret 12
  $adminPassword = 'Mp' + (New-Secret 7) + '-7'
  $adminPasswordPlain = $adminPassword

  if (-not $PgAdminPassword -and $env:PGPASSWORD) { $PgAdminPassword = $env:PGPASSWORD }
  $created = $false
  for ($attempt = 1; $attempt -le 3 -and -not $created; $attempt++) {
    if (-not $PgAdminPassword) {
      $PgAdminPassword = Read-PlainPassword "Password of the PostgreSQL user '$PgAdminUser' (set when PostgreSQL was installed; Enter if none)"
    }
    # The password goes in an environment variable: Windows PowerShell mangles
    # empty and quoted arguments passed to programs.
    $env:PG_ADMIN_PASSWORD = $PgAdminPassword
    try {
      & $VenvPython (Join-Path $Backend 'scripts\create_database.py') `
        --host $PgHost --port $PgPort --admin-user $PgAdminUser `
        --app-user mrunal_user --app-password $appPassword --database mrunal_printers --reset-password
    } finally {
      Remove-Item Env:\PG_ADMIN_PASSWORD -ErrorAction SilentlyContinue
    }
    if ($LASTEXITCODE -eq 0) { $created = $true }
    else {
      Write-Host '    Could not connect. Check that PostgreSQL is running and the password is right.' -ForegroundColor Yellow
      $PgAdminPassword = ''
    }
  }
  if (-not $created) {
    Fail ("Could not reach PostgreSQL at ${PgHost}:${PgPort}.`n" +
      "    Install it from https://www.postgresql.org/download/windows/ (remember the password you set for 'postgres'),`n" +
      "    make sure the service is running, and run this script again.")
  }

  $values = @{
    'DATABASE_URL'         = "postgresql+asyncpg://mrunal_user:$appPassword@${PgHost}:${PgPort}/mrunal_printers"
    'SECRET_KEY'           = (New-Secret 32)
    'FIRST_ADMIN_PASSWORD' = $adminPassword
  }
  $lines = foreach ($line in (Get-Content (Join-Path $Backend '.env.example'))) {
    $key = ($line -split '=', 2)[0]
    if ($line -match '^[A-Z_]+=' -and $values.ContainsKey($key)) { "$key=$($values[$key])" } else { $line }
  }
  Write-TextFile $EnvFile $lines
  Info 'Created backend\.env with a generated database password, secret key and admin password.'

  Write-Host ''
  Write-Host '    ----------------------------------------------------------' -ForegroundColor Green
  Write-Host '     First login' -ForegroundColor Green
  Write-Host '       Email:     admin@mrunalprinters.com'
  Write-Host "       Password:  $adminPasswordPlain"
  Write-Host '     (also in backend\.env as FIRST_ADMIN_PASSWORD; change it under'
  Write-Host '      Settings after you sign in)' -ForegroundColor Green
  Write-Host '    ----------------------------------------------------------' -ForegroundColor Green
} else {
  Info 'backend\.env already exists; keeping it.'
}

Step 'Backend: database migrations'
Push-Location $Backend
try {
  Invoke-Checked 'Database migration' { & $VenvPython -m alembic upgrade head }
} finally {
  Pop-Location
}

# ---------------------------------------------------------------- frontend
Step 'Frontend: packages'
$lockStamp = Join-Path $Frontend 'node_modules\package-lock.stamp'
$currentLock = Get-FileStamp (Join-Path $Frontend 'package-lock.json')
if (-not (Test-Path (Join-Path $Frontend 'node_modules')) -or -not (Test-Path $lockStamp) -or ((Get-Content $lockStamp -Raw).Trim() -ne $currentLock)) {
  Info 'Installing frontend packages (a few minutes the first time) ...'
  Push-Location $Frontend
  try {
    Invoke-Checked 'npm install' { & npm ci --no-audit --no-fund }
  } finally {
    Pop-Location
  }
  Set-Content -Path $lockStamp -Value $currentLock
} else {
  Info 'Frontend packages are up to date.'
}
$frontendEnv = Join-Path $Frontend '.env.development.local'
if (-not (Test-Path $frontendEnv)) {
  Write-TextFile $frontendEnv @('VITE_API_URL=/api')
  Info 'Created frontend\.env.development.local (API through the dev proxy).'
}

if ($SetupOnly) {
  Step 'Setup finished'
  Info 'Run .\start-windows.ps1 again (without -SetupOnly) to start the portal.'
  exit 0
}

# ---------------------------------------------------------------- start
Step 'Starting the portal'
$backendCommand = "`$Host.UI.RawUI.WindowTitle = 'Mrunal backend (close to stop)'; Set-Location -LiteralPath '$Backend'; & '$VenvPython' -m uvicorn app.main:app --host 127.0.0.1 --port $BackendPort"
$frontendCommand = "`$Host.UI.RawUI.WindowTitle = 'Mrunal frontend (close to stop)'; Set-Location -LiteralPath '$Frontend'; & npm run dev -- --port $FrontendPort --strictPort"
Start-Process powershell -ArgumentList @('-NoExit', '-ExecutionPolicy', 'Bypass', '-Command', $backendCommand)
Start-Process powershell -ArgumentList @('-NoExit', '-ExecutionPolicy', 'Bypass', '-Command', $frontendCommand)

Info 'Waiting for the backend to be ready ...'
$ready = $false
for ($i = 0; $i -lt 60 -and -not $ready; $i++) {
  Start-Sleep -Seconds 1
  try {
    $health = Invoke-RestMethod -Uri "http://127.0.0.1:$BackendPort/api/health/db" -TimeoutSec 2
    if ($health.status -eq 'ok') { $ready = $true }
  } catch {
    # not up yet
  }
}
if (-not $ready) {
  Fail "The backend did not become ready. Look at the 'Mrunal backend' window for the error."
}

$url = "http://localhost:$FrontendPort"
Write-Host ''
Write-Host "Ready: $url" -ForegroundColor Green
Write-Host "API docs: http://localhost:$BackendPort/docs"
Write-Host 'To stop: close the two Mrunal windows, or run .\stop-windows.ps1'
if (-not $NoBrowser) { Start-Process $url }
