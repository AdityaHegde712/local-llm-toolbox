"""Ollama HTTP client implementation using Python standard library urllib.

Provides lightweight, synchronous interaction with a local Ollama daemon
for listing models and generating responses.
"""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

logger = logging.getLogger(__name__)


class OllamaError(Exception):
    """Base exception for all Ollama client errors."""


class OllamaConnectionError(OllamaError):
    """Raised when network connection to Ollama fails (e.g. server offline or timed out)."""


class OllamaAPIError(OllamaError):
    """Raised when Ollama returns an HTTP error code or malformed response."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class OllamaClient:
    """Client for interfacing with a local Ollama instance via HTTP.

    Attributes:
        base_url: Base HTTP URL of the Ollama server (e.g. 'http://127.0.0.1:11434').
        timeout: Network timeout in seconds for HTTP requests.
        last_error: Diagnostic error message from the most recent failed operation.
    """

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:11434",
        timeout: float = 180.0,
    ) -> None:
        """Initializes the Ollama client.

        Args:
            base_url: The base URL of the Ollama daemon. Must include http:// or https://.
            timeout: Network request timeout in seconds. Defaults to 180.0.

        Raises:
            ValueError: If base_url does not start with http:// or https://.
        """
        if not (base_url.startswith("http://") or base_url.startswith("https://")):
            raise ValueError("Base URL must start with http:// or https://")

        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.last_error: str | None = None

    def _is_local_url(self) -> bool:
        """Returns True if base_url targets a loopback/localhost address."""
        hostname = urllib.parse.urlparse(self.base_url).hostname
        return hostname in {"127.0.0.1", "localhost", "::1"}

    def _open_request(self, req: urllib.request.Request) -> Any:
        """Opens an HTTP request, bypassing system proxies for localhost targets."""
        if (
            self._is_local_url()
            and urllib.request.getproxies()
            and getattr(urllib.request.urlopen, "__module__", "") == "urllib.request"
        ):
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            return opener.open(req, timeout=self.timeout)
        return urllib.request.urlopen(req, timeout=self.timeout)

    def list_models(self) -> list[str]:
        """Queries Ollama for currently available/downloaded models.

        Makes a GET request to /api/tags. On connection failure or server error,
        gracefully records diagnostics in `self.last_error` and returns an empty list.

        Returns:
            List of model name strings (e.g., ['llama3.2:latest']), or an empty list if offline.
        """
        self.last_error = None
        url = f"{self.base_url}/api/tags"
        req = urllib.request.Request(url, method="GET")

        try:
            with self._open_request(req) as resp:
                raw_bytes = resp.read()
                data: dict[str, Any] = json.loads(raw_bytes.decode("utf-8"))
                models_data = data.get("models", [])
                model_names = [
                    item.get("name", "")
                    for item in models_data
                    if isinstance(item, dict) and item.get("name")
                ]
                return model_names

        except urllib.error.HTTPError as err:
            error_body = ""
            try:
                error_body = err.read().decode("utf-8")
            except Exception:
                pass
            diagnostic = f"Ollama HTTP error {err.code} ({err.reason}): {error_body}".strip()
            self.last_error = diagnostic
            logger.warning("Failed to list models from Ollama: %s", diagnostic)
            return []

        except urllib.error.URLError as err:
            diagnostic = f"Failed to connect to Ollama at {self.base_url}: {err.reason}"
            self.last_error = diagnostic
            logger.warning("%s", diagnostic)
            return []

        except TimeoutError as err:
            diagnostic = f"Connection to Ollama at {self.base_url} timed out: {err}"
            self.last_error = diagnostic
            logger.warning("%s", diagnostic)
            return []

        except json.JSONDecodeError as err:
            diagnostic = f"Failed to parse Ollama JSON response: {err}"
            self.last_error = diagnostic
            logger.warning("%s", diagnostic)
            return []

        except Exception as err:
            diagnostic = f"Unexpected error while listing Ollama models: {err}"
            self.last_error = diagnostic
            logger.warning("%s", diagnostic)
            return []

    def _post_json(self, endpoint: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Sends a JSON POST request to an Ollama endpoint and parses the JSON response.

        Args:
            endpoint: API path starting with '/' (e.g. '/api/generate').
            payload: JSON-serializable request dictionary.

        Returns:
            Parsed JSON dictionary from the response body.

        Raises:
            OllamaConnectionError: If network connection fails or times out.
            OllamaAPIError: If Ollama responds with an HTTP error code or malformed JSON.
        """
        url = f"{self.base_url}{endpoint}"
        encoded_data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=encoded_data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with self._open_request(req) as resp:
                raw_bytes = resp.read()

        except urllib.error.HTTPError as err:
            error_body = ""
            try:
                error_body = err.read().decode("utf-8")
            except Exception:
                pass
            msg = f"Ollama HTTP error {err.code}: {error_body or err.reason}"
            logger.error(msg)
            raise OllamaAPIError(msg, status_code=err.code) from err

        except urllib.error.URLError as err:
            msg = f"Failed to connect to Ollama at {self.base_url}: {err.reason}"
            logger.error(msg)
            raise OllamaConnectionError(msg) from err

        except TimeoutError as err:
            msg = f"Request to Ollama at {self.base_url} timed out: {err}"
            logger.error(msg)
            raise OllamaConnectionError(msg) from err

        except Exception as err:
            msg = f"Unexpected network error communicating with Ollama: {err}"
            logger.error(msg)
            raise OllamaConnectionError(msg) from err

        try:
            response_json: Any = json.loads(raw_bytes.decode("utf-8"))
        except json.JSONDecodeError as err:
            msg = f"Failed to parse Ollama response JSON: {err}"
            logger.error(msg)
            raise OllamaAPIError(msg) from err

        if not isinstance(response_json, dict):
            msg = "Malformed Ollama response JSON: expected an object"
            logger.error(msg)
            raise OllamaAPIError(msg)

        return response_json

    def generate(
        self,
        model: str,
        prompt: str,
        system_prompt: str = "",
        images: list[str] | None = None,
    ) -> str:
        """Sends a completion request to Ollama and returns the generated text.

        Makes a POST request to /api/generate with stream=False.

        Args:
            model: The name of the model to execute (e.g. 'llama3.2').
            prompt: User prompt / text input for the model.
            system_prompt: Optional system instruction prompt to guide model behavior.
            images: Optional list of base64-encoded images for multimodal models.

        Returns:
            The generated response string.

        Raises:
            ValueError: If model is empty.
            OllamaConnectionError: If network connection fails or times out.
            OllamaAPIError: If Ollama responds with an HTTP error code or malformed JSON.
        """
        if not model or not model.strip():
            raise ValueError("Model name cannot be empty")

        payload: dict[str, Any] = {
            "model": model,
            "prompt": prompt,
            "system": system_prompt,
            "stream": False,
        }
        if images:
            payload["images"] = images

        response_json = self._post_json("/api/generate", payload)
        return str(response_json.get("response", ""))

    def embed(
        self,
        model: str,
        texts: list[str],
        keep_alive: str | None = None,
    ) -> list[list[float]]:
        """Generates embedding vectors for a list of texts via Ollama /api/embed.

        Args:
            model: The embedding model name (e.g. 'all-minilm').
            texts: List of text strings to embed.
            keep_alive: Optional Ollama keep_alive duration (e.g. '30m').

        Returns:
            List of embedding vectors (each a list of floats). Returns [] if texts is empty.

        Raises:
            ValueError: If model is empty.
            OllamaConnectionError: If network connection fails or times out.
            OllamaAPIError: If Ollama responds with an HTTP error code or malformed response.
        """
        if not model or not model.strip():
            raise ValueError("Model name cannot be empty")

        if not texts:
            return []

        payload: dict[str, Any] = {
            "model": model,
            "input": texts,
        }
        if keep_alive:
            payload["keep_alive"] = keep_alive
        response_json = self._post_json("/api/embed", payload)
        raw_embeddings = response_json.get("embeddings")

        if not isinstance(raw_embeddings, list):
            msg = "Malformed Ollama embed response: missing or invalid 'embeddings' list"
            logger.error(msg)
            raise OllamaAPIError(msg)

        embeddings: list[list[float]] = []
        for vec in raw_embeddings:
            if not isinstance(vec, list) or not all(
                isinstance(x, (int, float)) and not isinstance(x, bool) for x in vec
            ):
                msg = "Malformed Ollama embed response: 'embeddings' must be a list of float lists"
                logger.error(msg)
                raise OllamaAPIError(msg)
            embeddings.append([float(x) for x in vec])

        return embeddings
