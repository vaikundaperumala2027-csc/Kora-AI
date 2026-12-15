import base64
import binascii
import json
import re
from abc import ABC, abstractmethod
from collections.abc import Iterator
from pathlib import Path
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class ProviderError(Exception):
    pass


class ProviderUnavailable(ProviderError):
    pass


class ProviderSettings(BaseSettings):
    provider: str = "ollama"
    image_provider: str = "cloudflare"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.2"
    ollama_timeout_seconds: float = 120
    openai_api_key: SecretStr | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"
    openai_timeout_seconds: float = 120
    gemini_api_key: SecretStr | None = None
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    gemini_api_base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    gemini_model: str = "gemini-2.5-flash"
    gemini_image_model: str = "gemini-3.1-flash-image"
    gemini_timeout_seconds: float = 120
    cloudflare_account_id: str | None = None
    cloudflare_api_token: SecretStr | None = None
    cloudflare_image_model: str = "@cf/black-forest-labs/flux-1-schnell"
    cloudflare_timeout_seconds: float = 120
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
        if self.provider_id in {"openai", "gemini"} and parsed.scheme != "https" and parsed.hostname not in {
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
    display_name = "OpenAI"
    api_key_setting = "KORA_OPENAI_API_KEY"
    image_model = "gpt-image-1"

    def __init__(self, settings: ProviderSettings | None = None):
        self.settings = settings or ProviderSettings()
        self.model = self.settings.openai_model
        self.base_url = self.settings.openai_base_url
        self.timeout = self.settings.openai_timeout_seconds
        self.api_key = self.settings.openai_api_key
        self.headers = {"Content-Type": "application/json"}
        if self.api_key:
            self.headers["Authorization"] = f"Bearer {self.api_key.get_secret_value()}"

    def status(self) -> dict[str, object]:
        if not self.api_key:
            return {
                "id": self.provider_id,
                "name": self.display_name,
                "type": "cloud",
                "available": False,
                "is_real_ai": True,
                "model": self.model,
                "detail": f"Set {self.api_key_setting} in apps/backend/.env to enable the cloud provider.",
            }
        try:
            with self._open("/models") as response:
                result = json.loads(response.read())
        except ProviderUnavailable as error:
            return {
                "id": self.provider_id,
                "name": self.display_name,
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
            "name": self.display_name,
            "type": "cloud",
            "available": available,
            "is_real_ai": True,
            "model": self.model,
            "detail": "Ready" if available else f"Model '{self.model}' is not available for this API key.",
        }

    def generate_image(self, prompt: str) -> str:
        if not self.api_key:
            raise ProviderUnavailable(
                "Image generation requires KORA_OPENAI_API_KEY in apps/backend/.env."
            )
        payload: dict[str, object] = {
            "model": self.image_model,
            "prompt": prompt,
            "size": "1024x1024",
            "n": 1,
        }
        try:
            with self._open("/images/generations", payload) as response:
                result = json.loads(response.read())
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise ProviderError("OpenAI returned an invalid image response.") from error
        image_data = result.get("data") if isinstance(result, dict) else None
        if not isinstance(image_data, list) or not image_data or not isinstance(image_data[0], dict):
            raise ProviderError("OpenAI did not return an image.")
        image = image_data[0].get("b64_json")
        if not isinstance(image, str) or not image:
            raise ProviderError("OpenAI did not return image data.")
        return image

    def stream_reply(self, messages: list[dict[str, str]]) -> Iterator[str]:
        if not self.api_key:
            raise ProviderUnavailable(
                f"{self.display_name} is not configured. Set {self.api_key_setting} in apps/backend/.env."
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
            raise ProviderUnavailable(
                f"The {self.display_name} stream was interrupted. Try again."
            ) from error


class GeminiProvider(OpenAIProvider):
    provider_id = "gemini"
    display_name = "Google Gemini"
    api_key_setting = "KORA_GEMINI_API_KEY"

    def __init__(self, settings: ProviderSettings | None = None):
        self.settings = settings or ProviderSettings()
        self.model = self.settings.gemini_model
        self.base_url = self.settings.gemini_base_url
        self.timeout = self.settings.gemini_timeout_seconds
        self.api_key = self.settings.gemini_api_key
        self.headers = {"Content-Type": "application/json"}
        if self.api_key:
            self.headers["Authorization"] = f"Bearer {self.api_key.get_secret_value()}"
        self.api_base_url = self.settings.gemini_api_base_url

    def generate_image(self, prompt: str) -> tuple[str, str]:
        if not self.api_key:
            raise ProviderUnavailable(
                "Image generation requires KORA_GEMINI_API_KEY in apps/backend/.env."
            )
        base_url = self.api_base_url.rstrip("/")
        parsed = urlsplit(base_url)
        if parsed.scheme != "https" or not parsed.netloc:
            raise ProviderError("Gemini image API base URL must be a valid HTTPS URL.")
        request = Request(
            f"{base_url}/interactions",
            data=json.dumps(
                {
                    "model": self.settings.gemini_image_model,
                    "input": [{"type": "text", "text": prompt}],
                    "response_format": {
                        "type": "image",
                        "mime_type": "image/png",
                        "aspect_ratio": "16:9",
                        "image_size": "1K",
                    },
                }
            ).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": self.api_key.get_secret_value(),
                "Api-Revision": "2026-05-20",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                result = json.loads(response.read())
        except HTTPError as error:
            if error.code == 401:
                raise ProviderUnavailable(
                    "Gemini rejected its API key. Check KORA_GEMINI_API_KEY."
                ) from error
            if error.code == 429:
                raise ProviderUnavailable(
                    "Gemini rate limit or quota reached. Try again later or check your plan."
                ) from error
            if error.code == 403:
                try:
                    body = json.loads(error.read())
                    error_info = body.get("error", {})
                    message = error_info.get("message", "") if isinstance(error_info, dict) else ""
                    status = error_info.get("status", "") if isinstance(error_info, dict) else ""
                except (json.JSONDecodeError, UnicodeDecodeError):
                    message = ""
                    status = ""
                message = " ".join(str(message).split())
                if self.api_key:
                    message = message.replace(self.api_key.get_secret_value(), "[redacted]")
                message = message[:400]
                reason = f" ({status})" if status else ""
                detail = f"Gemini image API returned HTTP 403{reason}."
                if message:
                    detail = f"{detail} {message}"
                raise ProviderError(detail) from error
            raise ProviderError(f"Gemini image API returned HTTP {error.code}.") from error
        except (URLError, TimeoutError) as error:
            raise ProviderUnavailable("Cannot reach the Gemini image API.") from error
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise ProviderError("Gemini returned an invalid image response.") from error

        image_output = result.get("output_image") if isinstance(result, dict) else None
        if not isinstance(image_output, dict):
            output_items = result.get("output", []) if isinstance(result, dict) else []
            image_output = next(
                (
                    item
                    for item in output_items
                    if isinstance(item, dict) and item.get("type") == "image"
                ),
                None,
            )
        image = image_output.get("data") if isinstance(image_output, dict) else None
        mime_type = image_output.get("mime_type", "image/png") if isinstance(image_output, dict) else ""
        if not isinstance(image, str) or not image:
            raise ProviderError("Gemini did not return image data.")
        if mime_type not in {"image/png", "image/jpeg", "image/webp"}:
            raise ProviderError("Gemini returned an unsupported image format.")
        try:
            base64.b64decode(image, validate=True)
        except (binascii.Error, ValueError) as error:
            raise ProviderError("Gemini returned invalid image data.") from error
        return image, mime_type


class CloudflareImageProvider:
    provider_id = "cloudflare"
    model = "@cf/black-forest-labs/flux-1-schnell"

    def __init__(self, settings: ProviderSettings | None = None):
        self.settings = settings or ProviderSettings()

    def generate_image(self, prompt: str) -> tuple[str, str]:
        account_id = (self.settings.cloudflare_account_id or "").strip()
        token = self.settings.cloudflare_api_token
        if not account_id or not token or not token.get_secret_value():
            raise ProviderUnavailable(
                "Cloudflare image generation requires KORA_CLOUDFLARE_ACCOUNT_ID "
                "and KORA_CLOUDFLARE_API_TOKEN in apps/backend/.env."
            )
        if not re.fullmatch(r"[a-fA-F0-9]{32}", account_id):
            raise ProviderError("Cloudflare account ID must be a 32-character hexadecimal ID.")

        model = self.settings.cloudflare_image_model
        url = (
            "https://api.cloudflare.com/client/v4/accounts/"
            f"{account_id}/ai/run/{quote(model, safe='@/.-')}"
        )
        request = Request(
            url,
            data=json.dumps({"prompt": prompt, "steps": 4}).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {token.get_secret_value()}",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.settings.cloudflare_timeout_seconds) as response:
                result = json.loads(response.read())
        except HTTPError as error:
            message = ""
            try:
                body = json.loads(error.read())
                errors = body.get("errors", []) if isinstance(body, dict) else []
                if isinstance(errors, list) and errors and isinstance(errors[0], dict):
                    message = str(errors[0].get("message", ""))
            except (json.JSONDecodeError, UnicodeDecodeError):
                pass
            message = " ".join(message.split())
            message = message.replace(token.get_secret_value(), "[redacted]")[:300]
            if error.code in {401, 403}:
                detail = (
                    "Cloudflare rejected the token. Check it has Workers AI Read and "
                    "Workers AI Edit permissions."
                )
                if message:
                    detail = f"{detail} {message}"
                raise ProviderUnavailable(detail) from error
            if error.code == 429:
                raise ProviderUnavailable(
                    "Cloudflare Workers AI rate limit reached. Try again later."
                ) from error
            detail = f"Cloudflare Workers AI returned HTTP {error.code}."
            if message:
                detail = f"{detail} {message}"
            raise ProviderError(detail) from error
        except (URLError, TimeoutError) as error:
            raise ProviderUnavailable("Cannot reach Cloudflare Workers AI.") from error
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise ProviderError("Cloudflare returned an invalid image response.") from error

        image_result = result.get("result") if isinstance(result, dict) else None
        image = image_result.get("image") if isinstance(image_result, dict) else None
        if not isinstance(image, str) or not image:
            raise ProviderError("Cloudflare did not return image data.")
        try:
            base64.b64decode(image, validate=True)
        except (binascii.Error, ValueError) as error:
            raise ProviderError("Cloudflare returned invalid image data.") from error
        return image, "image/jpeg"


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
        elif provider_id == "gemini":
            if self._active_id != provider_id:
                self._active_provider = GeminiProvider(self.settings)
        else:
            raise ProviderError(
                f"Unsupported KORA_PROVIDER '{self.settings.provider}'. "
                "Choose 'ollama', 'openai', or 'gemini'."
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
