import logging
import subprocess
import sys
from pathlib import Path

from langchain_core.tools import tool

from app.config import settings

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
