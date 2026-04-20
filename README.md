# Logan IA (WhatsApp OS-Agent)

Logan IA es un agente local que recibe mensajes desde **WhatsApp Cloud API**, razona con un LLM (por defecto **Ollama**) y ejecuta acciones en una PC (ej. crear un proyecto y abrir **Cursor**).

## Qué hace (MVP)

- Recibe mensajes por webhook (`messages`)
- Usa Ollama para decidir acciones
- Herramienta incluida:
  - `create_dev_project(nombre)` → crea carpeta bajo `DEFAULT_PROJECTS_DIR` y abre Cursor en esa ruta
- Memoria local con Chroma (preferencias/hechos por usuario)

## Requisitos

- Windows 10/11 o Windows Server
- Python 3.10+ (recomendado 3.11/3.12)
- (Opcional, recomendado) Ollama instalado: `https://ollama.com`
- Cursor instalado (comando `cursor` en PATH) si quieres que lo abra automáticamente
- WhatsApp Cloud API configurado en Meta Developers
- Cloudflare Tunnel (`cloudflared`) si vas a exponer tu PC con un túnel rápido

## Instalación (local)

```powershell
cd C:\Ruta\A\LoganIA
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
copy .env.example .env
```

Edita `.env` con tus valores.

## Variables de entorno (`.env`)

### WhatsApp (Meta)

- `WHATSAPP_VERIFY_TOKEN`:
  - Lo eliges tú (ej. `x`).
  - Debe ser exactamente el mismo valor que pongas en Meta al configurar el webhook.
- `WHATSAPP_ACCESS_TOKEN`:
  - Token para enviar mensajes (Meta → WhatsApp → API Setup).
- `WHATSAPP_PHONE_NUMBER_ID`:
  - Id del número (Meta → WhatsApp → API Setup).
- `WHATSAPP_APP_SECRET`:
  - App secret (Meta → App settings → Basic).
- `WHATSAPP_ALLOW_UNSIGNED_WEBHOOKS`:
  - `false` por defecto.
  - Ponlo en `true` solo si estás usando la opción “Enviar al servidor” del dashboard y te llega sin firma.

### Ollama

- `OLLAMA_MODEL` (ej. `llama3.2`)
- `OLLAMA_BASE_URL` (por defecto `http://127.0.0.1:11434`)

### Proyectos

- `DEFAULT_PROJECTS_DIR` (ej. `C:\Users\TU_USUARIO\Desktop`)

### Chroma

- `CHROMA_PATH` (ej. `./chroma_data`)

## Arranque (simple)

### Opción 1: 1 ventana (servidor + túnel)

Ejecuta:

- Doble clic: `run.bat`
  - Levanta FastAPI (puerto 8000)
  - Levanta un **quick tunnel** `trycloudflare.com`
  - Imprime la **URL** y el **token** para Meta

> Nota: el quick tunnel cambia de URL al reiniciar. Para producción usa un túnel con nombre/dominio fijo.

### Opción 2: solo servidor

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## Configurar WhatsApp Cloud API (resumen)

1. Configura el webhook en Meta:
   - **Callback URL**: pega la URL del túnel (ej. `https://xxxxx.trycloudflare.com`)
   - **Verify token**: el valor de `WHATSAPP_VERIFY_TOKEN`
2. Suscríbete al campo **`messages`**
3. Prueba:
   - Dashboard → campo `messages` → “Enviar al servidor”
   - Luego manda un mensaje real desde WhatsApp al número de prueba

## Endpoints útiles

- `GET /health` → `{"status":"ok"}`
- `POST /simulate` → prueba el agente sin WhatsApp
- Webhook:
  - `GET /` (verificación Meta con `hub.*`)
  - `GET /webhook/whatsapp` (también verificación)
  - `POST /` y `POST /webhook/whatsapp` (eventos)

## Troubleshooting rápido

### “No se pudo validar la URL… o el token”

- La URL del túnel cambió (reiniciaste cloudflared) → actualiza el callback en Meta
- `WHATSAPP_VERIFY_TOKEN` no coincide entre Meta y tu `.env`
- En Windows, una variable de entorno `WHATSAPP_VERIFY_TOKEN` puede **pisar** `.env` → reinicia el proceso y/o elimina esa variable del sistema

### “No veo nada al enviar mensajes”

- Asegúrate de estar suscrito a **`messages`**
- Asegúrate de que el servidor sigue corriendo (`/health`)
- Revisa que el webhook de Meta apunte a la URL correcta (túnel activo)

### Ollama “no alcanzable”

- Abre Ollama y descarga el modelo:

```powershell
ollama pull llama3.2
```

## Instalación en servidor físico (Windows)

Ver `installer/INSTALL.md`.

## Seguridad

- **Nunca** subas `.env` al repo (contiene tokens/secret).
- En producción, desactiva `WHATSAPP_ALLOW_UNSIGNED_WEBHOOKS`.

