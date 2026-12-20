<#
.SYNOPSIS
  Set up and run the termius-mcp test environment on Windows.

.DESCRIPTION
  Idempotent setup script:
    1. verifies Python 3.11+ is available,
    2. creates the virtual environment (.venv) if missing,
    3. installs the pinned dependencies (requirements-dev.lock),
    4. runs the full offline Python test suite,
    5. optionally runs the live functional test against a real Termius.

  See docs/WINDOWS-TESTING.md for the full environment description.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File windows\setup-test-env.ps1

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File windows\setup-test-env.ps1 -SkipTests

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File windows\setup-test-env.ps1 -Live
#>
[CmdletBinding()]
param(
    [string]$VenvDir = '.venv',
    [switch]$SkipTests,
    [switch]$Live
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    # --- 1. Python -----------------------------------------------------------
    $py = Get-Command python -ErrorAction SilentlyContinue
    if (-not $py) {
        throw "Python 3.11+ not found on PATH. Install from https://www.python.org/downloads/ and re-run."
    }
    $ver = & python -c "import sys; print('%d.%d' % sys.version_info[:2])"
    if ([version]$ver -lt [version]'3.11') {
        throw "Python $ver is too old; termius-mcp requires >= 3.11."
    }
    Write-Host "Python $ver found: $($py.Source)" -ForegroundColor Green

    # --- 2. virtual environment ----------------------------------------------
    if (-not (Test-Path $VenvDir)) {
        Write-Host "Creating virtual environment in $VenvDir ..."
        & python -m venv $VenvDir
    } else {
        Write-Host "Virtual environment $VenvDir already exists, reusing it."
    }
    $venvPy = Join-Path $VenvDir 'Scripts\python.exe'

    # --- 3. dependencies ------------------------------------------------------
    Write-Host 'Installing pinned dependencies (requirements-dev.lock) ...'
    & $venvPy -m pip install -q -r requirements-dev.lock
    if ($LASTEXITCODE -ne 0) { throw "pip install failed (exit $LASTEXITCODE)." }

    # --- 4. offline test suite -------------------------------------------------
    if (-not $SkipTests) {
        Write-Host 'Running offline Python test suite ...'
        & $venvPy -m pytest tests -q
        if ($LASTEXITCODE -ne 0) { throw "pytest failed (exit $LASTEXITCODE)." }
        Write-Host 'Offline suite passed.' -ForegroundColor Green
    }

    # --- 5. optional live functional test ---------------------------------------
    if ($Live) {
        $portOpen = Test-NetConnection 127.0.0.1 -Port 9222 -InformationLevel Quiet -WarningAction SilentlyContinue
        if (-not $portOpen) {
            throw "Termius debug port 9222 is not open. Start Termius first with: windows\start-termius-debug.ps1"
        }
        Write-Host 'Running live functional test (requires saved host HHost.JP; edit tests\live_full_retest.py to change it) ...'
        & $venvPy tests\live_full_retest.py
        if ($LASTEXITCODE -ne 0) { throw "live test failed (exit $LASTEXITCODE)." }
    }

    Write-Host ''
    Write-Host 'Windows test environment is ready.' -ForegroundColor Green
    Write-Host "  Offline tests : & $VenvDir\Scripts\python.exe -m pytest tests -q"
    Write-Host "  Live test    : & $VenvDir\Scripts\python.exe tests\live_full_retest.py  (port 9222 must be open)"
} finally {
    Pop-Location
}
