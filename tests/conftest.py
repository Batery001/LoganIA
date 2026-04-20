"""
Variables de entorno del shell (p. ej. WHATSAPP_VERIFY_TOKEN) tienen prioridad sobre .env.
Fijamos valores conocidos para que las pruebas sean reproducibles.
"""

import os

os.environ["WHATSAPP_VERIFY_TOKEN"] = "logan-dev-local"
os.environ["WHATSAPP_APP_SECRET"] = ""
os.environ["WHATSAPP_ALLOW_UNSIGNED_WEBHOOKS"] = "true"
