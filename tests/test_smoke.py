"""Pruebas de humo: API, verificación de webhook y simulador del agente."""

import json

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


def test_health(client: TestClient) -> None:
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_whatsapp_verify_ok(client: TestClient) -> None:
    r = client.get(
        "/webhook/whatsapp",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "logan-dev-local",
            "hub.challenge": "999888",
        },
    )
    assert r.status_code == 200
    assert r.text == "999888"


def test_whatsapp_verify_ok_at_root(client: TestClient) -> None:
    """Meta a veces usa solo la URL del túnel (/) como callback."""
    r = client.get(
        "/",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "logan-dev-local",
            "hub.challenge": "111222",
        },
    )
    assert r.status_code == 200
    assert r.text == "111222"


def test_root_info_without_hub(client: TestClient) -> None:
    r = client.get("/")
    assert r.status_code == 200
    body = r.json()
    assert body.get("service") == "Logan IA"


def test_whatsapp_verify_accepts_env_line_style_token(client: TestClient) -> None:
    """Si en Meta pegan WHATSAPP_VERIFY_TOKEN=valor, igual debe verificar."""
    r = client.get(
        "/",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "WHATSAPP_VERIFY_TOKEN=logan-dev-local",
            "hub.challenge": "xyz789",
        },
    )
    assert r.status_code == 200
    assert r.text == "xyz789"


def test_whatsapp_verify_forbidden(client: TestClient) -> None:
    r = client.get(
        "/webhook/whatsapp",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "token-incorrecto",
            "hub.challenge": "x",
        },
    )
    assert r.status_code == 403


def test_whatsapp_webhook_ignores_empty_messages(client: TestClient) -> None:
    payload = {"object": "whatsapp_business_account", "entry": []}
    r = client.post("/webhook/whatsapp", content=json.dumps(payload), headers={"Content-Type": "application/json"})
    assert r.status_code == 200
    assert r.json().get("status") == "ignored"


def test_whatsapp_webhook_post_at_root(client: TestClient) -> None:
    payload = {"object": "whatsapp_business_account", "entry": []}
    r = client.post("/", content=json.dumps(payload), headers={"Content-Type": "application/json"})
    assert r.status_code == 200
    assert r.json().get("status") == "ignored"


def test_simulate_returns_reply(client: TestClient) -> None:
    r = client.post(
        "/simulate",
        json={"wa_id": "5210000000000", "text": "Di solo 'pong' en una palabra, sin herramientas."},
    )
    assert r.status_code == 200
    data = r.json()
    assert "reply" in data
    assert isinstance(data["reply"], str)
    assert len(data["reply"]) > 0
