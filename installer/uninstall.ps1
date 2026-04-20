$ErrorActionPreference = "Stop"

param(
  [Parameter(Mandatory=$false)]
  [string]$InstallDir = "C:\LoganIA"
)

$taskName = "LoganIA"

Write-Host "Desinstalando tarea programada $taskName..." -ForegroundColor Cyan
schtasks /Query /TN $taskName 1>$null 2>$null
if ($LASTEXITCODE -eq 0) {
  schtasks /Delete /TN $taskName /F | Out-Null
  Write-Host "OK: tarea eliminada." -ForegroundColor Green
} else {
  Write-Host "No existía la tarea." -ForegroundColor Yellow
}

Write-Host "Nota: no borro archivos en $InstallDir automáticamente." -ForegroundColor Yellow
Write-Host "Si quieres, elimina la carpeta manualmente: $InstallDir" -ForegroundColor Yellow

