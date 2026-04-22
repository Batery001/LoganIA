"""Sanitizado de respuestas (JSON de herramientas, saludo duplicado)."""

from langchain_core.messages import AIMessage, HumanMessage

from app.agent_runner import (
    _format_thread_for_system,
    _guard_model_only_canned_greeting,
    _polish_short_acknowledgment_reply,
    _sanitize_whatsapp_reply,
    _strip_false_denial_no_routine_info,
    _strip_rag_index_boilerplate,
)


def test_strip_trailing_create_dev_json():
    raw = (
        'Para crear un proyecto ejecuto la función.\n'
        '{"name": "create_dev_project", "parameters": {"project_name": "mi-api"}}'
    )
    out = _sanitize_whatsapp_reply(raw, has_prior_turns=True)
    assert "mi-api" not in out
    assert "create_dev_project" not in out
    assert "Para crear" in out


def test_strip_canned_greeting_when_prior_context():
    raw = "¡Hola! ¿Qué vamos a hacer hoy?\n\nSigo con el tema del vinagre: una cucharada suele bastar."
    out = _sanitize_whatsapp_reply(raw, has_prior_turns=True)
    assert "¿Qué vamos a hacer hoy?" not in out
    assert "vinagre" in out


def test_keep_greeting_when_no_prior():
    raw = "¡Hola! ¿Qué vamos a hacer hoy?"
    out = _sanitize_whatsapp_reply(raw, has_prior_turns=False)
    assert out == raw


def test_strip_canned_greeting_embedded_in_sentence():
    raw = "Charlemos. ¡Hola! ¿Qué vamos a hacer hoy? Sigo con tu rutina."
    out = _sanitize_whatsapp_reply(raw, has_prior_turns=True)
    assert "¿Qué vamos a hacer hoy?" not in out
    assert "rutina" in out


def test_strip_soy_eres_logan_leak():
    raw = "Soy Eres Logan IA, tu asistente leal."
    out = _sanitize_whatsapp_reply(raw, has_prior_turns=False)
    assert "Eres Logan" not in out
    assert "Soy Logan" in out


def test_strip_soy_eres_comma_leak():
    raw = "Soy Eres, tu asistente leal Poodle."
    out = _sanitize_whatsapp_reply(raw, has_prior_turns=False)
    assert "Soy Eres" not in out
    assert "Soy Logan" in out


def test_strip_false_denial_when_user_gave_routine():
    user = "a las 8 tomo vinagre con agua, ¿es buena mi rutina?"
    reply = (
        "Lo siento, pero no tengo información sobre una rutina específica como la que mencionas. "
        "Sin embargo, lo que describes suena razonable."
    )
    out = _strip_false_denial_no_routine_info(reply, user)
    assert "no tengo información" not in out.lower()
    assert "Sin embargo" in out or "razonable" in out.lower()


def test_guard_only_canned_when_substantive_user():
    out = _guard_model_only_canned_greeting(
        "¡Hola! ¿Qué vamos a hacer hoy?",
        "sabes quien soy yo en realidad?",
        has_prior_turns=True,
    )
    assert out != "¡Hola! ¿Qué vamos a hacer hoy?"
    assert "Logan" in out


def test_guard_canned_when_short_message_but_has_prior():
    out = _guard_model_only_canned_greeting(
        "¡Hola! ¿Qué vamos a hacer hoy?",
        "hola",
        has_prior_turns=True,
    )
    assert out != "¡Hola! ¿Qué vamos a hacer hoy?"


def test_strip_hola_plus_listo_templates_when_prior():
    raw = "¡Hola! ¿Qué vamos a hacer hoy? ¿Listo para trabajar? Dime qué necesitas."
    out = _sanitize_whatsapp_reply(raw, has_prior_turns=True)
    assert "Qué vamos a hacer hoy" not in out
    assert "Listo para trabajar" not in out


def test_polish_bueno_after_strip_to_fallback():
    raw = _sanitize_whatsapp_reply(
        "¡Hola! ¿Qué vamos a hacer hoy? ¿Listo para trabajar? Dime qué necesitas.",
        has_prior_turns=True,
    )
    out = _polish_short_acknowledgment_reply(raw, "bueno", has_prior_turns=True)
    assert "Va:" in out or ".py" in out


def test_strip_casa_logan_index_excuse_and_internet_offer():
    raw = (
        "Disculpa, no ejecuté el indexado de CASA LOGAN. "
        "¿Quieres que busque en internet por 'cardo mariano' en lugar de buscar en archivos? "
        "El cardo mariano es una planta."
    )
    out = _strip_rag_index_boilerplate(raw, web_auto_injected=True)
    assert "indexado" not in out.lower()
    assert "busque en internet" not in out.lower()
    assert "cardo mariano" in out.lower()


def test_format_thread_for_system():
    msgs = [
        HumanMessage(content="Como pan a las 8"),
        AIMessage(content="Entendido."),
        HumanMessage(content="¿Y el vinagre?"),
    ]
    s = _format_thread_for_system(msgs)
    assert "Usuario:" in s
    assert "Logan:" in s
    assert "vinagre" in s
