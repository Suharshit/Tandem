<#
.SYNOPSIS
  Start Tandem: the brain (planning with your Claude plan) plus the Windows client.

.DESCRIPTION
  Starts the brain in its own window on ws://127.0.0.1:8765 with the
  claude-code: provider (your own signed-in Claude Code), waits until it
  answers, then asks for tasks and runs each one with the client.

  Modes:
    dry-run    (default) plans and shows what it would do, clicks nothing
    background acts inside the target app through UI Automation; your mouse does not move
    guide      only points at things on screen

  Esc twice stops a task.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\windows\tandem.ps1
  powershell -ExecutionPolicy Bypass -File scripts\windows\tandem.ps1 -Mode background -Model sonnet
  powershell -ExecutionPolicy Bypass -File scripts\windows\tandem.ps1 -Provider fake:demo   # offline demo, no Claude
#>
param(
  [ValidateSet("dry-run", "background", "guide")] [string] $Mode = "dry-run",
  [string] $Model = "",
  [string] $Provider = "",
  [string] $Private = ""
)
$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$Py = Join-Path $Root ".venv\Scripts\python.exe"
$Client = Join-Path $Root "bin\tandem-client.exe"
if (-not (Test-Path $Py) -or -not (Test-Path $Client)) {
  Write-Host "Tandem is not built yet. Run scripts\windows\setup.ps1 first." -ForegroundColor Red; exit 1
}
if (-not $Provider) { $Provider = "claude-code:$Model" }

# Is a brain already answering? (--fake: no hooks, no capture; exits 0 when the
# brain answers.) Windows PowerShell turns a native program's stderr into an
# error record, which "Stop" would make fatal, so the probe runs with Continue.
function Test-Brain {
  $saved = $ErrorActionPreference
  $ErrorActionPreference = "Continue"
  try {
    & $Client --fake 2>&1 | Out-Null
    return ($LASTEXITCODE -eq 0)
  } finally {
    $ErrorActionPreference = $saved
  }
}

if (-not (Test-Brain)) {
  Write-Host "Starting the Tandem brain ($Provider)..."
  $runs = Join-Path $Root "runs"
  Start-Process -FilePath $Py -ArgumentList @("-I", "-m", "freefall", "serve", "--provider", $Provider, "--decider", "local", "--runs-dir", $runs) `
    -WorkingDirectory $env:USERPROFILE -WindowStyle Minimized
  $ok = $false
  for ($i = 0; $i -lt 60; $i++) {
    Start-Sleep -Seconds 1
    if (Test-Brain) { $ok = $true; break }
  }
  if (-not $ok) { Write-Host "The brain did not answer within a minute. Open its window on the taskbar to see why." -ForegroundColor Red; exit 1 }
} else {
  Write-Host "A brain is already running on 127.0.0.1:8765; it keeps the model it was started with. Close its window to switch models." -ForegroundColor Yellow
}

# A task that fails prints its reason on stderr; that must not end the launcher.
$ErrorActionPreference = "Continue"
Write-Host "Tandem is ready ($Mode, $Provider). Esc twice stops a task. Empty line or Ctrl+C quits." -ForegroundColor Green
while ($true) {
  $task = Read-Host "What should Tandem do?"
  if (-not $task) { break }
  $cargs = @("--mode", $Mode, "--text", $task.Replace('"', ''))
  if ($Private) { $cargs += @("--private", $Private) }
  & $Client @cargs
  Write-Host ""
}
