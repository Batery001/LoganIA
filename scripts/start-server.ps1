$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    Write-Host "No existe .venv. Ejecuta: python -m venv .venv ; pip install -r requirements.txt" -ForegroundColor Red
    exit 1
}
Write-Host "Logan: http://127.0.0.1:8000  (Ctrl+C para detener)" -ForegroundColor Cyan
& $py -m uvicorn app.main:app --host 127.0.0.1 --port 8000
