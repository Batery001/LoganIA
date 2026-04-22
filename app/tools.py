import logging
import subprocess
import sys
from pathlib import Path

from langchain_core.tools import tool

from app.config import settings
from app.guardrails import ensure_within_allowed_root
from app.rag_casa_logan import index_casa_logan as _index_casa_logan
from app.rag_casa_logan import search_casa_logan as _search_casa_logan

logger = logging.getLogger(__name__)


def _safe_segment(name: str) -> str:
    cleaned = "".join(c for c in name.strip() if c.isalnum() or c in ("-", "_", " "))
    cleaned = cleaned.strip().replace(" ", "-") or "proyecto-sin-nombre"
    return cleaned[:120]


@tool
def create_dev_project(project_name: str) -> str:
    """
    Crea una carpeta de proyecto bajo el directorio por defecto del usuario y abre Cursor en esa ruta.
    Usa solo un nombre corto de carpeta (sin rutas absolutas ni '..').

    Args:
        project_name: Nombre de la carpeta del proyecto (ej. 'mi-api').
    """
    base = Path(settings.default_projects_dir).expanduser().resolve()
    ok, msg = ensure_within_allowed_root(base)
    if not ok:
        return msg
    name = _safe_segment(project_name)
    target = (base / name).resolve()
    try:
        target.relative_to(base)
    except ValueError:
        return "Error: nombre de proyecto inválido o intento de salir del directorio base."

    target.mkdir(parents=True, exist_ok=True)

    cmd = ["cursor", str(target)]
    try:
        subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
    except FileNotFoundError:
        return (
            f"Carpeta creada: {target}. "
            "No encontré el ejecutable 'cursor' en el PATH. Abre Cursor manualmente en esa ruta."
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("Fallo al lanzar Cursor")
        return f"Carpeta creada: {target}, pero falló abrir Cursor: {exc!s}."

    return f"Carpeta lista: {target}. Cursor lanzado en esa ruta."


@tool
def index_casa_logan_rag() -> str:
    """Indexa archivos de texto dentro de Casa Logan para búsqueda (RAG)."""
    return _index_casa_logan()


def _search_web_impl(query: str) -> str:
    """Implementación síncrona para DuckDuckGo (texto)."""
    q = (query or "").strip()[:400]
    if not q:
        return "Indica qué buscar (una frase corta)."

    try:
        from duckduckgo_search import DDGS
    except ImportError:
        return "Búsqueda web no disponible: falta el paquete duckduckgo-search (pip install -r requirements.txt)."

    try:
        with DDGS() as ddgs:
            hits = list(ddgs.text(q, max_results=settings.web_search_max_results))
    except Exception as exc:  # noqa: BLE001
        logger.warning("search_web falló: %s", exc)
        return f"No pude completar la búsqueda ahora mismo: {exc!s}"

    if not hits:
        return "Sin resultados útiles para esa consulta. Prueba con otros términos."

    lines: list[str] = []
    for i, h in enumerate(hits, start=1):
        title = (h.get("title") or "").strip()
        body = (h.get("body") or "").strip()
        href = (h.get("href") or "").strip()
        chunk = f"{i}. {title}\n{body}"
        if href:
            chunk += f"\n{href}"
        lines.append(chunk)
    return "\n\n".join(lines)


@tool
def search_web(query: str) -> str:
    """
    Busca información pública en internet (noticias, tiempo, precios, docs generales, hechos recientes).
    No sustituye a Casa Logan: para archivos locales usa el RAG de Casa Logan.

    Args:
        query: Frase de búsqueda en español o inglés (concreta).
    """
    return _search_web_impl(query)


@tool
def search_casa_logan_rag(query: str) -> str:
    """
    Busca en el índice RAG de Casa Logan (fragmentos relevantes).

    Args:
        query: Pregunta o términos a buscar.
    """
    return _search_casa_logan(query)
