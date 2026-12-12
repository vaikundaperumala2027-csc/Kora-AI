from io import BytesIO
from urllib.error import HTTPError

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app import main
from app.providers import (
    OllamaProvider,
    OpenAIProvider,
    ProviderError,
    ProviderRouter,
    ProviderSettings,
    ProviderUnavailable,
)

app = main.app

client = TestClient(app)

@pytest.fixture(autouse=True)
def mock_provider(monkeypatch):
    monkeypatch.setattr(
        main.provider,
        "generate_reply",
        lambda messages: "KORA test reply" if messages else "",
    )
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
        if not messages:
            return iter(())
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
        assert args and kwargs["timeout"] == 120
        raise error

    monkeypatch.setattr("app.providers.urlopen", raise_not_found)
    local_provider = OllamaProvider(ProviderSettings(ollama_model="llama3.2"))

    with pytest.raises(ProviderUnavailable, match=r"ollama pull llama3\.2"):
        local_provider.generate_reply([{"role": "user", "content": "hello"}])

def test_provider_timeout_is_reported_as_unavailable(monkeypatch):
    def timeout(_request, timeout):
        assert _request.full_url.endswith("/api/chat")
        assert timeout == 0.01
        raise TimeoutError

    monkeypatch.setattr("app.providers.urlopen", timeout)
    local_provider = OllamaProvider(ProviderSettings(ollama_timeout_seconds=0.01))

    with pytest.raises(ProviderUnavailable, match="Cannot reach ollama"):
        local_provider.generate_reply([{"role": "user", "content": "hello"}])

def test_streaming_chat_sends_deltas_and_persists_response(monkeypatch):
    monkeypatch.setattr(
        main.provider,
        "stream_reply",
        lambda messages: iter(["KORA ", "stream"]) if messages else iter(()),
    )

    response = client.post("/api/v1/chat/stream", json={"message": "Stream this"})

    assert response.status_code == 200
    assert '"content": "KORA "' in response.text
    assert '"content": "stream"' in response.text
    assert '"type": "done"' in response.text
    conversation_id = int(response.text.split('"conversation_id": ')[1].split(",")[0])
    history = client.get(f"/api/v1/conversations/{conversation_id}/messages")
    assert [item["content"] for item in history.json()] == ["Stream this", "KORA stream"]

def test_openai_provider_parses_server_sent_event_chunks(monkeypatch):
    provider = OpenAIProvider(
        ProviderSettings(openai_api_key=SecretStr("test-key"), openai_model="test-model")
    )
    chunks = (
        b'data: {"choices":[{"delta":{"content":"Hello "}}]}\n\n'
        b'data: {"choices":[{"delta":{"content":"KORA"}}]}\n\n'
        b"data: [DONE]\n\n"
    )
    def fake_urlopen(_request, timeout):
        assert _request.full_url.endswith("/chat/completions")
        assert timeout == provider.timeout
        return BytesIO(chunks)

    monkeypatch.setattr("app.providers.urlopen", fake_urlopen)

    assert list(provider.stream_reply([{"role": "user", "content": "hi"}])) == ["Hello ", "KORA"]

def test_openai_provider_sends_api_key_only_in_authorization_header(monkeypatch):
    provider = OpenAIProvider(
        ProviderSettings(openai_api_key=SecretStr("private-test-key"), openai_model="test-model")
    )
    captured_requests = []

    def fake_urlopen(request, timeout):
        captured_requests.append((request, timeout))
        if request.full_url.endswith("/models"):
            return BytesIO(b'{"data":[{"id":"test-model"}]}')
        return BytesIO(b'data: {"choices":[{"delta":{"content":"ok"}}]}\n\ndata: [DONE]\n\n')

    monkeypatch.setattr("app.providers.urlopen", fake_urlopen)

    assert list(provider.stream_reply([{"role": "user", "content": "hello"}])) == ["ok"]
    assert captured_requests[0][0].get_header("Authorization") == "Bearer private-test-key"
    assert "private-test-key" not in repr(provider.status())

def test_openai_provider_refuses_non_https_cloud_endpoint():
    provider = OpenAIProvider(
        ProviderSettings(
            openai_api_key=SecretStr("test-key"),
            openai_base_url="http://api.example.com/v1",
        )
    )

    with pytest.raises(ProviderError, match="must use HTTPS"):
        provider._url("/chat/completions")

def test_openai_provider_requires_a_backend_api_key():
    provider = OpenAIProvider(ProviderSettings())

    assert provider.status()["available"] is False
    with pytest.raises(ProviderUnavailable, match="KORA_OPENAI_API_KEY"):
        list(provider.stream_reply([{"role": "user", "content": "hello"}]))

def test_router_does_not_fallback_to_cloud_or_local_implicitly():
    router = ProviderRouter(
        ProviderSettings(provider="openai", openai_api_key=SecretStr(""))
    )

    with pytest.raises(ProviderUnavailable, match="KORA_OPENAI_API_KEY"):
        list(router.stream_reply([{"role": "user", "content": "hello"}]))

    assert router.provider_id == "openai"

def test_streaming_provider_error_is_reported_without_persisting_messages(monkeypatch):
    before = {item["id"] for item in client.get("/api/v1/conversations").json()}

    def unavailable(messages):
        def chunks():
            if messages:
                raise ProviderUnavailable("Ollama model is offline")
            yield ""

        return chunks()

    monkeypatch.setattr(main.provider, "stream_reply", unavailable)
    response = client.post("/api/v1/chat/stream", json={"message": "Do not save"})

    assert response.status_code == 200
    assert '"type": "error"' in response.text
    assert "Ollama model is offline" in response.text
    after = {item["id"] for item in client.get("/api/v1/conversations").json()}
    assert after == before

def test_unknown_conversation_returns_404():
    response = client.get("/api/v1/conversations/999999/messages")
    assert response.status_code == 404
