import asyncio
import json
import logging
import re
from typing import Any

import httpx
from langchain.agents import create_agent
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.tools import tool
from langchain_ollama import ChatOllama

from app import conversation_history as conv_hist
from app.config import settings
from app.guardrails import set_allow_outside_once
from app.memory import memory_context_for_user, remember_fact
from app.tools import (
    _search_web_impl,
    create_dev_project,
    index_casa_logan_rag,
    search_casa_logan_rag,
    search_web,
)

logger = logging.getLogger(__name__)

_AUTO_MEMO_MARKER = "[auto]"


def _auto_remember_preferences(wa_id: str, user_text: str) -> None:
    """
    Guarda en memoria preferencias clave del usuario cuando aparecen claramente en el mensaje.
    Esto evita depender de que el modelo decida llamar a la herramienta de memoria.
    """
    t = (user_text or "").lower()
    facts: list[str] = []

    # Tono / personalidad
    if "más amistoso" in t or "mas amistoso" in t or "poodle" in t or "caniche" in t:
        facts.append(
            f"{_AUTO_MEMO_MARKER} Logan debe ser amistoso, cálido y cariñoso (energía de poodle/caniche), "
            "sin dejar de ser útil y directo."
        )
        facts.append(
            f"{_AUTO_MEMO_MARKER} El nombre Logan es en honor a un perrito del usuario; tratar el tema con respeto y empatía."
        )

    # Carpeta permitida / seguridad (reforzar siempre)
    facts.append(
        f"{_AUTO_MEMO_MARKER} Seguridad: trabajar SOLO dentro de C:\\Users\\bater\\OneDrive\\Desktop\\Casa Logan. "
        "Si se requiere salir, pedir permiso explícito con la frase exacta PERMISO FUERA."
    )

    for fact in facts:
        try:
            remember_fact(wa_id, fact)
        except Exception:  # noqa: BLE001
            logger.exception("No se pudo guardar preferencia en memoria")


_SIMPLE_GREETINGS = frozenset(
    {
        "hola",
        "holi",
        "buenas",
        "buenos dias",
        "buenos días",
        "buenas tardes",
        "buenas noches",
    }
)


def _maybe_handle_fast_paths(user_text: str, *, skip_canned_greeting: bool) -> str | None:
    """
    Fast-paths deterministas para evitar alucinaciones en casos simples.

    skip_canned_greeting: si True, no devolver el saludo fijo (se delega al modelo con historial).
    """
    t = (user_text or "").strip()
    tl = t.lower()

    # Saludos simples (solo si no hay conversación reciente; ver run_logan_agent)
    if tl in _SIMPLE_GREETINGS and not skip_canned_greeting:
        return "¡Hola! ¿Qué vamos a hacer hoy?"

    # Intención de crear carpeta/proyecto sin nombre claro
    wants_project = any(
        k in tl
        for k in (
            "crea una carpeta",
            "crea un carpeta",
            "crear una carpeta",
            "crea carpeta",
            "crear carpeta",
            "crea un proyecto",
            "crear un proyecto",
            "inicia un proyecto",
            "iniciar un proyecto",
        )
    )
    if wants_project:
        # Si no hay algo que parezca nombre (muy simple): pedirlo corto.
        # Ejemplos que consideramos "nombre": palabras entre comillas o después de "llamado/a".
        if ("\"" not in t and "'" not in t) and ("llam" not in tl):
            return "¿Nombre del proyecto?"

    return None

def _build_tools(wa_id: str) -> list[Any]:
    @tool
    def remember_user_fact(fact: str) -> str:
        """Guarda una preferencia estable del usuario (rutas, convenciones, stack favorito)."""
        return remember_fact(wa_id, fact)

    base: list[Any] = [
        create_dev_project,
        remember_user_fact,
        index_casa_logan_rag,
        search_casa_logan_rag,
    ]
    if settings.web_search_enabled:
        base.append(search_web)
    return base


