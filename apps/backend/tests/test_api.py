from io import BytesIO
from urllib.error import HTTPError

import pytest
from fastapi.testclient import TestClient

from app import main
from app.providers import OllamaProvider, ProviderSettings, ProviderUnavailable

app = main.app

client = TestClient(app)

@pytest.fixture(autouse=True)
def mock_provider(monkeypatch):
    monkeypatch.setattr(main.provider, "generate_reply", lambda messages: "KORA test reply")
    monkeypatch.setattr(
        main.provider,
        "status",
        lambda: {
            "id": "ollama",
            "name": "Ollama (local)",
            "type": "local",
            "available": True,
            "is_real_ai": True,
            "model": "llama3.2",
            "detail": "Ready",
        },
    )

def test_health_reports_database():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["database"] == "connected"

def test_provider_endpoint_reports_local_model():
    response = client.get("/api/v1/providers")
    assert response.status_code == 200
    assert response.json()["providers"][0]["id"] == "ollama"
    assert response.json()["providers"][0]["is_real_ai"] is True

def test_chat_persists_conversation():
    response = client.post("/api/v1/chat", json={"message": "Test KORA persistence"})
    assert response.status_code == 200
    data = response.json()
    assert data["provider"] == "ollama:llama3.2"
    history = client.get(f"/api/v1/conversations/{data['conversation_id']}/messages")
    assert history.status_code == 200
    assert len(history.json()) == 2
    assert history.json()[1]["content"] == "KORA test reply"

def test_chat_sends_recent_history_to_provider(monkeypatch):
    captured_messages = []
    monkeypatch.setattr(
        main.provider,
        "generate_reply",
        lambda messages: captured_messages.extend(messages) or "KORA test reply",
    )
    first = client.post("/api/v1/chat", json={"message": "Remember this"})
    conversation_id = first.json()["conversation_id"]
    response = client.post(
        "/api/v1/chat",
        json={"message": "What did I say?", "conversation_id": conversation_id},
    )
    assert response.status_code == 200
    assert captured_messages[-3:] == [
        {"role": "user", "content": "Remember this"},
        {"role": "assistant", "content": "KORA test reply"},
        {"role": "user", "content": "What did I say?"},
    ]

def test_unavailable_provider_does_not_save_user_message(monkeypatch):
    before = {item["id"] for item in client.get("/api/v1/conversations").json()}

    def unavailable(messages):
        raise ProviderUnavailable("Ollama is offline")

    monkeypatch.setattr(main.provider, "generate_reply", unavailable)
    response = client.post("/api/v1/chat", json={"message": "This should not be saved"})
    assert response.status_code == 503
    after = {item["id"] for item in client.get("/api/v1/conversations").json()}
    assert after == before

def test_missing_ollama_model_reports_install_command(monkeypatch):
    error = HTTPError(
        "http://127.0.0.1:11434/api/chat",
        404,
        "Not Found",
        {},
        BytesIO(b'{"error":"model \'llama3.2\' not found"}'),
    )

    def raise_not_found(*args, **kwargs):
        raise error

    monkeypatch.setattr("app.providers.urlopen", raise_not_found)
    local_provider = OllamaProvider(ProviderSettings(ollama_model="llama3.2"))

    with pytest.raises(ProviderUnavailable, match=r"ollama pull llama3\.2"):
        local_provider.generate_reply([{"role": "user", "content": "hello"}])

def test_unknown_conversation_returns_404():
    response = client.get("/api/v1/conversations/999999/messages")
    assert response.status_code == 404
