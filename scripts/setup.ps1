# First-time setup for Chief of Staff on Windows (PowerShell 5.1 compatible).
# Run from anywhere:  powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
# Safe to re-run: it never overwrites values already in .env and never deletes data.

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Py = Join-Path $Root ".venv\Scripts\python.exe"

function Step($text) { Write-Host ""; Write-Host "==> $text" -ForegroundColor Cyan }
function Check-Exit($what) {
    if ($LASTEXITCODE -ne 0) { Write-Host "FAILED: $what (exit $LASTEXITCODE)" -ForegroundColor Red; exit 1 }
}

Step "Python virtual environment (.venv)"
if (-not (Test-Path $Py)) {
    $launcher = Get-Command py -ErrorAction SilentlyContinue
    if ($launcher) { & py -3 -m venv .venv } else { & python -m venv .venv }
    Check-Exit "create .venv"
} else { Write-Host "Already there." }

Step "Python packages (pinned)"
& $Py -m pip install --disable-pip-version-check -r api\requirements-dev.txt
Check-Exit "pip install"

Step "Secrets in .env (encryption key, session secret, push keys)"
& $Py scripts\gen_secrets.py
Check-Exit "gen_secrets"
Write-Host "Keep a copy of DATA_ENCRYPTION_KEY from .env in your password manager." -ForegroundColor Yellow

Step "Database migrations"
& $Py -m alembic upgrade head
Check-Exit "alembic upgrade head"

Step "Web app packages"
Push-Location web
if (Test-Path package-lock.json) { & npm ci } else { & npm install }
$npmExit = $LASTEXITCODE
Pop-Location
if ($npmExit -ne 0) { Write-Host "FAILED: npm install (exit $npmExit)" -ForegroundColor Red; exit 1 }

Step "Browser for web tests (Playwright Chromium)"
Push-Location web
& npx playwright install chromium
$pwExit = $LASTEXITCODE
Pop-Location
if ($pwExit -ne 0) { Write-Host "FAILED: playwright install (exit $pwExit)" -ForegroundColor Red; exit 1 }

Write-Host ""
Write-Host "Setup done." -ForegroundColor Green
Write-Host "Next: open .env and add ALLOWED_EMAIL, GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET (see docs\GOOGLE_SETUP.md)."
Write-Host "For a quick look without Google, add DEV_LOGIN=true and FIXTURES=true to .env."
Write-Host "Then start everything with: scripts\dev.cmd"
