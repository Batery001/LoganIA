"""
Historial de conversación por wa_id (buffer en memoria, equivalente a ConversationBufferMemory).

Cada intercambio guarda rol + texto + marca de tiempo (reloj de pared) para la regla de
"conversación reciente" (p. ej. no repetir saludo canned).
"""

from __future__ import annotations

import asyncio
import time
from collections import deque
from typing import Literal

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

MAX_MESSAGES = 15
RECENT_CONVERSATION_SECS = 20 * 60

MessageRole = Literal["user", "assistant"]

_store: dict[str, deque[tuple[MessageRole, str, float]]] = {}
_locks: dict[str, asyncio.Lock] = {}


def _lock_for(wa_id: str) -> asyncio.Lock:
    if wa_id not in _locks:
        _locks[wa_id] = asyncio.Lock()
    return _locks[wa_id]


def _ensure_deque(wa_id: str) -> deque[tuple[MessageRole, str, float]]:
    if wa_id not in _store:
        _store[wa_id] = deque(maxlen=MAX_MESSAGES)
    return _store[wa_id]


async def seconds_since_last_message(wa_id: str) -> float | None:
    """Segundos desde el último mensaje guardado (user o assistant), o None si no hay historial."""
    async with _lock_for(wa_id):
        q = _store.get(wa_id)
        if not q:
            return None
        _role, _content, ts = q[-1]
        return time.time() - ts


async def messages_for_chat(wa_id: str, current_user_text: str) -> list[BaseMessage]:
    """
    Mensajes previos del hilo + el texto actual del usuario (el actual aún no está en el store).
    """
    async with _lock_for(wa_id):
        q = _store.get(wa_id)
        out: list[BaseMessage] = []
        if q:
            for role, content, _ts in q:
                if role == "user":
                    out.append(HumanMessage(content=content))
                else:
                    out.append(AIMessage(content=content))
    out.append(HumanMessage(content=current_user_text))
    return out


async def record_exchange(wa_id: str, user_text: str, assistant_text: str) -> None:
    """Registra un turno completo (usuario + asistente) con la misma marca de tiempo base."""
    async with _lock_for(wa_id):
        q = _ensure_deque(wa_id)
        ts = time.time()
        q.append(("user", user_text, ts))
        q.append(("assistant", assistant_text, ts))


def clear_for_tests() -> None:
    """Limpia el store (solo tests)."""
    _store.clear()
