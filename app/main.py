import asyncio
import json
import logging
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response
from starlette.datastructures import QueryParams
from starlette.responses import JSONResponse
from pydantic import BaseModel, Field

from app.agent_runner import run_logan_agent
from app.config import settings
from app.whatsapp import extract_incoming_texts, send_whatsapp_text, verify_signature

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("logan")

app = FastAPI(title="Logan IA", version="0.1.0")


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
    if not verify_signature(raw, sig):
        raise HTTPException(status_code=401, detail="Firma inválida")

    try:
        payload: dict[str, Any] = json.loads(raw.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="JSON inválido") from exc
    pairs = extract_incoming_texts(payload)
    if not pairs:
        return {"status": "ignored"}

    async def handle_one(wa_id: str, text: str) -> None:
        try:
            reply = await run_logan_agent(wa_id, text)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Error en agente")
            reply = f"Error interno al procesar el mensaje: {exc!s}"
        await send_whatsapp_text(wa_id, reply)

    await asyncio.gather(*(handle_one(wa_id, text) for wa_id, text in pairs))
    return {"status": "processed"}


@app.post("/webhook/whatsapp")
@app.post("/")
async def whatsapp_events(request: Request) -> dict[str, str]:
    """POST de eventos: misma lógica en /webhook/whatsapp y en / (URL base del túnel)."""
    return await _whatsapp_events_handler(request)


@app.post("/simulate")
async def simulate(body: SimulateBody) -> dict[str, str]:
    reply = await run_logan_agent(body.wa_id, body.text)
    return {"reply": reply}


def main() -> None:
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=False)


if __name__ == "__main__":
    main()
