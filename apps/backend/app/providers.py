import json
from abc import ABC, abstractmethod
from collections.abc import Iterator
from pathlib import Path
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from pydantic import Field, SecretStr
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
    openai_api_key: SecretStr | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"
    openai_timeout_seconds: float = 120
    chat_history_limit: int = Field(default=20, ge=1, le=200)

    model_config = SettingsConfigDict(
        env_prefix="KORA_",
        env_file=str(Path(__file__).resolve().parents[1] / ".env"),
        extra="ignore",
    )


class ChatProvider(Protocol):
    provider_id: str
    model: str

    def status(self) -> dict[str, object]: ...

    def stream_reply(self, messages: list[dict[str, str]]) -> Iterator[str]: ...

    def generate_reply(self, messages: list[dict[str, str]]) -> str: ...


class BaseChatProvider(ABC):
    provider_id: str
    model: str
    base_url: str
    timeout: float
    headers: dict[str, str]

    def _url(self, path: str) -> str:
        base_url = self.base_url.rstrip("/")
        parsed = urlsplit(base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ProviderError("Provider base URL must be a valid HTTP or HTTPS URL.")
        if self.provider_id == "openai" and parsed.scheme != "https" and parsed.hostname not in {
            "localhost",
            "127.0.0.1",
            "::1",
        }:
            raise ProviderError("Cloud provider base URLs must use HTTPS.")
        return f"{base_url}{path}"

    def _open(self, path: str, payload: dict[str, object] | None = None):
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = Request(
            self._url(path),
            data=data,
            headers=self.headers,
            method="POST" if data is not None else "GET",
        )
        try:
            return urlopen(request, timeout=self.timeout if data is not None else 5)
        except HTTPError as error:
            detail = ""
            try:
                body = json.loads(error.read())
                detail = body.get("error", "")
                if isinstance(detail, dict):
                    detail = detail.get("message", "")
            except (json.JSONDecodeError, UnicodeDecodeError):
                pass

            if (
                self.provider_id == "ollama"
                and error.code == 404
                and isinstance(detail, str)
                and "model" in detail.lower()
                and "not found" in detail.lower()
            ):
                raise ProviderUnavailable(
                    f"Ollama model '{self.model}' is not installed. Run: ollama pull {self.model}"
                ) from error
            if error.code == 401:
                raise ProviderUnavailable(
                    f"{self.provider_id} rejected its API key. Check the backend KORA provider settings."
                ) from error
            if error.code == 429:
                raise ProviderUnavailable(
                    f"{self.provider_id} rate limit or quota reached. Try again later or check your plan."
                ) from error
            if detail:
                raise ProviderError(f"{self.provider_id} error: {detail}") from error
            raise ProviderError(f"{self.provider_id} returned HTTP {error.code}.") from error
        except (URLError, TimeoutError) as error:
            raise ProviderUnavailable(
                f"Cannot reach {self.provider_id}. Check that the provider is running and configured."
            ) from error

    @abstractmethod
    def stream_reply(self, messages: list[dict[str, str]]) -> Iterator[str]:
        raise NotImplementedError

    def generate_reply(self, messages: list[dict[str, str]]) -> str:
        response = "".join(self.stream_reply(messages)).strip()
        if not response:
            raise ProviderError(f"{self.provider_id} returned an empty assistant response.")
        return response


SYSTEM_MESSAGE = (
    "You are KORA, a helpful personal AI assistant. Be clear and honest about your limitations. "
    "Do not claim access to files, devices, accounts, or the internet unless a tool explicitly "
    "provides it."
)


class OllamaProvider(BaseChatProvider):
    provider_id = "ollama"

    def __init__(self, settings: ProviderSettings | None = None):
        self.settings = settings or ProviderSettings()
        self.model = self.settings.ollama_model
        self.base_url = self.settings.ollama_base_url
        self.timeout = self.settings.ollama_timeout_seconds
        self.headers = {"Content-Type": "application/json"}

    def status(self) -> dict[str, object]:
        try:
            with self._open("/api/tags") as response:
                result = json.loads(response.read())
        except ProviderUnavailable as error:
            return {
                "id": self.provider_id,
                "name": "Ollama (local)",
                "type": "local",
                "available": False,
                "is_real_ai": True,
                "model": self.model,
                "detail": str(error),
            }
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise ProviderError("Ollama returned an invalid model list.") from error

        models = result.get("models", []) if isinstance(result, dict) else None
        if not isinstance(models, list):
            raise ProviderError("Ollama returned an invalid model list.")
        model_names = {
            entry.get("name") or entry.get("model")
            for entry in models
            if isinstance(entry, dict)
        }
        available = self.model in model_names or (
            ":" not in self.model and f"{self.model}:latest" in model_names
        )
        return {
            "id": self.provider_id,
            "name": "Ollama (local)",
            "type": "local",
            "available": available,
            "is_real_ai": True,
            "model": self.model,
            "detail": "Ready" if available else f"Install the model with: ollama pull {self.model}",
        }

    def stream_reply(self, messages: list[dict[str, str]]) -> Iterator[str]:
        payload: dict[str, object] = {
            "model": self.model,
            "stream": True,
            "messages": [{"role": "system", "content": SYSTEM_MESSAGE}, *messages],
        }
        try:
            with self._open("/api/chat", payload) as response:
                for line in response:
                    if not line.strip():
                        continue
                    try:
                        chunk = json.loads(line)
                    except (json.JSONDecodeError, UnicodeDecodeError) as error:
                        raise ProviderError("Ollama returned an invalid stream chunk.") from error
                    if isinstance(chunk, dict) and isinstance(chunk.get("error"), str):
                        detail = chunk["error"]
                        if "model" in detail.lower() and "not found" in detail.lower():
                            raise ProviderUnavailable(
                                f"Ollama model '{self.model}' is not installed. "
                                f"Run: ollama pull {self.model}"
                            )
                        raise ProviderError(f"Ollama error: {detail}")
                    message = chunk.get("message") if isinstance(chunk, dict) else None
                    content = message.get("content") if isinstance(message, dict) else None
                    if isinstance(content, str) and content:
                        yield content
        except (URLError, TimeoutError, ConnectionError) as error:
            raise ProviderUnavailable(
                "Cannot reach Ollama. Start Ollama and make sure the configured model is installed."
            ) from error


class OpenAIProvider(BaseChatProvider):
    provider_id = "openai"

    def __init__(self, settings: ProviderSettings | None = None):
        self.settings = settings or ProviderSettings()
        self.model = self.settings.openai_model
        self.base_url = self.settings.openai_base_url
        self.timeout = self.settings.openai_timeout_seconds
        api_key = self.settings.openai_api_key
        self.headers = {"Content-Type": "application/json"}
        if api_key:
            self.headers["Authorization"] = f"Bearer {api_key.get_secret_value()}"

    def status(self) -> dict[str, object]:
        if not self.settings.openai_api_key:
            return {
                "id": self.provider_id,
                "name": "OpenAI",
                "type": "cloud",
                "available": False,
                "is_real_ai": True,
                "model": self.model,
                "detail": "Set KORA_OPENAI_API_KEY in apps/backend/.env to enable the cloud provider.",
            }
        try:
            with self._open("/models") as response:
                result = json.loads(response.read())
        except ProviderUnavailable as error:
            return {
                "id": self.provider_id,
                "name": "OpenAI",
                "type": "cloud",
                "available": False,
                "is_real_ai": True,
                "model": self.model,
                "detail": str(error),
            }
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise ProviderError("OpenAI returned an invalid model list.") from error

        models = result.get("data", []) if isinstance(result, dict) else None
        if not isinstance(models, list):
            raise ProviderError("OpenAI returned an invalid model list.")
        available = any(isinstance(item, dict) and item.get("id") == self.model for item in models)
        return {
            "id": self.provider_id,
            "name": "OpenAI",
            "type": "cloud",
            "available": available,
            "is_real_ai": True,
            "model": self.model,
            "detail": "Ready" if available else f"Model '{self.model}' is not available for this API key.",
        }

    def stream_reply(self, messages: list[dict[str, str]]) -> Iterator[str]:
        if not self.settings.openai_api_key:
            raise ProviderUnavailable(
                "OpenAI is not configured. Set KORA_OPENAI_API_KEY in apps/backend/.env."
            )
        payload: dict[str, object] = {
            "model": self.model,
            "stream": True,
            "messages": [{"role": "system", "content": SYSTEM_MESSAGE}, *messages],
        }
        try:
            with self._open("/chat/completions", payload) as response:
                for raw_line in response:
                    try:
                        line = raw_line.decode("utf-8").strip()
                    except UnicodeDecodeError as error:
                        raise ProviderError("OpenAI returned an invalid stream chunk.") from error
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data)
                    except json.JSONDecodeError as error:
                        raise ProviderError("OpenAI returned an invalid stream chunk.") from error
                    choices = chunk.get("choices", []) if isinstance(chunk, dict) else []
                    if not isinstance(choices, list) or not choices:
                        continue
                    choice = choices[0]
                    delta = choice.get("delta") if isinstance(choice, dict) else None
                    content = delta.get("content") if isinstance(delta, dict) else None
                    if isinstance(content, str) and content:
                        yield content
        except (URLError, TimeoutError, ConnectionError) as error:
            raise ProviderUnavailable("The OpenAI stream was interrupted. Try again.") from error