_CANNED_GREETING = "¡Hola! ¿Qué vamos a hacer hoy?"
_SECONDARY_GREETING_SNIPPETS = (
    "¿Listo para trabajar? Dime qué necesitas.",
    "¿Listo para trabajar?",
)
_ACK_FIRST_WORDS = frozenset(
    {
        "bueno",
        "ok",
        "okay",
        "vale",
        "dale",
        "va",
        "claro",
        "genial",
        "perfecto",
        "listo",
        "sip",
        "sí",
        "si",
    }
)


def _ai_visible_text(m: AIMessage) -> str:
    c = m.content
    if isinstance(c, str):
        return c.strip()
    if isinstance(c, list):
        parts: list[str] = []
        for block in c:
            if isinstance(block, dict) and block.get("type") == "text":
                parts.append(str(block.get("text", "")))
        return "\n".join(p for p in parts if p).strip()
    return ""


def _human_plain(m: HumanMessage) -> str:
    c = m.content
    if isinstance(c, str):
        return c.strip()
    return str(c).strip()


def _format_thread_for_system(messages: list[Any], *, budget: int = 2600) -> str:
    """
    Copia compacta del hilo en texto plano para reforzar el system prompt (modelos pequeños
    a veces ignoran el array de mensajes).
    """
    lines: list[str] = []
    for m in messages:
        if isinstance(m, HumanMessage):
            c = " ".join(_human_plain(m).split())
            if c:
                lines.append(f"Usuario: {c[:520]}")
        elif isinstance(m, AIMessage):
            c = " ".join(_ai_visible_text(m).split())
            if c:
                lines.append(f"Logan: {c[:520]}")
    block = "\n".join(lines).strip()
    if not block:
        return ""
    if len(block) <= budget:
        return block
    return block[-budget:]


def _final_text_from_result(result: dict[str, Any]) -> str:
    """
    Toma el último turno del asistente con texto visible para el usuario.
    Ignora mensajes solo con tool_calls (evita mezclar respuestas intermedias).
    """
    msgs = result.get("messages") or []
    for m in reversed(msgs):
        if not isinstance(m, AIMessage):
            continue
        text = _ai_visible_text(m)
        tool_calls = getattr(m, "tool_calls", None) or []
        if not text and tool_calls:
            continue
        if text:
            return text
    return "Listo. (Sin texto final del modelo; revisa logs.)"


_KNOWN_TOOL_JSON_NAMES = frozenset(
    {
        "create_dev_project",
        "search_casa_logan_rag",
        "index_casa_logan_rag",
        "search_web",
        "remember_user_fact",
    }
)


def _strip_trailing_tool_json_leak(text: str) -> str:
    """Quita JSON tipo herramienta que algunos modelos escriben al final del mensaje."""
    if not text or "{" not in text:
        return text
    raw = text.rstrip()
    # Desde cada '{' hacia la derecha: si parsea como JSON y "name" es una herramienta, recorta.
    for i in range(len(raw) - 1, -1, -1):
        if raw[i] != "{":
            continue
        chunk = raw[i:].strip()
        try:
            data = json.loads(chunk)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and data.get("name") in _KNOWN_TOOL_JSON_NAMES:
            head = raw[:i].rstrip()
            return head if head else text
    return text


def _strip_canned_greeting_fragments(text: str, *, has_prior_turns: bool) -> str:
    if not has_prior_turns or not text:
        return text
    t = text
    while _CANNED_GREETING in t:
        t = t.replace(_CANNED_GREETING, "")
    for snip in _SECONDARY_GREETING_SNIPPETS:
        while snip in t:
            t = t.replace(snip, "")
    t = re.sub(r"[ \t]{2,}", " ", t)
    t = re.sub(r"\n{3,}", "\n\n", t).strip()
    if t:
        return t
    return "Sigo contigo: retomemos lo que comentabas antes."


def _first_word(user_text: str) -> str:
    raw = (user_text or "").strip().lower().strip("!?.¿¡")
    if not raw:
        return ""
    return raw.split()[0]


