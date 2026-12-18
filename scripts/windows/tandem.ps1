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

$runs = Join-Path $Root "runs"
$stampFile = Join-Path $runs "brain.stamp"

# What the running brain must match: the provider and the code it runs. A
# brain started before a git pull (or with another model) is restarted.
function Get-BrainStamp {
  $code = ""
  $saved = $ErrorActionPreference
  $ErrorActionPreference = "Continue"
  try { $code = (& git -C $Root rev-parse HEAD 2>$null) } catch { $code = "" } finally { $ErrorActionPreference = $saved }
  if (-not $code) {
    $newest = Get-ChildItem (Join-Path $Root "src") -Recurse -File -Filter *.py | Sort-Object LastWriteTime | Select-Object -Last 1
    if ($newest) { $code = $newest.LastWriteTimeUtc.Ticks }
  }
  return "$Provider|$code"
}

# The brain processes this launcher started (matched by their command line,
# which names this folder's runs directory), so no other Python is touched.
function Get-OurBrains {
  Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -and $_.CommandLine.Contains("-m freefall serve") -and $_.CommandLine.Contains($runs) }
}

$stamp = Get-BrainStamp
if (Test-Brain) {
  $old = if (Test-Path $stampFile) { (Get-Content $stampFile -Raw).Trim() } else { "" }
  if ($old -ne $stamp) {
    $ours = @(Get-OurBrains)
    if ($ours.Count -gt 0) {
      Write-Host "Restarting the Tandem brain (the code or the model changed since it started)..." -ForegroundColor Yellow
      $ours | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
      for ($i = 0; $i -lt 20 -and (Test-Brain); $i++) { Start-Sleep -Milliseconds 500 }
    } else {
      Write-Host "Another brain is answering on 127.0.0.1:8765 and was not started from this folder; using it as it is." -ForegroundColor Yellow
    }
  }
}

if (-not (Test-Brain)) {
  Write-Host "Starting the Tandem brain ($Provider)..."
  New-Item -ItemType Directory -Force -Path $runs | Out-Null
  $brain = Start-Process -FilePath $Py -ArgumentList @("-I", "-m", "freefall", "serve", "--provider", $Provider, "--decider", "local", "--runs-dir", $runs) `
    -WorkingDirectory $env:USERPROFILE -WindowStyle Minimized -PassThru
  # One minute in all (each probe can itself take a few seconds while
  # nothing listens), and stop early when the brain has already quit.
  $deadline = (Get-Date).AddSeconds(60)
  $ok = $false
  while ((Get-Date) -lt $deadline) {
    Start-Sleep -Seconds 1
    if ($brain.HasExited) { break }
    if (Test-Brain) { $ok = $true; break }
  }
  if (-not $ok) {
    $cmd = "& `"$Py`" -I -m freefall serve --provider `"$Provider`" --decider local --runs-dir `"$runs`""
    if ($brain.HasExited) {
      Write-Host "The brain quit as it started (exit code $($brain.ExitCode))." -ForegroundColor Red
    } else {
      Write-Host "The brain did not answer within a minute." -ForegroundColor Red
      # The venv's python.exe starts the real interpreter as a child: stop both.
      @(Get-OurBrains) | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    }
    Write-Host "To see why, run it in this window:" -ForegroundColor Red
    Write-Host "  $cmd"
    exit 1
  }
  Set-Content -Path $stampFile -Value $stamp -Encoding ASCII
}

# Windows PowerShell 5.1 (and PowerShell before 7.3, or with Legacy argument
# passing) hands a native program embedded double quotes unescaped, which
# splits the task into pieces. Escape them the way the C runtime reads them.
function ConvertTo-NativeArg([string] $s) {
  $legacy = $PSVersionTable.PSVersion -lt [version]"7.3" -or
    ((Get-Variable PSNativeCommandArgumentPassing -ValueOnly -ErrorAction SilentlyContinue) -eq "Legacy")
  if (-not $legacy -or -not $s.Contains('"')) { return $s }
  $s = [regex]::Replace($s, '(\\*)"', { param($m) ($m.Groups[1].Value * 2) + '\"' })
  if ($s -match '\s') { $s = [regex]::Replace($s, '(\\+)$', { param($m) $m.Groups[1].Value * 2 }) }
  return $s
}

# A task that fails prints its reason on stderr; that must not end the launcher.
$ErrorActionPreference = "Continue"
Write-Host "Tandem is ready ($Mode, $Provider). Esc twice stops a task. Empty line or Ctrl+C quits." -ForegroundColor Green
while ($true) {
  $task = Read-Host "What should Tandem do?"
  if (-not $task) { break }
  $cargs = @("--mode", $Mode, "--text", (ConvertTo-NativeArg $task))
  if ($Private) { $cargs += @("--private", $Private) }
  & $Client @cargs
  Write-Host ""
}
