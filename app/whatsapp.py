import hashlib
import hmac
import json
import logging
from pathlib import Path
from typing import Any

import httpx

from app.config import settings

logger = logging.getLogger(__name__)


def normalize_whatsapp_wa_id(wa_id: str) -> str:
    """
    Unifica el id de WhatsApp (solo dígitos) para que la memoria/historial no se
    parta entre formatos distintos del mismo número.
    """
    s = (wa_id or "").strip()
    digits = "".join(c for c in s if c.isdigit())
    if len(digits) >= 10:
        return digits
    return s


_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_LOG_DIR = _PROJECT_ROOT / "logs"
_SEND_LOG = _LOG_DIR / "whatsapp_send.log"


def _append_send_log(line: str) -> None:
    try:
        _LOG_DIR.mkdir(parents=True, exist_ok=True)
        _SEND_LOG.open("a", encoding="utf-8").write(line.rstrip() + "\n")
    except Exception:  # noqa: BLE001
        logger.exception("No se pudo escribir whatsapp_send.log")


def verify_signature(raw_body: bytes, signature_header: str | None) -> bool:
    secret = (settings.whatsapp_app_secret or "").strip()
    if not secret:
        logger.warning("WHATSAPP_APP_SECRET vacío: no se verifica firma (solo desarrollo).")
        return True
    if not signature_header or not signature_header.startswith("sha256="):
        if settings.whatsapp_allow_unsigned_webhooks:
            logger.warning(
                "Webhook sin firma (X-Hub-Signature-256). "
                "Se acepta porque WHATSAPP_ALLOW_UNSIGNED_WEBHOOKS=true."
            )
            return True
        return False
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(signature_header, f"sha256={expected}")


def extract_incoming_texts(payload: dict[str, Any]) -> list[tuple[str, str]]:
    """
    Devuelve lista de (wa_id, texto) desde el webhook de WhatsApp Cloud API.
    """
    out: list[tuple[str, str]] = []

    # Caso 1: payload real de webhook (object/entry/changes/value/messages)
    if payload.get("object") == "whatsapp_business_account":
        for entry in payload.get("entry") or []:
            for change in entry.get("changes") or []:
                value = change.get("value") or {}
                for msg in value.get("messages") or []:
                    if msg.get("type") != "text":
                        continue
                    body = (msg.get("text") or {}).get("body")
                    wa_id = msg.get("from")
                    if wa_id and body:
                        out.append((normalize_whatsapp_wa_id(str(wa_id)), str(body)))
        return out

    # Caso 2: muestra del dashboard de Meta (field/value/messages)
    # Ejemplo: {"field":"messages","value":{"messages":[{"from":"...","type":"text","text":{"body":"..."}}]}}
    if payload.get("field") == "messages" and isinstance(payload.get("value"), dict):
        value = payload.get("value") or {}
        for msg in value.get("messages") or []:
            if (msg or {}).get("type") != "text":
                continue
            body = ((msg or {}).get("text") or {}).get("body")
            wa_id = (msg or {}).get("from")
            if wa_id and body:
                out.append((normalize_whatsapp_wa_id(str(wa_id)), str(body)))
    return out


async def send_whatsapp_text(to_wa_id: str, body: str) -> None:
    token = (settings.whatsapp_access_token or "").strip()
    phone_id = (settings.whatsapp_phone_number_id or "").strip()
    if not token or not phone_id:
        logger.error("Faltan WHATSAPP_ACCESS_TOKEN o WHATSAPP_PHONE_NUMBER_ID; no se envía respuesta.")
        _append_send_log("SEND missing_token_or_phone_id -> skipped")
        return

    url = f"https://graph.facebook.com/{settings.whatsapp_api_version}/{phone_id}/messages"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    data = {
        "messaging_product": "whatsapp",
        "to": to_wa_id,
        "type": "text",
        "text": {"preview_url": False, "body": body[:4096]},
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        r = await client.post(url, headers=headers, content=json.dumps(data))
        _append_send_log(f"SEND to={to_wa_id} status={r.status_code}")
        if r.status_code >= 400:
            logger.error("Error enviando mensaje WhatsApp: %s %s", r.status_code, r.text)
            _append_send_log(f"SEND_ERROR status={r.status_code} body={r.text[:500]}")
