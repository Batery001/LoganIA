import asyncio
import json
import logging
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response
from starlette.datastructures import QueryParams
from starlette.responses import JSONResponse
from pydantic import BaseModel, Field

from app.agent_runner import run_logan_agent
from app.config import settings
from app.whatsapp import (
    extract_incoming_texts,
    normalize_whatsapp_wa_id,
    send_whatsapp_text,
    verify_signature,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("logan")

app = FastAPI(title="Logan IA", version="0.1.0")

# Un solo agente a la vez por wa_id (evita carreras en historial / Chroma si llegan varios POST seguidos).
_wa_agent_locks: dict[str, asyncio.Lock] = {}


def _agent_lock_for(wa_id: str) -> asyncio.Lock:
    if wa_id not in _wa_agent_locks:
        _wa_agent_locks[wa_id] = asyncio.Lock()
    return _wa_agent_locks[wa_id]


_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_LOG_DIR = _PROJECT_ROOT / "logs"
_WEBHOOK_LOG = _LOG_DIR / "webhook.log"


def _append_webhook_log(line: str) -> None:
    try:
        _LOG_DIR.mkdir(parents=True, exist_ok=True)
        _WEBHOOK_LOG.open("a", encoding="utf-8").write(line.rstrip() + "\n")
    except Exception:  # noqa: BLE001
        # No fallar el webhook por un problema de log.
        logger.exception("No se pudo escribir webhook.log")


class SimulateBody(BaseModel):
    wa_id: str = Field(..., examples=["5215512345678"])
    text: str = Field(..., examples=["Crea el proyecto demo-logan y abre Cursor"])


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


def _normalize_hub_verify_token(value: str | None) -> str | None:
    """Meta envía lo que el usuario escribió; a veces pegan la línea del .env por error."""
    if not value:
        return None
    t = value.strip().strip('"').strip("'")
    lower = t.lower()
    if lower.startswith("whatsapp_verify_token="):
        return t.split("=", 1)[1].strip().strip('"').strip("'")
    return t


def _whatsapp_verify_response(qs: QueryParams) -> Response:
    """Respuesta al GET de verificación de Meta (hub.* en query)."""
    mode = qs.get("hub.mode")
    token = _normalize_hub_verify_token(qs.get("hub.verify_token"))
    challenge = qs.get("hub.challenge")
    _append_webhook_log(f"VERIFY_GET mode={mode} token={'OK' if token == settings.whatsapp_verify_token else 'BAD'}")
    if mode == "subscribe" and token == settings.whatsapp_verify_token:
        if challenge is None:
            raise HTTPException(status_code=400, detail="Falta hub.challenge")
        return Response(content=challenge, media_type="text/plain")
    raise HTTPException(status_code=403, detail="Verificación fallida")


@app.get("/webhook/whatsapp")
async def whatsapp_verify(request: Request) -> Response:
    return _whatsapp_verify_response(request.query_params)


@app.get("/")
async def root_get(request: Request) -> Response:
    """
    Si Meta usa la URL del túnel sin ruta (solo /), la verificación GET llega aquí.
    Sin parámetros hub.* devuelve ayuda mínima.
    """
    qs = request.query_params
    if qs.get("hub.mode") is not None:
        return _whatsapp_verify_response(qs)
    return JSONResponse(
        {
            "service": "Logan IA",
            "health": "/health",
            "simulate": "POST /simulate",
            "webhook_recomendado": "/webhook/whatsapp",
            "nota": "Meta puede usar esta misma raíz / si pegaste solo el dominio del túnel.",
        }
    )


async def _whatsapp_events_handler(request: Request) -> dict[str, str]:
    raw = await request.body()
    sig = request.headers.get("X-Hub-Signature-256")
    _append_webhook_log(
        f"EVENT_POST bytes={len(raw)} sig={'yes' if bool(sig) else 'no'} path={request.url.path}"
    )
    if not verify_signature(raw, sig):
        _append_webhook_log("EVENT_POST signature=INVALID -> 401")
        raise HTTPException(status_code=401, detail="Firma inválida")

    try:
        payload: dict[str, Any] = json.loads(raw.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="JSON inválido") from exc
    pairs = extract_incoming_texts(payload)
    if not pairs:
        _append_webhook_log("EVENT_POST parsed_pairs=0 -> ignored")
        return {"status": "ignored"}
    _append_webhook_log(f"EVENT_POST parsed_pairs={len(pairs)} -> processed")

    for wa_id, text in pairs:
        async with _agent_lock_for(wa_id):
            try:
                reply = await run_logan_agent(wa_id, text)
            except Exception as exc:  # noqa: BLE001
                logger.exception("Error en agente")
                reply = f"Error interno al procesar el mensaje: {exc!s}"
            await send_whatsapp_text(wa_id, reply)
    return {"status": "processed"}


@app.post("/webhook/whatsapp")
@app.post("/")
async def whatsapp_events(request: Request) -> dict[str, str]:
    """POST de eventos: misma lógica en /webhook/whatsapp y en / (URL base del túnel)."""
    return await _whatsapp_events_handler(request)


@app.post("/simulate")
async def simulate(body: SimulateBody) -> dict[str, str]:
    wa = normalize_whatsapp_wa_id(body.wa_id)
    reply = await run_logan_agent(wa, body.text)
    return {"reply": reply}


def main() -> None:
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=False)


if __name__ == "__main__":
    main()