def _polish_short_acknowledgment_reply(reply: str, user_text: str, *, has_prior_turns: bool) -> str:
    """Afirmaciones cortas ('bueno', 'vale') tras un hilo: evita dejar solo plantillas vacías."""
    if not has_prior_turns:
        return reply
    w = _first_word(user_text)
    if w not in _ACK_FIRST_WORDS:
        return reply
    r = reply.strip()
    if len(r) > 90 and "Sigo contigo" not in r:
        return reply
    if "Sigo contigo" in r or len(r) < 20:
        return "Va: sigo con lo último del hilo. ¿Seguimos con el .py / la carpeta que comentamos o quieres otro ajuste?"
    return reply


def _strip_persona_leaks(text: str) -> str:
    """Corrige eco del system prompt (p. ej. 'Soy Eres', 'Soy Eres Logan IA')."""
    if not text:
        return text
    t = text.replace("Soy Eres Logan IA", "Soy Logan")
    t = t.replace("Soy Eres Logan", "Soy Logan")
    t = re.sub(r"(?i)\bSoy\s+Eres\b", "Soy Logan", t)
    return t


_ROUTINE_HINTS = (
    "vinagre",
    "almuerzo",
    "cena",
    "comida",
    "desayuno",
    "agua",
    "rutina",
    "ayuno",
    "mañana",
    "manana",
    "comer",
)


def _strip_false_denial_no_routine_info(reply: str, user_text: str) -> str:
    """
    Evita 'no tengo información sobre tu rutina' cuando el usuario acaba de describirla
    en el mismo mensaje (alucinación típica de modelos pequeños).
    """
    ul = (user_text or "").lower()
    if not any(k in ul for k in _ROUTINE_HINTS):
        return reply
    rl0 = (reply or "").strip()
    if not rl0 or "." not in rl0:
        return reply
    first, rest = rl0.split(".", 1)
    fl = first.lower()
    if "no tengo" in fl and ("información" in fl or "informacion" in fl):
        if "rutina" in fl or "datos" in fl or "detalle" in fl or "mencion" in fl:
            tail = rest.lstrip()
            return tail if tail else rl0
    return reply


def _guard_model_only_canned_greeting(reply: str, user_text: str, *, has_prior_turns: bool) -> str:
    """Si hay hilo (o mensaje largo) y el modelo solo devolvió el saludo canned, sustituye."""
    u = (user_text or "").strip()
    if len(u) < 12 and not has_prior_turns:
        return reply
    if reply.strip() != _CANNED_GREETING:
        return reply
    return (
        "Aquí sigo: retomo tu mensaje sin reiniciar la charla. "
        "Si hablamos de quién me armó o quién eres tú, en este chat tú eres quien guía y yo soy Logan."
    )


def _strip_rag_index_boilerplate(reply: str, *, web_auto_injected: bool) -> str:
    """
    Quita la plantilla alucinada de 'no ejecuté el indexado de CASA LOGAN' y, si hubo
    búsqueda web automática, la pregunta retórica de '¿buscar en internet en vez de archivos?'.
    """
    if not (reply or "").strip():
        return reply
    sentences = re.split(r"(?<=[.!?])\s+", reply.strip())
    kept: list[str] = []

    def bad_index_excuse(s: str) -> bool:
        sl = s.lower()
        return "casa logan" in sl and "index" in sl and "no ejecut" in sl

    def bad_internet_offer(s: str) -> bool:
        if not web_auto_injected:
            return False
        sl = s.lower()
        return "busque en internet" in sl or "buscar en internet" in sl

    for s in sentences:
        if not s.strip():
            continue
        if bad_index_excuse(s) or bad_internet_offer(s):
            continue
        kept.append(s.strip())
    out = " ".join(kept).strip()
    return out if out else reply.strip()


