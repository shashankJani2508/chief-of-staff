# Start Chief of Staff locally (PowerShell 5.1 compatible): API on :8000 and web app on :3000,
# each in its own window so you can see its log. Close a window (or press Ctrl+C in it) to stop it.
# Run:  powershell -ExecutionPolicy Bypass -File scripts\dev.ps1   (or double-click scripts\dev.cmd)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Py = Join-Path $Root ".venv\Scripts\python.exe"

if (-not (Test-Path $Py)) {
    Write-Host "No .venv yet. Run scripts\setup.ps1 first." -ForegroundColor Red
    exit 1
}
if (-not (Test-Path (Join-Path $Root "web\node_modules"))) {
    Write-Host "Web packages are missing. Run scripts\setup.ps1 first." -ForegroundColor Red
    exit 1
}

# Bring the database up to date before starting (safe: Alembic only applies missing migrations).
Push-Location $Root
& $Py -m alembic upgrade head
$migrateExit = $LASTEXITCODE
Pop-Location
if ($migrateExit -ne 0) { Write-Host "Database migration failed (exit $migrateExit)." -ForegroundColor Red; exit 1 }

$apiCmd = "Set-Location '$Root'; `$host.UI.RawUI.WindowTitle = 'CoS API :8000'; & '$Py' -m uvicorn api.main:app --reload --reload-dir api --port 8000"
$webCmd = "Set-Location '$Root\web'; `$host.UI.RawUI.WindowTitle = 'CoS web :3000'; npm run dev"

Start-Process powershell -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $apiCmd
Start-Process powershell -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $webCmd

Write-Host ""
Write-Host "Chief of Staff is starting:" -ForegroundColor Green
Write-Host "  App:  http://localhost:3000"
Write-Host "  API:  http://localhost:8000/health   (API docs: http://localhost:8000/api/docs)"
Write-Host "Two windows opened (API and web). Close them to stop."