class ProviderRouter:
    def __init__(self, settings: ProviderSettings | None = None):
        self.settings = settings or ProviderSettings()
        self._active_provider: ChatProvider | None = None
        self._active_id: str | None = None

    def get_provider(self) -> ChatProvider:
        provider_id = self.settings.provider.strip().lower()
        if provider_id == "ollama":
            if self._active_id != provider_id:
                self._active_provider = OllamaProvider(self.settings)
        elif provider_id == "openai":
            if self._active_id != provider_id:
                self._active_provider = OpenAIProvider(self.settings)
        else:
            raise ProviderError(
                f"Unsupported KORA_PROVIDER '{self.settings.provider}'. Choose 'ollama' or 'openai'."
            )
        self._active_id = provider_id
        if self._active_provider is None:
            raise ProviderError("No AI provider is configured.")
        return self._active_provider

    @property
    def provider_id(self) -> str:
        return self.get_provider().provider_id

    @property
    def model(self) -> str:
        return self.get_provider().model

    def status(self) -> dict[str, object]:
        return self.get_provider().status()

    def stream_reply(self, messages: list[dict[str, str]]) -> Iterator[str]:
        return self.get_provider().stream_reply(messages)

    def generate_reply(self, messages: list[dict[str, str]]) -> str:
        return self.get_provider().generate_reply(messages)


provider = ProviderRouter()