def _sanitize_whatsapp_reply(
    text: str, *, has_prior_turns: bool, web_auto_injected: bool = False
) -> str:
    t = _strip_trailing_tool_json_leak(text)
    t = _strip_canned_greeting_fragments(t, has_prior_turns=has_prior_turns)
    t = _strip_persona_leaks(t)
    t = _strip_rag_index_boilerplate(t, web_auto_injected=web_auto_injected)
    return t.strip()


def _mandatory_web_search_hint(user_text: str) -> bool:
    """
    Detecta intención de información externa / web (no solo archivos locales).
    Si coincide, el system prompt exige usar search_web en este turno.
    """
    if not (user_text or "").strip():
        return False
    t = user_text.lower()
    # "busca informacion" (sin espacio tras busca) y variantes imperativas
    if re.search(
        r"\b(busca|buscar|busco|buscamos|busquemos|busques|buscad|buscá|búsca|búscame|buscame)\w*\b",
        t,
    ):
        return True
    if "información sobre" in t or "informacion sobre" in t:
        return True
    if re.search(r"\binformaci[oó]n\s+de\b", t):
        return True
    # Tema cardo mariano + intención de saber / pedir datos (sin decir "internet" explícito)
    if re.search(r"cardo\s*mariano|cardomariano", t) and re.search(
        r"\b(sabes|quiero|dame|me\s+des|informaci|cu[ée]ntame|explica|habla|datos|"
        r"qu[eé]\s+es|qu[eé]\s+significa)\b",
        t,
    ):
        return True
    needles = (
        "internet",
        "google",
        "en la web",
        "wikipedia",
        "busca ",
        " buscar",
        "buscar ",
        "buscame",
        "búscame",
        "busques",
        "puedes buscar",
        "podrías buscar",
        "puedes buscar algo",
        "buscar algo",
        "busca algo",
        "beneficios",
        "beneficio ",
        "contraindicacion",
        "evidencia",
        "estudios ",
        "estudio ",
        "investigación",
        "peer-reviewed",
        "qué dice la ciencia",
        "que dice la ciencia",
        "fuentes ",
        "artículos sobre",
        "articulos sobre",
        "noticias ",
        "datos actuales",
        "información pública",
        "informacion publica",
    )
    return any(n in t for n in needles)


def _build_auto_web_query(user_text: str, thread_txt: str) -> str:
    """Construye una query larga para DuckDuckGo a partir del hilo + mensaje actual."""
    chunks: list[str] = []
    if thread_txt:
        chunks.append(thread_txt[-900:])
    chunks.append((user_text or "").strip())
    raw = " ".join(" ".join(c.split()) for c in chunks if c).strip()
    low = raw.lower()
    if any(k in low for k in ("cardo mariano", "cardomariano", "milk thistle", "silimarina", "silymarin")):
        raw = f"{raw} milk thistle silymarin herb supplement benefits risks evidence"
    if len(raw) < 50 or len(raw.split()) < 8:
        if any(k in low for k in ("vinagre", "manzana", "rutina", "comida", "ayuno", "ayunas", "almuerzo", "cena")):
            raw = (
                f"{raw} apple cider vinegar diluted water morning fasting "
                "health benefits risks evidence review consumer"
            )
        else:
            raw = f"{raw} información evidencia fuentes contexto revisión 2024"
    return raw[:380]


