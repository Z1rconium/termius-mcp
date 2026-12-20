<#
  Launch Termius (MSIX/Store build) with the local CDP debugging port open,
  so termius-mcp can attach to its renderer.

  MSIX packages cannot be started with Start-Process and extra arguments
  (the WindowsApps exe is access-denied to direct invocation), so this uses
  Invoke-CommandInDesktopPackage to run Termius.exe inside its package context.

  The debug port is UNAUTHENTICATED on loopback: any local process can execute
  JavaScript in the Termius renderer, including reading decrypted credentials
  held in memory. Use it only while needed, then restart Termius normally.
#>
[CmdletBinding()]
param(
    [int]$Port = 9222,
    [switch]$Force
)

$ErrorActionPreference = 'Stop'

# --- locate the installed Termius package ------------------------------------
$pkg = Get-AppxPackage -Name 'Crystalnix.Termius' -ErrorAction SilentlyContinue |
       Sort-Object Version -Descending | Select-Object -First 1

if (-not $pkg) {
    # Get-AppxPackage can be denied in some sessions; fall back to the filesystem.
    $found = Get-ChildItem 'C:\Program Files\WindowsApps' -Directory -Filter 'Crystalnix.Termius_*' -ErrorAction SilentlyContinue |
             Sort-Object Name -Descending | Select-Object -First 1
    if (-not $found) {
        Write-Host 'Termius is not installed (no Store package found).' -ForegroundColor Red
        exit 1
    }
    $packageFamilyName = 'Crystalnix.Termius_0m0t0j9spf6x8'
    $appExe = Join-Path $found.FullName 'app\Termius.exe'
} else {
    $packageFamilyName = $pkg.PackageFamilyName
    $appExe = Join-Path $pkg.InstallLocation 'app\Termius.exe'
}

if (-not (Test-Path $appExe)) {
    Write-Host "Termius.exe not found at: $appExe" -ForegroundColor Red
    exit 1
}

$appId = 'Crystalnix.Termius'
Write-Host "Termius: $appExe"

# --- already listening? ------------------------------------------------------
function Test-Port([int]$p) {
    try {
        $c = New-Object System.Net.Sockets.TcpClient
        $iar = $c.BeginConnect('127.0.0.1', $p, $null, $null)
        $ok = $iar.AsyncWaitHandle.WaitOne(400)
        if ($ok) { $c.EndConnect($iar) }
        $c.Close()
        return $ok
    } catch { return $false }
}

if (Test-Port $Port) {
    Write-Host "Debug port $Port is already open - nothing to do." -ForegroundColor Green
    exit 0
}

# --- warn about killing a running Termius ------------------------------------
$running = @(Get-Process -Name 'Termius' -ErrorAction SilentlyContinue)
if ($running.Count -gt 0 -and -not $Force) {
    Write-Host ''
    Write-Host 'Termius is currently running.' -ForegroundColor Yellow
    Write-Host 'Restarting it will CLOSE ALL TERMIUS SESSIONS, including any' -ForegroundColor Yellow
    Write-Host 'transfer (rclone/scp/sftp) still running in a terminal tab.' -ForegroundColor Yellow
    Write-Host ''
    $answer = Read-Host 'Restart Termius now with the debug port? [y/N]'
    if ($answer -notmatch '^(y|yes)$') {
        Write-Host 'Cancelled. Nothing was changed.' -ForegroundColor Cyan
        exit 2
    }
    Write-Host 'Restarting Termius...'
    $running | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 3
}

# --- launch inside the package context ---------------------------------------
try {
    Invoke-CommandInDesktopPackage -PackageFamilyName $packageFamilyName `
        -AppId $appId -Command $appExe `
        -Args "--remote-debugging-address=127.0.0.1 --remote-debugging-port=$Port"
} catch {
    Write-Host "Failed to launch Termius: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}

# --- wait for the port -------------------------------------------------------
Write-Host -NoNewline "Waiting for debug port $Port "
$deadline = (Get-Date).AddSeconds(45)
while ((Get-Date) -lt $deadline) {
    if (Test-Port $Port) {
        Write-Host ''
        Write-Host "Debug port $Port is open. termius-mcp can now attach." -ForegroundColor Green
        Write-Host ''
        Write-Host 'Remember: restart Termius normally when you are done to close the port.' -ForegroundColor DarkGray
        exit 0
    }
    Write-Host -NoNewline '.'
    Start-Sleep -Milliseconds 700
}
Write-Host ''
Write-Host "Timed out waiting for port $Port. Termius may have failed to start." -ForegroundColor Red
exit 1
