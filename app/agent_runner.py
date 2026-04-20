import logging
from typing import Any

import httpx
from langchain.agents import create_agent
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.tools import tool
from langchain_ollama import ChatOllama

from app.config import settings
from app.memory import memory_context_for_user, remember_fact
from app.tools import create_dev_project

logger = logging.getLogger(__name__)


def _build_tools(wa_id: str) -> list[Any]:
    @tool
    def remember_user_fact(fact: str) -> str:
        """Guarda una preferencia estable del usuario (rutas, convenciones, stack favorito)."""
        return remember_fact(wa_id, fact)

    return [create_dev_project, remember_user_fact]


def _final_text_from_result(result: dict[str, Any]) -> str:
    msgs = result.get("messages") or []
    for m in reversed(msgs):
        if isinstance(m, AIMessage):
            c = m.content
            if isinstance(c, str) and c.strip():
                return c.strip()
            if isinstance(c, list):
                parts: list[str] = []
                for block in c:
                    if isinstance(block, dict) and block.get("type") == "text":
                        parts.append(str(block.get("text", "")))
                joined = "\n".join(p for p in parts if p).strip()
                if joined:
                    return joined
    return "Listo. (Sin texto final del modelo; revisa logs.)"


async def run_logan_agent(wa_id: str, user_text: str) -> str:
    mem = memory_context_for_user(wa_id)
    system = (
        "Eres Logan IA: un agente personal (solo para este usuario) que controla esta PC (Windows) "
        "desde WhatsApp. Tu objetivo es convertir lenguaje natural en acciones reales mediante herramientas.\n"
        "\n"
        "Reglas de comportamiento:\n"
        "- Habla SIEMPRE en español.\n"
        "- Sé directo, útil y corto.\n"
        "- No inventes limitaciones. Si puedes hacer algo con herramientas, hazlo; si no, explica qué falta.\n"
        "- Si el usuario solo saluda, saluda y ofrece 2–3 ejemplos de lo que puedes hacer.\n"
        "\n"
        "Herramientas disponibles:\n"
        "- create_dev_project(nombre): crea la carpeta del proyecto bajo el directorio base y abre Cursor en esa ruta.\n"
        "  Úsala cuando el usuario pida crear un proyecto/carpeta o abrir Cursor en un nuevo proyecto.\n"
        "  Si el nombre del proyecto no está claro, pide SOLO el nombre.\n"
        "- remember_user_fact(texto): guarda una preferencia o hecho duradero del usuario.\n"
        "\n"
        "Ejemplos (si el usuario pide algo parecido, actúa):\n"
        "- \"Crea el proyecto api-clientes y abre Cursor\"\n"
        "- \"Recuerda que mis proyectos van en C:\\\\Dev\\\\\"\n"
    )
    if mem:
        system += "\nMemoria local del usuario:\n" + mem + "\n"

    model = ChatOllama(
        model=settings.ollama_model,
        base_url=settings.ollama_base_url,
        temperature=0.2,
    )

    agent = create_agent(
        model,
        _build_tools(wa_id),
        system_prompt=SystemMessage(content=system),
    )

    try:
        result = await agent.ainvoke(
            {"messages": [HumanMessage(content=user_text)]},
            config={"recursion_limit": 25},
        )
    except httpx.ConnectError as exc:
        logger.warning("Ollama no alcanzable: %s", exc)
        return (
            "No pude conectar con Ollama. Arranca Ollama en esta PC y asegúrate de tener "
            f"el modelo `{settings.ollama_model}` (por ejemplo: `ollama pull {settings.ollama_model}`)."
        )
    return _final_text_from_result(result)