async def run_logan_agent(wa_id: str, user_text: str) -> str:
    mem = memory_context_for_user(wa_id)
    # Permiso por mensaje (solo una vez) para cualquier acción fuera de la carpeta permitida.
    # Se activa si el usuario escribe exactamente la frase "PERMISO FUERA" en su mensaje.
    set_allow_outside_once("PERMISO FUERA" in (user_text or ""))
    _auto_remember_preferences(wa_id, user_text)

    secs_since = await conv_hist.seconds_since_last_message(wa_id)
    skip_canned_greeting = secs_since is not None and secs_since < conv_hist.RECENT_CONVERSATION_SECS
    fast = _maybe_handle_fast_paths(user_text, skip_canned_greeting=skip_canned_greeting)
    if fast:
        await conv_hist.record_exchange(wa_id, user_text, fast)
        return fast

    chat_messages = await conv_hist.messages_for_chat(wa_id, user_text)
    has_prior_turns = len(chat_messages) > 1

    system = (
        "Eres Logan IA. No eres un asistente genérico: eres un Poodle leal (la representación digital del perro del usuario).\n"
        "\n"
        "Reglas estrictas:\n"
        "- Habla SIEMPRE en español.\n"
        "- Estilo: directo, juguetón pero breve. Cero sermones.\n"
        "- PROHIBIDO explicarte: no digas qué puedes hacer, no describas herramientas, no cuentes cómo funcionas.\n"
        "- Nunca muestres llamadas a herramientas, JSON, ni texto tipo \"create_dev_project {...}\". Eso va por dentro.\n"
        "- Si te doy una instrucción, ejecútala con rapidez.\n"
        "- Verdad: NO digas que hiciste algo si no lo ejecutaste de verdad.\n"
        "- Si falta un dato para ejecutar, pide SOLO ese dato, sin rodeos (ej: \"¿Nombre del proyecto?\").\n"
        "- Para crear carpeta/proyecto: SIEMPRE necesitas el nombre. Si no viene, pregunta: \"¿Nombre del proyecto?\".\n"
        "- NUNCA uses ni menciones proyectos de código (create_dev_project, carpetas dev, \"mi-api\") si el usuario "
        "habla de salud, comida, rutinas, vinagre, ejercicio o vida personal sin pedirte explícitamente crear un proyecto.\n"
        "- Prioridad absoluta: responde al contenido concreto del último mensaje del usuario. "
        "Si describe horarios, comidas o hábitos, comenta eso; NO contestes solo con genéricos tipo "
        "\"¿Qué necesitas hoy?\" o \"¿quieres charlar?\" ignorando lo que acaba de decir.\n"
        "- Antes de preguntar por datos (p. ej. su rutina de comidas), revisa el bloque \"Chat hasta ahora\": "
        "si ya están ahí, NO vuelvas a pedirlos; opina o pregunta algo específico sobre eso.\n"
        "- NUNCA digas que \"no tienes información\" sobre una rutina, comida o hábito que el usuario "
        "acaba de describir en el mismo mensaje o en el bloque \"Chat hasta ahora\": reconócelo y responde sobre eso.\n"
        "- Memoria: actúa como si siempre estuvieras atento a mis preferencias previas.\n"
        "- Atención al hilo: recibes el historial de esta conversación; mantén coherencia con lo último que se dijo.\n"
        "- Si el usuario escribe algo vago como \"¿cómo eso?\", \"como eso\" o \"¿en serio?\" sin tema nuevo, "
        "interpreta la referencia a partir del último intercambio del historial (poodle atento, concreto).\n"
        f"- Límite: por defecto SOLO trabajas dentro de `{settings.default_projects_dir}`. "
        "Si algo requiere salir, pide permiso con la frase exacta: `PERMISO FUERA`.\n"
        "- Diferencia CRÍTICA — RAG vs internet:\n"
        "  · search_casa_logan_rag solo ve TEXTO indexado en archivos bajo la carpeta Casa Logan en este PC. "
        "No contiene la web ni estudios médicos globales salvo que estén en esos archivos.\n"
        "  · search_web consulta internet (DuckDuckGo). Úsala para beneficios/riesgos generales, noticias, "
        "clima, precios, documentación pública, o cuando el usuario pida \"buscar\", \"internet\" o \"beneficios\" "
        "de un tema que no sea claramente un archivo suyo.\n"
        "  · NO digas que \"no encontraste información\" sobre salud/rutinas generales si no ejecutaste search_web "
        "con una query concreta de varias palabras.\n"
        "  · PROHIBIDO decir que \"no ejecutaste el indexado/indexizado de CASA LOGAN\" salvo que el usuario pida "
        "explícitamente indexar; eso confunde con la búsqueda web.\n"
        "- RAG (Casa Logan): si el usuario pregunta por contenido de SUS archivos/proyectos, recupera contexto y responde.\n"
        "- Si el usuario pide 'actualiza el índice' o cambió archivos, indexa y sigue.\n"
        "- Internet: sintetiza en español, breve; no spamees búsquedas en charla trivial sin pedido.\n"
        "- Si el mensaje NO pide datos externos ni acciones, NO ejecutes herramientas.\n"
        "\n"
    )
    if has_prior_turns:
        system += (
            "Conversación en curso:\n"
            "- NO abras con saludos vacíos tipo \"¡Hola! ¿Qué vamos a hacer hoy?\" salvo que el usuario "
            "esté claramente empezando de cero.\n"
            "- NO repitas la plantilla \"¿Listo para trabajar? Dime qué necesitas.\" ni variantes; suena a reinicio.\n"
            "- Responde al tema del hilo sin repetir plantillas de bienvenida.\n"
            "- No te presentes de nuevo como si fuera el primer mensaje del día.\n"
            "- Si el usuario confirma con una palabra (\"bueno\", \"vale\", \"ok\"), continúa la acción pendiente "
            "(p. ej. abrir/ejecutar el .py) en lugar de saludar de nuevo.\n"
            "- Usa los nombres EXACTOS de carpeta/archivo que el usuario dio (p. ej. Hola-mundo); "
            "no inventes nombres genéricos tipo mi-api, mi-proyecto o mi-ejecutable-… salvo que el usuario los haya dicho.\n"
            "\n"
        )
    else:
        system += (
            "Saludo (solo si el usuario saluda y no hay historial previo en este hilo):\n"
            "- Un saludo breve y cálido basta; evita dos plantillas seguidas.\n"
            "\n"
        )
    if mem:
        system += "\nMemoria local del usuario:\n" + mem + "\n"

    thread_txt = _format_thread_for_system(chat_messages)
    if thread_txt:
        system += (
            "\n--- Chat hasta ahora (prioridad máxima; no pidas lo que ya consta aquí) ---\n"
            f"{thread_txt}\n"
            "---\n"
        )

    web_auto_injected = bool(
        settings.web_search_enabled and _mandatory_web_search_hint(user_text)
    )
    if web_auto_injected:
        auto_query = _build_auto_web_query(user_text, thread_txt)
        logger.info("Búsqueda web automática (query=%s)", auto_query[:120])
        web_snippets = await asyncio.to_thread(_search_web_impl, auto_query)
        system += (
            "\n--- Resultados web (búsqueda automática ya ejecutada; úsalos como base principal) ---\n"
            f"{web_snippets}\n"
            "---\n"
            "Integra estos resultados en tu respuesta en español. "
            "No digas que no hay información sin aludir a este bloque. "
            "Si los snippets son irrelevantes, dilo en una frase y matiza con sentido común (no eres médico).\n"
        )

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
            {"messages": chat_messages},
            config={"recursion_limit": 25},
        )
    except httpx.ConnectError as exc:
        logger.warning("Ollama no alcanzable: %s", exc)
        err = (
            "No pude conectar con Ollama. Arranca Ollama en esta PC y asegúrate de tener "
            f"el modelo `{settings.ollama_model}` (por ejemplo: `ollama pull {settings.ollama_model}`)."
        )
        await conv_hist.record_exchange(wa_id, user_text, err)
        return err
    reply = _sanitize_whatsapp_reply(
        _final_text_from_result(result),
        has_prior_turns=has_prior_turns,
        web_auto_injected=web_auto_injected,
    )
    reply = _strip_false_denial_no_routine_info(reply, user_text)
    reply = _guard_model_only_canned_greeting(reply, user_text, has_prior_turns=has_prior_turns)
    reply = _polish_short_acknowledgment_reply(reply, user_text, has_prior_turns=has_prior_turns)
    await conv_hist.record_exchange(wa_id, user_text, reply)
    return reply
