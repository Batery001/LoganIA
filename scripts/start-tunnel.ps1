$ErrorActionPreference = "Stop"
$env:Path = [System.Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path", "User")
$cmd = Get-Command cloudflared -ErrorAction SilentlyContinue
$cf = if ($cmd) { $cmd.Source } else { $null }
if (-not $cf) {
    $cf = "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\Cloudflare.cloudflared_Microsoft.Winget.Source_8wekyb3d8bbwe\cloudflared.exe"
}
if (-not (Test-Path $cf)) {
    Write-Host "No se encuentra cloudflared. Instala: winget install Cloudflare.cloudflared" -ForegroundColor Red
    exit 1
}
Write-Host "Túnel -> http://127.0.0.1:8000  (copia la URL trycloudflare de abajo; Ctrl+C para detener)" -ForegroundColor Cyan
& $cf tunnel --url http://127.0.0.1:8000
