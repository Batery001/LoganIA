from __future__ import annotations

import logging
import uuid
from pathlib import Path
from typing import Any, Iterable

import chromadb

from app.config import settings
from app.guardrails import allowed_root_dir, ensure_within_allowed_root

logger = logging.getLogger(__name__)

_COLLECTION_NAME = "casa_logan_rag"

_client: Any = None
_collection: Any = None

_TEXT_SUFFIXES = {
    ".txt",
    ".md",
    ".json",
    ".csv",
    ".py",
    ".js",
    ".ts",
    ".tsx",
    ".jsx",
    ".html",
    ".css",
    ".yml",
    ".yaml",
    ".toml",
    ".ini",
    ".cfg",
    ".env.example",
    ".bat",
    ".ps1",
    ".sh",
}


def _get_collection():
    global _client, _collection
    if _collection is None:
        path = settings.chroma_path.resolve()
        path.mkdir(parents=True, exist_ok=True)
        _client = chromadb.PersistentClient(path=str(path))
        _collection = _client.get_or_create_collection(
            name=_COLLECTION_NAME,
            metadata={"description": "RAG sobre archivos bajo Casa Logan"},
        )
    return _collection


def _read_text_file(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def _chunk_text(text: str, chunk_size: int = 1200, overlap: int = 200) -> list[str]:
    text = text.strip()
    if not text:
        return []
    chunks: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        end = min(n, i + chunk_size)
        chunks.append(text[i:end])
        if end >= n:
            break
        i = max(0, end - overlap)
    return chunks


def _iter_indexable_files(root: Path) -> Iterable[Path]:
    for p in root.rglob("*"):
        if not p.is_file():
            continue
        if p.suffix.lower() in _TEXT_SUFFIXES or p.name.lower() == ".env.example":
            yield p


def index_casa_logan(max_files: int = 400) -> str:
    """
    Indexa archivos de texto bajo Casa Logan en Chroma (reemplaza chunks del mismo archivo).
    """
    root = allowed_root_dir()
    ok, msg = ensure_within_allowed_root(root)
    if not ok:
        return msg

    col = _get_collection()
    indexed = 0
    chunks_total = 0

    for idx, file_path in enumerate(_iter_indexable_files(root)):
        if idx >= max_files:
            break
        rel = str(file_path.resolve().relative_to(root))
        try:
            text = _read_text_file(file_path)
        except OSError as exc:
            logger.warning("No se pudo leer %s: %s", file_path, exc)
            continue

        chunks = _chunk_text(text)
        if not chunks:
            continue

        # Borrar chunks previos de este archivo (mismo rel_path)
        try:
            col.delete(where={"rel_path": rel})
        except Exception:  # noqa: BLE001
            logger.exception("Chroma delete falló para rel_path=%s", rel)

        ids: list[str] = []
        docs: list[str] = []
        metas: list[dict] = []
        for j, ch in enumerate(chunks):
            ids.append(str(uuid.uuid4()))
            docs.append(ch)
            metas.append({"rel_path": rel, "chunk": str(j)})

        col.add(ids=ids, documents=docs, metadatas=metas)
        indexed += 1
        chunks_total += len(chunks)

    return f"Indexado: {indexed} archivos, {chunks_total} fragmentos en Casa Logan."


def search_casa_logan(query: str, k: int = 6) -> str:
    """
    Recupera fragmentos relevantes desde el índice de Casa Logan.
    """
    q = (query or "").strip()
    if not q:
        return "¿Qué quieres buscar en Casa Logan?"

    col = _get_collection()
    try:
        res = col.query(query_texts=[q], n_results=k, include=["documents", "metadatas", "distances"])
    except Exception as exc:  # noqa: BLE001
        logger.exception("Chroma query falló")
        return f"No pude consultar el índice: {exc!s}"

    docs = (res.get("documents") or [[]])[0] or []
    metas = (res.get("metadatas") or [[]])[0] or []
    dists = (res.get("distances") or [[]])[0] or []

    if not docs:
        return "No encontré nada relevante en Casa Logan (¿indexaste ya?)."

    lines: list[str] = []
    for i, doc in enumerate(docs):
        meta = metas[i] if i < len(metas) else {}
        rel = str(meta.get("rel_path", "?"))
        dist = dists[i] if i < len(dists) else None
        head = f"[{i+1}] {rel}" + (f" (sim={dist:.3f})" if isinstance(dist, (int, float)) else "")
        snippet = (doc or "").strip().replace("\r\n", "\n")
        if len(snippet) > 900:
            snippet = snippet[:900] + "…"
        lines.append(head + "\n" + snippet)

    return "Contexto recuperado:\n" + "\n\n".join(lines)
