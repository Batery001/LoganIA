$ErrorActionPreference = "Stop"

param(
  [Parameter(Mandatory=$false)]
  [string]$InstallDir = "C:\LoganIA",

  [Parameter(Mandatory=$false)]
  [switch]$RunAtStartup
)

function Ensure-Dir([string]$Path) {
  if (-not (Test-Path -LiteralPath $Path)) {
    New-Item -ItemType Directory -Path $Path | Out-Null
  }
}

function Copy-Project([string]$Src, [string]$Dst) {
  Ensure-Dir $Dst
  # Copia todo menos la venv local
  $exclude = @(".venv", "__pycache__", "chroma_data", "logs")
  robocopy $Src $Dst /E /XD $exclude | Out-Null
}

function Ensure-Venv([string]$Root) {
  $py = Get-Command python -ErrorAction Stop
  $venv = Join-Path $Root ".venv"
  if (-not (Test-Path -LiteralPath (Join-Path $venv "Scripts\python.exe"))) {
    & $py.Source -m venv $venv
  }
  & (Join-Path $venv "Scripts\python.exe") -m pip install -U pip
  & (Join-Path $venv "Scripts\pip.exe") install -r (Join-Path $Root "requirements.txt")
}

function Write-Runner([string]$Root) {
  $runner = Join-Path $Root "server-runner.ps1"
  $logDir = Join-Path $Root "logs"
  Ensure-Dir $logDir
  $content = @"
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath "$Root"
Remove-Item Env:WHATSAPP_VERIFY_TOKEN -ErrorAction SilentlyContinue

$py = Join-Path "$Root" ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $py)) { throw "No existe $py" }

$log = Join-Path "$logDir" ("logan-" + (Get-Date -Format "yyyyMMdd") + ".log")
& $py run.py *>> $log
"@
  Set-Content -LiteralPath $runner -Value $content -Encoding UTF8
  return $runner
}

function Install-ScheduledTask([string]$Root, [string]$RunnerPath) {
  $taskName = "LoganIA"
  $ps = (Get-Command powershell.exe).Source
  $args = "-NoProfile -ExecutionPolicy Bypass -File `"$RunnerPath`""

  # Borra si existe
  schtasks /Query /TN $taskName 1>$null 2>$null
  if ($LASTEXITCODE -eq 0) {
    schtasks /Delete /TN $taskName /F | Out-Null
  }

  # Ejecuta al inicio del sistema con la cuenta SYSTEM
  schtasks /Create /TN $taskName /SC ONSTART /RL HIGHEST /RU "SYSTEM" /TR "`"$ps`" $args" | Out-Null
}

Write-Host "Instalando LoganIA en $InstallDir" -ForegroundColor Cyan

$src = Split-Path -Parent $PSScriptRoot
Copy-Project $src $InstallDir
Ensure-Dir (Join-Path $InstallDir "logs")

if (-not (Test-Path -LiteralPath (Join-Path $InstallDir ".env"))) {
  Write-Host "No existe .env en $InstallDir. Copia .env.example a .env y rellena variables." -ForegroundColor Yellow
}

Ensure-Venv $InstallDir
$runner = Write-Runner $InstallDir

if ($RunAtStartup) {
  Install-ScheduledTask $InstallDir $runner
  Write-Host "OK: tarea programada 'LoganIA' creada (ONSTART)." -ForegroundColor Green
} else {
  Write-Host "Listo. Para autoarranque agrega -RunAtStartup o ejecuta server-runner.ps1 manualmente." -ForegroundColor Green
}

Write-Host "Prueba local: http://127.0.0.1:8000/health" -ForegroundColor Cyan

