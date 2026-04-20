## Instalación en servidor físico (Windows)

Esto deja Logan corriendo en segundo plano en un servidor Windows, con arranque automático.

### Requisitos

- Windows Server / Windows 10/11
- Python 3.10+ instalado y en `PATH`
- (Recomendado) Ollama instalado en el servidor si quieres LLM local
- Cuenta de Meta + WhatsApp Cloud API configurada

### 1) Preparar carpeta

- Copia esta carpeta del proyecto al servidor (por ejemplo a `C:\LoganIA`).

### 2) Crear `.env`

En `C:\LoganIA\.env` coloca tus variables (puedes partir de `.env.example`).

### 3) Instalar como tarea programada (recomendado)

Ejecuta PowerShell como Administrador:

```powershell
Set-ExecutionPolicy Bypass -Scope Process -Force
cd C:\LoganIA
.\installer\install.ps1 -InstallDir C:\LoganIA -RunAtStartup
```

### 4) Verificar

- Abre `http://127.0.0.1:8000/health` en el servidor.
- Revisa logs en `C:\LoganIA\logs\`.

### Nota importante sobre Cloudflare Tunnel

`run.py` usa un **quick tunnel** (`trycloudflare.com`) que cambia de URL al reiniciar y no es ideal para producción.

Para un servidor estable, usa un **túnel con nombre** (Cloudflare Zero Trust) y configura un hostname fijo (dominio propio)
apuntando a tu servicio. En ese caso, puedes ejecutar cloudflared como servicio separado y apuntar siempre a `http://127.0.0.1:8000`.

### Desinstalar

```powershell
cd C:\LoganIA
.\installer\uninstall.ps1 -InstallDir C:\LoganIA
```

