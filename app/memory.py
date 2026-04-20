from __future__ import annotations

import logging
import uuid
from typing import Any

import chromadb

from app.config import settings

logger = logging.getLogger(__name__)

_client: Any = None
_collection: Any = None


def _collection_get():
    global _client, _collection
    if _collection is None:
        path = settings.chroma_path.resolve()
        path.mkdir(parents=True, exist_ok=True)
        _client = chromadb.PersistentClient(path=str(path))
        _collection = _client.get_or_create_collection(
            name="logan_user_memory",
            metadata={"description": "preferencias y hechos por usuario wa_id"},
        )
    return _collection


def remember_fact(wa_id: str, fact: str) -> str:
    col = _collection_get()
    rid = str(uuid.uuid4())
    col.add(
        ids=[rid],
        documents=[fact.strip()],
        metadatas=[{"wa_id": wa_id}],
    )
    return "Listo: guardé ese dato en la memoria local (Chroma)."


def memory_context_for_user(wa_id: str, limit: int = 12) -> str:
    col = _collection_get()
    try:
        batch = col.get(where={"wa_id": wa_id}, limit=limit, include=["documents"])
    except Exception as exc:  # noqa: BLE001
        logger.warning("Chroma get falló: %s", exc)
        return ""
    docs = batch.get("documents") or []
    if not docs:
        return ""
    lines = "\n".join(f"- {d}" for d in docs if d)
    return lines.strip()
