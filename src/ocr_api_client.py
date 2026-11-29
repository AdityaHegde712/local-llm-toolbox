"""External OpenAI-compatible Vision/OCR API client using stdlib urllib."""

from __future__ import annotations

import json
import logging
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class OCRApiError(Exception):
    """Raised when the external OCR API is misconfigured or returns an error."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


def _parse_dotenv(env_path: Path) -> dict[str, str]:
    """Parse key=value pairs from a .env file without modifying os.environ."""
    if not env_path.is_file():
        return {}

    parsed: dict[str, str] = {}
    try:
        content = env_path.read_text(encoding="utf-8")
    except OSError as exc:
        logger.warning("Failed to read dotenv file %s: %s", env_path, exc)
        return {}

    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        clean_key = key.strip()
        clean_value = value.strip()
        if (
            len(clean_value) >= 2
            and clean_value[0] == clean_value[-1]
            and clean_value[0] in ('"', "'")
        ):
            clean_value = clean_value[1:-1]
        if clean_key:
            parsed[clean_key] = clean_value

    return parsed


class OCRApiClient:
    """Client for OpenAI-compatible Vision/OCR chat completions endpoints."""

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        timeout: float = 120.0,
        env_path: str | Path | None = None,
    ) -> None:
        """Initialize OCRApiClient from args, environment variables, or .env fallback.

        Args:
            base_url: OpenAI-compatible base URL (e.g. https://api.openai.com/v1).
            api_key: Bearer API key.
            model: Vision-capable model identifier (e.g. gpt-4o-mini).
            timeout: HTTP request timeout in seconds.
            env_path: Optional path to a .env file; defaults to '.env' in CWD.
        """
        dotenv_path = Path(env_path) if env_path is not None else Path(".env")
        dotenv_values: dict[str, str] | None = None

        def _resolve(explicit: str | None, env_key: str) -> str:
            nonlocal dotenv_values
            if explicit is not None:
                return explicit.strip()
            env_val = os.environ.get(env_key, "").strip()
            if env_val:
                return env_val
            if dotenv_values is None:
                dotenv_values = _parse_dotenv(dotenv_path)
            return dotenv_values.get(env_key, "").strip()

        self.base_url = _resolve(base_url, "OCR_API_BASE_URL").rstrip("/")
        self.api_key = _resolve(api_key, "OCR_API_KEY")
        self.model = _resolve(model, "OCR_API_MODEL")
        self.timeout = timeout

    def is_configured(self) -> bool:
        """Return True if base_url, api_key, and model are all non-empty."""
        return bool(self.base_url and self.api_key and self.model)

    def _completions_url(self) -> str:
        """Build the OpenAI-compatible chat completions endpoint URL."""
        if self.base_url.endswith("/v1"):
            return f"{self.base_url}/chat/completions"
        return f"{self.base_url}/v1/chat/completions"

    def extract_markdown(
        self,
        image_base64: str,
        system_prompt: str = "",
        user_prompt: str = "",
    ) -> str:
        """Send an image to the configured Vision API and return Markdown text.

        Args:
            image_base64: Base64-encoded image string (raw or data URI).
            system_prompt: Optional system prompt guiding OCR formatting.
            user_prompt: Optional user instruction text.

        Returns:
            Extracted Markdown text from choices[0].message.content.

        Raises:
            OCRApiError: If client is unconfigured, HTTP/network fails, or JSON is invalid.
            ValueError: If image_base64 is empty or whitespace.
        """
        if not self.is_configured():
            raise OCRApiError(
                "External OCR API is not configured. Copy .env.example to .env and set "
                "OCR_API_BASE_URL, OCR_API_KEY, and OCR_API_MODEL."
            )

        clean_image = image_base64.strip()
        if not clean_image:
            raise ValueError("image_base64 must be a non-empty base64 string.")

        image_url = (
            clean_image
            if clean_image.startswith("data:image/")
            else f"data:image/png;base64,{clean_image}"
        )

        messages: list[dict[str, Any]] = []
        if system_prompt.strip():
            messages.append({"role": "system", "content": system_prompt.strip()})

        prompt_text = (
            user_prompt.strip()
            if user_prompt.strip()
            else "Extract all text and structure from this image as clean Markdown."
        )
        messages.append(
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt_text},
                    {"type": "image_url", "image_url": {"url": image_url}},
                ],
            }
        )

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
            msg = f"OCR API HTTP error {err.code}: {error_body or err.reason}"
            logger.error(msg)
            raise OCRApiError(msg, status_code=err.code) from err
        except urllib.error.URLError as err:
            msg = f"Failed to connect to OCR API at {self.base_url}: {err.reason}"
            logger.error(msg)
            raise OCRApiError(msg) from err
        except TimeoutError as err:
            msg = f"Request to OCR API at {self.base_url} timed out: {err}"
            logger.error(msg)
            raise OCRApiError(msg) from err
        except Exception as err:
            msg = f"Unexpected error communicating with OCR API: {err}"
            logger.error(msg)
            raise OCRApiError(msg) from err

        try:
            response_json: dict[str, Any] = json.loads(raw_bytes.decode("utf-8"))
        except json.JSONDecodeError as err:
            msg = f"Failed to parse OCR API response JSON: {err}"
            logger.error(msg)
            raise OCRApiError(msg) from err

        choices = response_json.get("choices")
        if not isinstance(choices, list) or not choices:
            raise OCRApiError("OCR API response missing non-empty 'choices' list.")

        message = choices[0].get("message") if isinstance(choices[0], dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str):
            raise OCRApiError("OCR API response missing 'choices[0].message.content' string.")

        return content
