$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Write-Host "Abriendo una sola ventana: servidor + túnel (run.py)..." -ForegroundColor Green
Start-Process powershell.exe -ArgumentList @(
    "-NoExit",
    "-ExecutionPolicy", "Bypass",
    "-Command",
    "Set-Location -LiteralPath '$Root'; & '.\.venv\Scripts\python.exe' run.py"
) -WorkingDirectory $Root
