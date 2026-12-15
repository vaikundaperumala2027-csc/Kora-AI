import json
from io import BytesIO
from urllib.error import HTTPError

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app import main
from app.providers import (
    CloudflareImageProvider,
    GeminiProvider,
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
    monkeypatch.setattr(main.provider.settings, "provider", "ollama")
    monkeypatch.setattr(main.provider.settings, "image_provider", "cloudflare")
    monkeypatch.setattr(main.provider.settings, "openai_api_key", None)
    monkeypatch.setattr(main.provider.settings, "gemini_api_key", None)
    monkeypatch.setattr(main.provider.settings, "cloudflare_account_id", None)
    monkeypatch.setattr(main.provider.settings, "cloudflare_api_token", None)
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

def test_capabilities_are_explicit_about_unimplemented_pairing():
    response = client.get("/api/v1/capabilities")

    assert response.status_code == 200
    assert response.json()["device_pairing"]["available"] is True
    assert response.json()["image_generation"]["available"] is False

def test_image_generation_requires_cloudflare_account_and_token():
    response = client.post("/api/v1/images/generate", json={"prompt": "A blue mountain"})

    assert response.status_code == 503
    assert "KORA_CLOUDFLARE_ACCOUNT_ID" in response.json()["detail"]
    assert "KORA_CLOUDFLARE_API_TOKEN" in response.json()["detail"]

def test_image_generation_returns_generated_image(monkeypatch):
    monkeypatch.setattr(main.provider.settings, "image_provider", "openai")
    monkeypatch.setattr(main.provider.settings, "openai_api_key", SecretStr("openai-test-key"))
    monkeypatch.setattr(OpenAIProvider, "generate_image", lambda _provider, prompt: "aGVsbG8=")

    response = client.post("/api/v1/images/generate", json={"prompt": "A blue mountain"})

    assert response.status_code == 200
    assert response.json() == {
        "image": "aGVsbG8=",
        "mime_type": "image/png",
        "provider": "openai:gpt-image-1",
    }


def test_gemini_image_generation_uses_gemini_key_without_changing_chat_provider(monkeypatch):
    monkeypatch.setattr(main.provider.settings, "image_provider", "gemini")
    monkeypatch.setattr(main.provider.settings, "gemini_api_key", SecretStr("gemini-test-key"))
    monkeypatch.setattr(
        GeminiProvider,
        "generate_image",
        lambda _provider, prompt: ("aGVsbG8=", "image/png"),
    )

    response = client.post("/api/v1/images/generate", json={"prompt": "A calm forest"})

    assert response.status_code == 200
    assert response.json() == {
        "image": "aGVsbG8=",
        "mime_type": "image/png",
        "provider": "gemini:gemini-3.1-flash-image",
    }


def test_capabilities_report_cloudflare_free_tier_setup_requirements():
    response = client.get("/api/v1/capabilities")

    assert response.status_code == 200
    assert response.json()["image_generation"] == {
        "available": False,
        "provider": "cloudflare:@cf/black-forest-labs/flux-1-schnell",
        "detail": (
            "Set KORA_CLOUDFLARE_ACCOUNT_ID and KORA_CLOUDFLARE_API_TOKEN "
            "in apps/backend/.env to use the Cloudflare free allocation."
        ),
    }


def test_capabilities_report_cloudflare_ready_when_credentials_are_set(monkeypatch):
    monkeypatch.setattr(main.provider.settings, "cloudflare_account_id", "a" * 32)
    monkeypatch.setattr(
        main.provider.settings,
        "cloudflare_api_token",
        SecretStr("cloudflare-test-token"),
    )

    response = client.get("/api/v1/capabilities")

    assert response.status_code == 200
    assert response.json()["image_generation"] == {
        "available": True,
        "provider": "cloudflare:@cf/black-forest-labs/flux-1-schnell",
        "detail": "Ready - Cloudflare Workers AI includes 10,000 free Neurons per day.",
    }


def test_cloudflare_image_generation_uses_configured_free_image_provider(monkeypatch):
    monkeypatch.setattr(main.provider.settings, "cloudflare_account_id", "a" * 32)
    monkeypatch.setattr(
        main.provider.settings,
        "cloudflare_api_token",
        SecretStr("cloudflare-test-token"),
    )
    monkeypatch.setattr(
        CloudflareImageProvider,
        "generate_image",
        lambda _provider, prompt: ("aGVsbG8=", "image/jpeg"),
    )

    response = client.post("/api/v1/images/generate", json={"prompt": "A calm forest"})

    assert response.status_code == 200
    assert response.json() == {
        "image": "aGVsbG8=",
        "mime_type": "image/jpeg",
        "provider": "cloudflare:@cf/black-forest-labs/flux-1-schnell",
    }


def test_capabilities_select_gemini_images_when_explicitly_configured(monkeypatch):
    monkeypatch.setattr(main.provider.settings, "image_provider", "gemini")
    monkeypatch.setattr(main.provider.settings, "gemini_api_key", SecretStr("gemini-test-key"))

    response = client.get("/api/v1/capabilities")

    assert response.status_code == 200
    assert response.json()["image_generation"] == {
        "available": True,
        "provider": "gemini:gemini-3.1-flash-image",
        "detail": "Ready",
    }


def test_diagram_generation_returns_mermaid_from_the_configured_provider(monkeypatch):
    mermaid = "flowchart TD\n  A[Start] --> B[Finish]"
    monkeypatch.setattr(main.provider, "generate_reply", lambda _messages: mermaid)

    response = client.post(
        "/api/v1/diagrams/generate",
        json={"description": "A customer signs in and reaches the home screen"},
    )

    assert response.status_code == 200
    assert response.json()["mermaid"] == mermaid


def test_diagram_generation_rejects_non_mermaid_provider_output(monkeypatch):
    monkeypatch.setattr(main.provider, "generate_reply", lambda _messages: "Here is your diagram.")

    response = client.post(
        "/api/v1/diagrams/generate",
        json={"description": "A simple approval process"},
    )

    assert response.status_code == 502


def test_image_generation_rejects_empty_prompt():
    response = client.post("/api/v1/images/generate", json={"prompt": "   "})

    assert response.status_code == 422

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
    provider = OpenAIProvider(ProviderSettings(_env_file=None))

    assert provider.status()["available"] is False
    with pytest.raises(ProviderUnavailable, match="KORA_OPENAI_API_KEY"):
        list(provider.stream_reply([{"role": "user", "content": "hello"}]))

def test_gemini_provider_streams_using_backend_key(monkeypatch):
    settings = ProviderSettings(
        gemini_api_key=SecretStr("gemini-private-test-key"),
        gemini_model="gemini-test",
    )
    gemini = GeminiProvider(settings)
    captured_requests = []

    def fake_urlopen(request, timeout):
        captured_requests.append(request)
        if request.full_url.endswith("/models"):
            assert timeout == 5
            return BytesIO(b'{"data":[{"id":"gemini-test"}]}')
        assert timeout == settings.gemini_timeout_seconds
        return BytesIO(b'data: {"choices":[{"delta":{"content":"Vanakkam"}}]}\n\ndata: [DONE]\n\n')

    monkeypatch.setattr("app.providers.urlopen", fake_urlopen)

    assert list(gemini.stream_reply([{"role": "user", "content": "Hi"}])) == ["Vanakkam"]
    assert captured_requests[0].full_url == (
        "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
    )
    assert captured_requests[0].get_header("Authorization") == "Bearer gemini-private-test-key"
    assert "gemini-private-test-key" not in repr(gemini.status())

def test_gemini_provider_requires_backend_key():
    gemini = GeminiProvider(ProviderSettings(_env_file=None))

    assert gemini.status()["available"] is False
    with pytest.raises(ProviderUnavailable, match="KORA_GEMINI_API_KEY"):
        list(gemini.stream_reply([{"role": "user", "content": "Hi"}]))

def test_provider_router_supports_explicit_gemini_selection():
    router = ProviderRouter(ProviderSettings(provider="gemini", gemini_api_key=SecretStr("")))

    assert router.provider_id == "gemini"
    assert router.status()["available"] is False


def test_gemini_image_provider_uses_api_key_header_and_extracts_image(monkeypatch):
    gemini = GeminiProvider(
        ProviderSettings(gemini_api_key=SecretStr("image-test-key"), gemini_timeout_seconds=1)
    )
    captured = []

    class FakeResponse(BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            self.close()

    def fake_urlopen(request, timeout):
        captured.append(request)
        assert timeout == 1
        return FakeResponse(b'{"output_image":{"mime_type":"image/png","data":"aGVsbG8="}}')

    monkeypatch.setattr("app.providers.urlopen", fake_urlopen)

    assert gemini.generate_image("A neat flowchart") == ("aGVsbG8=", "image/png")
    assert captured[0].full_url.endswith("/v1beta/interactions")
    assert captured[0].get_header("X-goog-api-key") == "image-test-key"
    assert captured[0].get_header("Authorization") is None


def test_gemini_image_provider_explains_403_without_exposing_api_key(monkeypatch):
    api_key = "image-test-key"
    gemini = GeminiProvider(ProviderSettings(gemini_api_key=SecretStr(api_key)))
    body = json.dumps(
        {
            "error": {
                "status": "PERMISSION_DENIED",
                "message": f"Key {api_key} is not allowed to use the Interactions API.",
            }
        }
    ).encode()

    def reject_request(_request, timeout):
        raise HTTPError("https://example.test/interactions", 403, "Forbidden", None, BytesIO(body))

    monkeypatch.setattr("app.providers.urlopen", reject_request)

    with pytest.raises(ProviderError, match="PERMISSION_DENIED") as error:
        gemini.generate_image("A neat flowchart")

    assert "not allowed to use the Interactions API" in str(error.value)
    assert api_key not in str(error.value)


def test_cloudflare_image_provider_posts_to_workers_ai_and_extracts_image(monkeypatch):
    settings = ProviderSettings(
        _env_file=None,
        cloudflare_account_id="a" * 32,
        cloudflare_api_token=SecretStr("cloudflare-test-token"),
        cloudflare_timeout_seconds=7,
    )
    cloudflare = CloudflareImageProvider(settings)
    captured = []

    class FakeResponse(BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            self.close()

    def fake_urlopen(request, timeout):
        captured.append(request)
        assert timeout == 7
        return FakeResponse(b'{"success":true,"result":{"image":"aGVsbG8="}}')

    monkeypatch.setattr("app.providers.urlopen", fake_urlopen)

    assert cloudflare.generate_image("A neat flowchart") == ("aGVsbG8=", "image/jpeg")
    assert captured[0].full_url == (
        "https://api.cloudflare.com/client/v4/accounts/"
        f"{'a' * 32}/ai/run/@cf/black-forest-labs/flux-1-schnell"
    )
    assert captured[0].get_header("Authorization") == "Bearer cloudflare-test-token"
    assert json.loads(captured[0].data) == {"prompt": "A neat flowchart", "steps": 4}


def test_cloudflare_image_provider_rejects_invalid_account_id():
    cloudflare = CloudflareImageProvider(
        ProviderSettings(
            _env_file=None,
            cloudflare_account_id="not-an-account-id",
            cloudflare_api_token=SecretStr("cloudflare-test-token"),
        )
    )

    with pytest.raises(ProviderError, match="32-character hexadecimal"):
        cloudflare.generate_image("A neat flowchart")


def test_remote_pairing_requires_pc_approval_before_phone_can_control_desktop():
    registered = client.post("/api/v1/remote/desktops", json={"name": "Office PC"})
    assert registered.status_code == 200
    desktop_id = registered.json()["desktop_id"]
    desktop_headers = {"Authorization": f"Bearer {registered.json()['desktop_token']}"}

    started = client.post(
        f"/api/v1/remote/desktops/{desktop_id}/pairings",
        headers=desktop_headers,
    )
    assert started.status_code == 200
    claimed = client.post(
        "/api/v1/remote/pair",
        json={"code": started.json()["code"], "name": "Vaiku phone"},
    )
    assert claimed.status_code == 200
    assert claimed.json()["state"] == "pending_approval"

    phone_headers = {
        "Authorization": f"Bearer {claimed.json()['mobile_token']}",
        "X-Kora-Poll-Secret": claimed.json()["poll_secret"],
    }
    status = client.get(
        f"/api/v1/remote/pairings/{claimed.json()['pairing_id']}",
        headers=phone_headers,
    )
    assert status.json()["state"] == "pending_approval"
    assert client.post("/api/v1/remote/actions", headers=phone_headers, json={
        "action": "open_gmail"
    }).status_code == 401

    pending = client.get("/api/v1/remote/desktops/pairings", headers=desktop_headers)
    assert pending.json()["pairings"][0]["name"] == "Vaiku phone"
    approved = client.post(
        f"/api/v1/remote/desktops/pairings/{claimed.json()['pairing_id']}/approve",
        headers=desktop_headers,
    )
    assert approved.status_code == 200

    action = client.post(
        "/api/v1/remote/actions",
        headers={"Authorization": f"Bearer {claimed.json()['mobile_token']}"},
        json={"action": "youtube_search", "query": "Ilayaraja"},
    )
    assert action.status_code == 200
    next_action = client.get("/api/v1/remote/desktops/actions/next", headers=desktop_headers)
    assert next_action.json()["action"]["query"] == "Ilayaraja"
    result = client.post(
        f"/api/v1/remote/desktops/actions/{action.json()['action_id']}/result",
        headers=desktop_headers,
        json={"outcome": "completed", "result": "Opened YouTube search results."},
    )
    assert result.status_code == 200
    assert client.get(
        f"/api/v1/remote/actions/{action.json()['action_id']}",
        headers={"Authorization": f"Bearer {claimed.json()['mobile_token']}"},
    ).json()["state"] == "completed"


def test_production_api_requires_configured_api_key(monkeypatch):
    monkeypatch.setenv("KORA_ENV", "production")
    monkeypatch.setenv("KORA_API_TOKEN", "test-api-token")

    assert client.get("/api/v1/providers").status_code == 401
    assert client.get(
        "/api/v1/providers",
        headers={"X-Kora-Api-Key": "test-api-token"},
    ).status_code == 200
    assert client.get("/api/v1/health").status_code == 200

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
