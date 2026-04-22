"""Historial de conversación por wa_id."""

import asyncio

from langchain_core.messages import AIMessage, HumanMessage

from app.conversation_history import (
    clear_for_tests,
    messages_for_chat,
    record_exchange,
    seconds_since_last_message,
)


def test_empty_history_only_current_user():
    clear_for_tests()
    try:

        async def t():
            msgs = await messages_for_chat("999", "solo esto")
            assert len(msgs) == 1
            assert isinstance(msgs[0], HumanMessage)
            assert msgs[0].content == "solo esto"
            assert await seconds_since_last_message("999") is None

        asyncio.run(t())
    finally:
        clear_for_tests()


def test_record_then_history_includes_prior():
    clear_for_tests()
    try:

        async def t():
            await record_exchange("999", "hola", "respuesta")
            assert await seconds_since_last_message("999") is not None
            msgs = await messages_for_chat("999", "segundo")
            assert len(msgs) == 3
            assert isinstance(msgs[0], HumanMessage)
            assert msgs[0].content == "hola"
            assert isinstance(msgs[1], AIMessage)
            assert msgs[1].content == "respuesta"
            assert msgs[2].content == "segundo"

        asyncio.run(t())
    finally:
        clear_for_tests()
