"""Tests for OCRApiClient in src.ocr_api_client."""

from __future__ import annotations

import io
import json
import urllib.error
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from src.ocr_api_client import OCRApiClient, OCRApiError


class _MockHTTPResponse:
    """Minimal context-manager mock for urllib.request.urlopen."""

    def __init__(self, payload: dict[str, Any] | str) -> None:
        raw = payload if isinstance(payload, str) else json.dumps(payload)
        self._bytes = raw.encode("utf-8")

    def read(self) -> bytes:
        return self._bytes

    def __enter__(self) -> _MockHTTPResponse:
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        return None


def _clear_ocr_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove OCR API environment variables for isolated tests."""
    for key in ("OCR_API_BASE_URL", "OCR_API_KEY", "OCR_API_MODEL"):
        monkeypatch.delenv(key, raising=False)


def test_is_configured_false_when_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """is_configured returns False when any required setting is missing or blank."""
    _clear_ocr_env(monkeypatch)
    missing_env = tmp_path / "nonexistent.env"

    assert OCRApiClient(env_path=missing_env).is_configured() is False
    assert (
        OCRApiClient(
            base_url="https://api.openai.com/v1",
            api_key="sk-test",
            model="",
            env_path=missing_env,
        ).is_configured()
        is False
    )
    assert (
        OCRApiClient(
            base_url="https://api.openai.com/v1",
            api_key="  ",
            model="gpt-4o-mini",
            env_path=missing_env,
        ).is_configured()
        is False
    )


def test_is_configured_from_constructor_args(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """is_configured returns True when constructor arguments are provided."""
    _clear_ocr_env(monkeypatch)
    client = OCRApiClient(
        base_url="https://api.openai.com/v1/",
        api_key="sk-test-key",
        model="gpt-4o-mini",
        env_path=tmp_path / "nonexistent.env",
    )
    assert client.is_configured() is True
    assert client.base_url == "https://api.openai.com/v1"


def test_is_configured_from_env_vars(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """OCRApiClient reads OCR_API_* values from os.environ."""
    monkeypatch.setenv("OCR_API_BASE_URL", "https://api.example.com/v1")
    monkeypatch.setenv("OCR_API_KEY", "env-key-123")
    monkeypatch.setenv("OCR_API_MODEL", "vision-model")

    client = OCRApiClient(env_path=tmp_path / "nonexistent.env")
    assert client.is_configured() is True
    assert client.base_url == "https://api.example.com/v1"
    assert client.api_key == "env-key-123"
    assert client.model == "vision-model"


def test_is_configured_from_dotenv_fallback(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """OCRApiClient falls back to parsing a .env file when keys are absent from os.environ."""
    _clear_ocr_env(monkeypatch)
    dotenv_file = tmp_path / ".env"
    dotenv_file.write_text(
        "# Comment line\n"
        "OCR_API_BASE_URL='https://dotenv.example.com/v1'\n"
        'OCR_API_KEY="dotenv-secret"\n'
        "OCR_API_MODEL=gpt-4o-mini\n",
        encoding="utf-8",
    )

    client = OCRApiClient(env_path=dotenv_file)
    assert client.is_configured() is True
    assert client.base_url == "https://dotenv.example.com/v1"
    assert client.api_key == "dotenv-secret"
    assert client.model == "gpt-4o-mini"


def test_extract_markdown_raises_when_unconfigured(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """extract_markdown raises OCRApiError with .env instructions if not configured."""
    _clear_ocr_env(monkeypatch)
    client = OCRApiClient(env_path=tmp_path / "nonexistent.env")

    with pytest.raises(OCRApiError, match=r"\.env"):
        client.extract_markdown("aGVsbG8=")


def test_extract_markdown_raises_on_empty_image(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """extract_markdown raises ValueError if image_base64 is empty or whitespace."""
    _clear_ocr_env(monkeypatch)
    client = OCRApiClient(
        base_url="https://api.openai.com/v1",
        api_key="sk-test",
        model="gpt-4o-mini",
        env_path=tmp_path / "nonexistent.env",
    )

    with pytest.raises(ValueError, match="image_base64"):
        client.extract_markdown("")
    with pytest.raises(ValueError, match="image_base64"):
        client.extract_markdown("   ")


def test_extract_markdown_success_with_v1_base_url(tmp_path: Path) -> None:
    """extract_markdown posts to {base_url}/chat/completions and returns Markdown content."""
    client = OCRApiClient(
        base_url="https://api.openai.com/v1",
        api_key="sk-secret",
        model="gpt-4o-mini",
        env_path=tmp_path / "nonexistent.env",
    )
    mock_resp = _MockHTTPResponse(
        {"choices": [{"message": {"content": "# Extracted Title\n\n- Item 1"}}]}
    )

    with patch("urllib.request.urlopen", return_value=mock_resp) as mock_urlopen:
        result = client.extract_markdown(
            image_base64="iVBORw0KGgo=",
            system_prompt="Transcribe as Markdown.",
            user_prompt="Extract table.",
        )

    assert result == "# Extracted Title\n\n- Item 1"
    req = mock_urlopen.call_args[0][0]
    assert req.full_url == "https://api.openai.com/v1/chat/completions"
    assert req.get_method() == "POST"
    assert req.get_header("Authorization") == "Bearer sk-secret"
    assert req.get_header("Content-type") == "application/json"

    sent_payload = json.loads(req.data.decode("utf-8"))
    assert sent_payload["model"] == "gpt-4o-mini"
    assert sent_payload["messages"][0] == {
        "role": "system",
        "content": "Transcribe as Markdown.",
    }
    user_msg = sent_payload["messages"][1]
    assert user_msg["role"] == "user"
    assert {"type": "text", "text": "Extract table."} in user_msg["content"]
    assert {
        "type": "image_url",
        "image_url": {"url": "data:image/png;base64,iVBORw0KGgo="},
    } in user_msg["content"]


def test_extract_markdown_appends_v1_when_missing(tmp_path: Path) -> None:
    """extract_markdown posts to {base_url}/v1/chat/completions if base_url lacks /v1."""
    client = OCRApiClient(
        base_url="https://api.openai.com",
        api_key="sk-secret",
        model="gpt-4o-mini",
        env_path=tmp_path / "nonexistent.env",
    )
    mock_resp = _MockHTTPResponse({"choices": [{"message": {"content": "Hello"}}]})

    with patch("urllib.request.urlopen", return_value=mock_resp) as mock_urlopen:
        result = client.extract_markdown("aGVsbG8=")

    assert result == "Hello"
    req = mock_urlopen.call_args[0][0]
    assert req.full_url == "https://api.openai.com/v1/chat/completions"


def test_extract_markdown_http_error(tmp_path: Path) -> None:
    """extract_markdown raises OCRApiError on HTTP errors."""
    client = OCRApiClient(
        base_url="https://api.openai.com/v1",
        api_key="sk-bad",
        model="gpt-4o-mini",
        env_path=tmp_path / "nonexistent.env",
    )
    http_err = urllib.error.HTTPError(
        url="https://api.openai.com/v1/chat/completions",
        code=401,
        msg="Unauthorized",
        hdrs=MagicMock(),
        fp=io.BytesIO(b'{"error": {"message": "Invalid API key"}}'),
    )

    with patch("urllib.request.urlopen", side_effect=http_err):
        with pytest.raises(OCRApiError, match="401") as exc_info:
            client.extract_markdown("aGVsbG8=")
        assert exc_info.value.status_code == 401


def test_extract_markdown_network_and_json_errors(tmp_path: Path) -> None:
    """extract_markdown raises OCRApiError on URLError, TimeoutError, and invalid JSON."""
    client = OCRApiClient(
        base_url="https://api.openai.com/v1",
        api_key="sk-secret",
        model="gpt-4o-mini",
        env_path=tmp_path / "nonexistent.env",
    )

    with patch(
        "urllib.request.urlopen",
        side_effect=urllib.error.URLError("Connection refused"),
    ):
        with pytest.raises(OCRApiError, match="connect"):
            client.extract_markdown("aGVsbG8=")

    with patch("urllib.request.urlopen", side_effect=TimeoutError("timed out")):
        with pytest.raises(OCRApiError, match="timed out"):
            client.extract_markdown("aGVsbG8=")

    with patch(
        "urllib.request.urlopen",
        return_value=_MockHTTPResponse("{not-valid-json"),
    ):
        with pytest.raises(OCRApiError, match="JSON"):
            client.extract_markdown("aGVsbG8=")

    with patch(
        "urllib.request.urlopen",
        return_value=_MockHTTPResponse({"choices": []}),
    ):
        with pytest.raises(OCRApiError, match="choices"):
            client.extract_markdown("aGVsbG8=")
