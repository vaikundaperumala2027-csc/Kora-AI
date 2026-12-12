import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from pydantic_settings import BaseSettings, SettingsConfigDict


class ProviderError(Exception):
    pass


class ProviderUnavailable(ProviderError):
    pass


class ProviderSettings(BaseSettings):
    provider: str = "ollama"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.2"
    ollama_timeout_seconds: float = 120

    model_config = SettingsConfigDict(
        env_prefix="KORA_",
        env_file=str(Path(__file__).resolve().parents[1] / ".env"),
        extra="ignore",
    )


class OllamaProvider:
    def __init__(self, settings: ProviderSettings | None = None):
        self.settings = settings or ProviderSettings()

    def _url(self, path: str) -> str:
        base_url = self.settings.ollama_base_url.rstrip("/")
        parsed = urlsplit(base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ProviderError("KORA_OLLAMA_BASE_URL must be a valid HTTP or HTTPS URL.")
        return f"{base_url}{path}"

    def _request(self, path: str, payload: dict | None = None, timeout: float = 5) -> dict:
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = Request(
            self._url(path),
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST" if data is not None else "GET",
        )
        try:
            with urlopen(request, timeout=timeout) as response:
                result = json.loads(response.read())
        except HTTPError as error:
            if error.code == 404 and path == "/api/chat":
                try:
                    detail = json.loads(error.read()).get("error", "")
                except (json.JSONDecodeError, UnicodeDecodeError):
                    detail = ""
                if isinstance(detail, str) and "model" in detail.lower() and "not found" in detail.lower():
                    model = self.settings.ollama_model
                    raise ProviderUnavailable(
                        f"Ollama model '{model}' is not installed. Run: ollama pull {model}"
                    ) from error
            raise ProviderError(f"Ollama returned HTTP {error.code}.") from error
        except (URLError, TimeoutError) as error:
            raise ProviderUnavailable(
                "Cannot reach Ollama. Start Ollama and make sure the configured model is installed."
            ) from error
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise ProviderError("Ollama returned an invalid response.") from error
        if not isinstance(result, dict):
            raise ProviderError("Ollama returned an invalid response.")
        return result

    def status(self) -> dict:
        if self.settings.provider.lower() != "ollama":
            raise ProviderError(f"Unsupported KORA_PROVIDER: {self.settings.provider}")
        try:
            result = self._request("/api/tags")
        except ProviderUnavailable as error:
            return {
                "id": "ollama",
                "name": "Ollama (local)",
                "type": "local",
                "available": False,
                "is_real_ai": True,
                "model": self.settings.ollama_model,
                "detail": str(error),
            }

        models = result.get("models", [])
        if not isinstance(models, list):
            raise ProviderError("Ollama returned an invalid model list.")
        model_names = {
            entry.get("name") or entry.get("model")
            for entry in models
            if isinstance(entry, dict)
        }
        configured_model = self.settings.ollama_model
        available = configured_model in model_names or (
            ":" not in configured_model and f"{configured_model}:latest" in model_names
        )
        return {
            "id": "ollama",
            "name": "Ollama (local)",
            "type": "local",
            "available": available,
            "is_real_ai": True,
            "model": configured_model,
            "detail": (
                "Ready"
                if available
                else f"Install the model with: ollama pull {configured_model}"
            ),
        }

    def generate_reply(self, messages: list[dict[str, str]]) -> str:
        if self.settings.provider.lower() != "ollama":
            raise ProviderError(f"Unsupported KORA_PROVIDER: {self.settings.provider}")
        result = self._request(
            "/api/chat",
            {
                "model": self.settings.ollama_model,
                "stream": False,
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "You are KORA, a helpful personal AI assistant. Be clear and honest "
                            "about your limitations. Do not claim access to files, devices, "
                            "accounts, or the internet unless a tool explicitly provides it."
                        ),
                    },
                    *messages,
                ],
            },
            timeout=self.settings.ollama_timeout_seconds,
        )
        message = result.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise ProviderError("Ollama did not return an assistant response.")
        return content.strip()


provider = OllamaProvider()
