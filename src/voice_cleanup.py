"""Transcript cleanup client supporting local Ollama and OpenAI-compatible Cloud APIs."""

from __future__ import annotations

import json
import logging
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Optional

from src.ocr_api_client import _parse_dotenv
from src.ollama_client import OllamaClient, OllamaError
from src.voice_engine import DEFAULT_CLEANUP_PROMPT

logger = logging.getLogger(__name__)

_DEFAULT_OLLAMA_CLEANUP_MODEL = "dolphin3:8b"
_EXCLUDED_MODEL_SUBSTRINGS = ("vl", "vision", "minilm", "embed")

__all__ = [
    "DEFAULT_CLEANUP_PROMPT",
    "CloudTextClient",
    "VoiceCleanupError",
    "clean_transcript",
]


class VoiceCleanupError(Exception):
    """Raised when transcript cleanup configuration or execution fails."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class CloudTextClient:
    """OpenAI-compatible text chat completions client using stdlib urllib."""

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        timeout: float = 120.0,
        env_path: str | Path | None = None,
    ) -> None:
        """Initialize CloudTextClient from args, environment variables, or .env fallback.

        Checks CLEANUP_API_* keys first and falls back to OCR_API_* keys when unset.
        """
        dotenv_path = Path(env_path) if env_path is not None else Path(".env")
        dotenv_values: dict[str, str] | None = None

        def _get_dotenv() -> dict[str, str]:
            nonlocal dotenv_values
            if dotenv_values is None:
                dotenv_values = _parse_dotenv(dotenv_path)
            return dotenv_values

        def _resolve(explicit: str | None, primary_key: str, fallback_key: str) -> str:
            if explicit is not None:
                return explicit.strip()
            for key in (primary_key, fallback_key):
                env_val = os.environ.get(key, "").strip()
                if env_val:
                    return env_val
            loaded = _get_dotenv()
            for key in (primary_key, fallback_key):
                file_val = loaded.get(key, "").strip()
                if file_val:
                    return file_val
            return ""

        self.base_url = _resolve(base_url, "CLEANUP_API_BASE_URL", "OCR_API_BASE_URL").rstrip("/")
        self.api_key = _resolve(api_key, "CLEANUP_API_KEY", "OCR_API_KEY")
        self.model = _resolve(model, "CLEANUP_API_MODEL", "OCR_API_MODEL")
        self.timeout = timeout

    def is_configured(self) -> bool:
        """Return True if base_url, api_key, and model are all non-empty."""
        return bool(self.base_url and self.api_key and self.model)

    def _completions_url(self) -> str:
        """Build the OpenAI-compatible chat completions endpoint URL."""
        if self.base_url.endswith("/v1"):
            return f"{self.base_url}/chat/completions"
        return f"{self.base_url}/v1/chat/completions"

    def generate(self, prompt: str, system_prompt: str = "") -> str:
        """Send a text prompt to the configured chat completions API and return content."""
        if not self.is_configured():
            raise VoiceCleanupError(
                "Cloud cleanup API is not configured. Set CLEANUP_API_BASE_URL, "
                "CLEANUP_API_KEY, and CLEANUP_API_MODEL (or OCR_API_* fallback) in env or .env."
            )

        messages: list[dict[str, str]] = []
        if system_prompt.strip():
            messages.append({"role": "system", "content": system_prompt.strip()})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": self.model,
            "messages": messages,
        }
        encoded_data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            self._completions_url(),
            data=encoded_data,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw_bytes = resp.read()
        except urllib.error.HTTPError as err:
            error_body = ""
            try:
                error_body = err.read().decode("utf-8")
            except Exception:
                pass
            msg = f"Cleanup API HTTP error {err.code}: {error_body or err.reason}"
            logger.error(msg)
            raise VoiceCleanupError(msg, status_code=err.code) from err
        except urllib.error.URLError as err:
            msg = f"Failed to connect to cleanup API at {self.base_url}: {err.reason}"
            logger.error(msg)
            raise VoiceCleanupError(msg) from err
        except TimeoutError as err:
            msg = f"Request to cleanup API at {self.base_url} timed out: {err}"
            logger.error(msg)
            raise VoiceCleanupError(msg) from err
        except Exception as err:
            msg = f"Unexpected error communicating with cleanup API: {err}"
            logger.error(msg)
            raise VoiceCleanupError(msg) from err

        try:
            response_json: dict[str, Any] = json.loads(raw_bytes.decode("utf-8"))
        except json.JSONDecodeError as err:
            msg = f"Failed to parse cleanup API response JSON: {err}"
            logger.error(msg)
            raise VoiceCleanupError(msg) from err

        choices = response_json.get("choices")
        if not isinstance(choices, list) or not choices:
            raise VoiceCleanupError("Cleanup API response missing non-empty 'choices' list.")

        message = choices[0].get("message") if isinstance(choices[0], dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str):
            raise VoiceCleanupError("Cleanup API response missing 'choices[0].message.content' string.")

        return content


def _select_ollama_text_model(ollama_client: OllamaClient) -> str:
    """Pick the first non-vision, non-embedding Ollama model or fall back to dolphin3:8b."""
    models = ollama_client.list_models()
    for candidate in models:
        lower = candidate.lower()
        if any(token in lower for token in _EXCLUDED_MODEL_SUBSTRINGS):
            continue
        return candidate
    return _DEFAULT_OLLAMA_CLEANUP_MODEL


def clean_transcript(
    text: str,
    provider: str = "ollama",
    model: str = "",
    system_prompt: str = "",
    ollama_client: Optional[OllamaClient] = None,
    cloud_client: Optional[CloudTextClient] = None,
) -> str:
    """Clean up a raw dictated transcript using local Ollama or an OpenAI-compatible API."""
    if not text or not text.strip():
        raise VoiceCleanupError("Transcript text cannot be blank.")

    effective_prompt = system_prompt.strip() if system_prompt.strip() else DEFAULT_CLEANUP_PROMPT
    normalized_provider = (provider or "ollama").strip().lower()

    if normalized_provider == "api":
        active_cloud = cloud_client if cloud_client is not None else CloudTextClient()
        return active_cloud.generate(prompt=text, system_prompt=effective_prompt)

    active_ollama = ollama_client if ollama_client is not None else OllamaClient()
    selected_model = model.strip() if model.strip() else _select_ollama_text_model(active_ollama)
    try:
        return active_ollama.generate(
            model=selected_model,
            prompt=text,
            system_prompt=effective_prompt,
        )
    except OllamaError as exc:
        raise VoiceCleanupError(str(exc)) from exc
