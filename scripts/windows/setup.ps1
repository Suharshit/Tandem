<#
.SYNOPSIS
  One-time developer setup for Tandem on Windows 10/11 (x64).

.DESCRIPTION
  Checks for, and tells you how to install, everything Tandem needs to run
  from source on this PC, then builds it:

    1. Python 3.13 and uv            -> the brain (Python, src/freefall)
    2. Rust (rustup, MSVC toolchain) -> the Windows client (clients/windows)
       plus Visual Studio Build Tools "Desktop development with C++" (linker)
    3. Claude Code (native claude.exe), signed in with your own Claude account

  It installs only into this checkout (.venv, clients\target). It never
  installs system software for you: when something is missing it prints the
  exact command to run, then stops.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\windows\setup.ps1
#>
$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $Root

function Need($name, $fix) {
  Write-Host "MISSING: $name" -ForegroundColor Red
  Write-Host "  Fix: $fix"
  $script:missing = $true
}
$missing = $false

Write-Host "== Tandem setup ==" -ForegroundColor Cyan

# 1. Python + uv
$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) { Need "Python 3.13" "winget install -e --id Python.Python.3.13   (then reopen PowerShell)" }
else {
  $v = & python -c "import sys; print('%d.%d' % sys.version_info[:2])"
  if ([version]$v -lt [version]"3.11") { Need "Python 3.11+ (found $v)" "winget install -e --id Python.Python.3.13" }
  else { Write-Host "ok: Python $v" }
}
$uv = Get-Command uv -ErrorAction SilentlyContinue
if (-not $uv) { Need "uv" "winget install -e --id astral-sh.uv   (or: python -m pip install uv)" } else { Write-Host "ok: uv" }

# 2. Rust + MSVC linker
$cargo = Get-Command cargo -ErrorAction SilentlyContinue
if (-not $cargo) { Need "Rust" "winget install -e --id Rustlang.Rustup   then: rustup default stable-x86_64-pc-windows-msvc" }
else { Write-Host "ok: $(& cargo --version)" }
$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
$hasVC = (Test-Path $vswhere) -and (& $vswhere -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath)
if (-not $hasVC) {
  Need "Visual Studio Build Tools (C++)" "winget install -e --id Microsoft.VisualStudio.2022.BuildTools --override `"--passive --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended`""
} else { Write-Host "ok: MSVC build tools" }

# 3. Claude Code
$claude = Join-Path $env:USERPROFILE ".local\bin\claude.exe"
if (-not (Test-Path $claude)) {
  Need "Claude Code (native)" "irm https://claude.ai/install.ps1 | iex   then run: claude   and sign in with your Claude account"
} else {
  $status = & $claude auth status --json 2>$null | Out-String
  if ($status -match '"loggedIn"\s*:\s*true') { Write-Host "ok: Claude Code is signed in" }
  else { Need "Claude Code sign-in" "run: claude   and choose your Claude account (Pro or Max)" }
}

if ($missing) {
  Write-Host "`nInstall what is missing above, open a NEW PowerShell window, and run this script again." -ForegroundColor Yellow
  exit 1
}

# Build the brain
Write-Host "`n== Building the brain (.venv) ==" -ForegroundColor Cyan
# A running brain locks its packages' files, and an install over them leaves
# them half-replaced (for example "cannot import name 'Image' from 'PIL'").
# Stop the brains started from this folder first (matched by their runs folder).
$runs = Join-Path (Get-Location) "runs"
Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" -ErrorAction SilentlyContinue |
  Where-Object { $_.CommandLine -and $_.CommandLine.Contains("-m freefall serve") -and $_.CommandLine.Contains($runs) } |
  ForEach-Object { Write-Host "stopping the running Tandem brain (pid $($_.ProcessId))"; Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
uv venv .venv --python 3.13
uv pip install --python .venv\Scripts\python.exe -e .
# Import what the brain loads at start, so a broken install shows here, not as a launcher that waits.
& .venv\Scripts\python.exe -I -c "import freefall.server, PIL.Image"
if ($LASTEXITCODE -ne 0) {
  Write-Host "The brain's packages are broken. Repair them with:" -ForegroundColor Red
  Write-Host "  uv pip install --python .venv\Scripts\python.exe --reinstall -e ."
  exit 1
}
Write-Host "ok: brain installed"

# Build the client. Long paths break the MSVC linker (LNK1104), so build into a short folder.
Write-Host "`n== Building the Windows client ==" -ForegroundColor Cyan
if (-not $env:CARGO_TARGET_DIR) { $env:CARGO_TARGET_DIR = "C:\tt" }
cargo build --locked --release --manifest-path clients\Cargo.toml -p freefall-windows
$exe = Join-Path $env:CARGO_TARGET_DIR "release\freefall-windows.exe"
New-Item -ItemType Directory -Force -Path bin | Out-Null
Copy-Item $exe bin\tandem-client.exe -Force
Write-Host "ok: bin\tandem-client.exe"

Write-Host "`n== Checking everything ==" -ForegroundColor Cyan
$env:FREEFALL_PROVIDER = "claude-code:"; $env:FREEFALL_DECIDER = "local"
& .venv\Scripts\python.exe -m freefall doctor
Write-Host "`nDone. Start Tandem with:  powershell -ExecutionPolicy Bypass -File scripts\windows\tandem.ps1" -ForegroundColor Green
