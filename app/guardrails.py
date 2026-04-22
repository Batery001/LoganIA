from __future__ import annotations

from contextvars import ContextVar
from pathlib import Path

from app.config import settings

# Permiso temporal (por mensaje) para operar fuera del root permitido.
_ALLOW_OUTSIDE_ONCE: ContextVar[bool] = ContextVar("ALLOW_OUTSIDE_ONCE", default=False)


def set_allow_outside_once(allowed: bool) -> None:
    _ALLOW_OUTSIDE_ONCE.set(bool(allowed))


def is_outside_allowed() -> bool:
    return bool(_ALLOW_OUTSIDE_ONCE.get())


def allowed_root_dir() -> Path:
    return Path(settings.default_projects_dir).expanduser().resolve()


def ensure_within_allowed_root(path: Path) -> tuple[bool, str]:
    """
    Devuelve (ok, mensaje_error). Si ok=False, el mensaje explica cómo dar permiso.
    """
    root = allowed_root_dir()
    target = Path(path).expanduser().resolve()

    try:
        target.relative_to(root)
    except ValueError:
        if is_outside_allowed():
            return True, ""
        return (
            False,
            "Bloqueado: esta acción intenta operar fuera de la carpeta permitida "
            f"`{root}`. Si de verdad quieres permitirlo SOLO UNA VEZ, responde con "
            "la frase exacta: `PERMISO FUERA` y vuelve a pedir la acción.",
        )

    return True, ""

