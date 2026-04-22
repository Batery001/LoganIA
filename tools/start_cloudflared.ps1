param(
  [Parameter(Mandatory = $true)]
  [string]$CloudflaredExe,

  [Parameter(Mandatory = $false)]
  [string]$LocalUrl = "http://127.0.0.1:8000"
)

$ErrorActionPreference = "Continue"

Write-Host ""
Write-Host "Iniciando Cloudflare Tunnel (quick tunnel)..." -ForegroundColor Yellow
Write-Host "Cuando aparezca la URL, veras tambien el CALLBACK URL listo para pegar." -ForegroundColor Yellow
Write-Host ""

# Cloudflared en Windows suele escribir logs en stderr; si lo ejecutamos directo,
# PowerShell lo trata como error y puede cortar el pipe. Vía cmd capturamos todo como texto.
$cmd = "`"$CloudflaredExe`" tunnel --url $LocalUrl 2>&1"
cmd.exe /d /c $cmd | ForEach-Object {
  $line = $_
  Write-Output $line
  if ($line -match "https://[A-Za-z0-9-]+\.trycloudflare\.com") {
    $u = $Matches[0]
    Write-Host ""
    Write-Host ("CALLBACK URL: " + $u + "/webhook/whatsapp") -ForegroundColor Cyan
    Write-Host ""
  }
}

