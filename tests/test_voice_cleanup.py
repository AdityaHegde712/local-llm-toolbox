"""Unit tests for transcript cleanup client (src.voice_cleanup)."""

from __future__ import annotations

import io
import json
import urllib.error
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from src.ollama_client import OllamaClient, OllamaConnectionError
from src.voice_cleanup import (
    DEFAULT_CLEANUP_PROMPT,
    CloudTextClient,
    VoiceCleanupError,
    clean_transcript,
)
from src.voice_engine import DEFAULT_CLEANUP_PROMPT as ENGINE_DEFAULT_CLEANUP_PROMPT


class _FakeHTTPResponse:
    """Minimal context-manager mock for urllib.request.urlopen."""

    def __init__(self, payload: bytes) -> None:
        self._payload = payload

    def read(self) -> bytes:
        return self._payload

    def __enter__(self) -> "_FakeHTTPResponse":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None


def test_default_cleanup_prompt_reexported() -> None:
    """DEFAULT_CLEANUP_PROMPT is re-exported from voice_engine."""
    assert DEFAULT_CLEANUP_PROMPT == ENGINE_DEFAULT_CLEANUP_PROMPT
    assert len(DEFAULT_CLEANUP_PROMPT) > 0


def test_cloud_text_client_prefers_cleanup_api_env_vars(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """CloudTextClient reads CLEANUP_API_* before falling back to OCR_API_*."""
    monkeypatch.setenv("CLEANUP_API_BASE_URL", "https://cleanup.example.com/v1")
    monkeypatch.setenv("CLEANUP_API_KEY", "cleanup-key")
    monkeypatch.setenv("CLEANUP_API_MODEL", "cleanup-model")
    monkeypatch.setenv("OCR_API_BASE_URL", "https://ocr.example.com/v1")
    monkeypatch.setenv("OCR_API_KEY", "ocr-key")
    monkeypatch.setenv("OCR_API_MODEL", "ocr-model")

    client = CloudTextClient(env_path=tmp_path / "missing.env")
    assert client.is_configured() is True
    assert client.base_url == "https://cleanup.example.com/v1"
    assert client.api_key == "cleanup-key"
    assert client.model == "cleanup-model"


def test_cloud_text_client_falls_back_to_ocr_api_env_vars(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """CloudTextClient falls back to OCR_API_* when CLEANUP_API_* are unset."""
    monkeypatch.delenv("CLEANUP_API_BASE_URL", raising=False)
    monkeypatch.delenv("CLEANUP_API_KEY", raising=False)
    monkeypatch.delenv("CLEANUP_API_MODEL", raising=False)
    monkeypatch.setenv("OCR_API_BASE_URL", "https://ocr.example.com")
    monkeypatch.setenv("OCR_API_KEY", "ocr-key")
    monkeypatch.setenv("OCR_API_MODEL", "gpt-4o-mini")

    client = CloudTextClient(env_path=tmp_path / "missing.env")
    assert client.is_configured() is True
    assert client.base_url == "https://ocr.example.com"
    assert client.api_key == "ocr-key"
    assert client.model == "gpt-4o-mini"


def test_cloud_text_client_falls_back_to_dotenv_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """CloudTextClient parses optional env_path when environment variables are absent."""
    for key in (
        "CLEANUP_API_BASE_URL",
        "CLEANUP_API_KEY",
        "CLEANUP_API_MODEL",
        "OCR_API_BASE_URL",
        "OCR_API_KEY",
        "OCR_API_MODEL",
    ):
        monkeypatch.delenv(key, raising=False)

    env_file = tmp_path / "test.env"
    env_file.write_text(
        'CLEANUP_API_BASE_URL="https://dotenv.example.com/v1"\n'
        "CLEANUP_API_KEY='dotenv-secret'\n"
        "OCR_API_MODEL=fallback-model\n",
        encoding="utf-8",
    )

    client = CloudTextClient(env_path=env_file)
    assert client.is_configured() is True
    assert client.base_url == "https://dotenv.example.com/v1"
    assert client.api_key == "dotenv-secret"
    assert client.model == "fallback-model"


def test_cloud_text_client_unconfigured_raises(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """CloudTextClient.generate raises VoiceCleanupError when unconfigured."""
    for key in (
        "CLEANUP_API_BASE_URL",
        "CLEANUP_API_KEY",
        "CLEANUP_API_MODEL",
        "OCR_API_BASE_URL",
        "OCR_API_KEY",
        "OCR_API_MODEL",
    ):
        monkeypatch.delenv(key, raising=False)

    client = CloudTextClient(env_path=tmp_path / "missing.env")
    assert client.is_configured() is False
    with pytest.raises(VoiceCleanupError, match="not configured"):
        client.generate("um hello world")


def test_cloud_text_client_generate_success_v1_and_non_v1() -> None:
    """CloudTextClient posts OpenAI-compatible text JSON and parses content."""
    response_body = json.dumps(
        {"choices": [{"message": {"content": "Hello, world."}}]}
    ).encode("utf-8")

    client = CloudTextClient(
        base_url="https://api.example.com",
        api_key="sk-test",
        model="gpt-4o-mini",
    )
    with patch("src.voice_cleanup.urllib.request.urlopen") as mock_urlopen:
        mock_urlopen.return_value = _FakeHTTPResponse(response_body)
        result = client.generate(prompt="um hello world", system_prompt="Clean it.")

    assert result == "Hello, world."
    req = mock_urlopen.call_args.args[0]
    assert req.full_url == "https://api.example.com/v1/chat/completions"
    assert req.get_header("Authorization") == "Bearer sk-test"
    payload = json.loads(req.data.decode("utf-8"))
    assert payload == {
        "model": "gpt-4o-mini",
        "messages": [
            {"role": "system", "content": "Clean it."},
            {"role": "user", "content": "um hello world"},
        ],
    }

    client_v1 = CloudTextClient(
        base_url="https://api.example.com/v1/",
        api_key="sk-test",
        model="gpt-4o-mini",
    )
    with patch("src.voice_cleanup.urllib.request.urlopen") as mock_urlopen:
        mock_urlopen.return_value = _FakeHTTPResponse(response_body)
        client_v1.generate(prompt="hello")
    assert mock_urlopen.call_args.args[0].full_url == "https://api.example.com/v1/chat/completions"


def test_cloud_text_client_generate_http_network_and_malformed_errors() -> None:
    """CloudTextClient wraps HTTP, URL, and malformed JSON errors in VoiceCleanupError."""
    client = CloudTextClient(
        base_url="https://api.example.com/v1",
        api_key="sk-test",
        model="gpt-4o-mini",
    )

    http_err = urllib.error.HTTPError(
        url="https://api.example.com/v1/chat/completions",
        code=401,
        msg="Unauthorized",
        hdrs=None,
        fp=io.BytesIO(b"bad key"),
    )
    with patch("src.voice_cleanup.urllib.request.urlopen", side_effect=http_err):
        with pytest.raises(VoiceCleanupError, match="401"):
            client.generate("hello")

    with patch(
        "src.voice_cleanup.urllib.request.urlopen",
        side_effect=urllib.error.URLError("dns failure"),
    ):
        with pytest.raises(VoiceCleanupError, match="dns failure"):
            client.generate("hello")

    with patch(
        "src.voice_cleanup.urllib.request.urlopen",
        return_value=_FakeHTTPResponse(b"not-json"),
    ):
        with pytest.raises(VoiceCleanupError, match="parse"):
            client.generate("hello")

    with patch(
        "src.voice_cleanup.urllib.request.urlopen",
        return_value=_FakeHTTPResponse(b'{"choices": []}'),
    ):
        with pytest.raises(VoiceCleanupError, match="choices"):
            client.generate("hello")


def test_clean_transcript_rejects_blank_text() -> None:
    """clean_transcript raises VoiceCleanupError for empty or whitespace text."""
    with pytest.raises(VoiceCleanupError, match="blank|empty"):
        clean_transcript("   \n  ")


def test_clean_transcript_ollama_prefers_non_vl_non_embed_model() -> None:
    """clean_transcript selects first non-VL/non-embed Ollama model when model is omitted."""
    mock_ollama = MagicMock(spec=OllamaClient)
    mock_ollama.list_models.return_value = [
        "qwen2.5vl:3b",
        "all-minilm:latest",
        "custom-vision:latest",
        "nomic-embed-text:latest",
        "llama3.2:latest",
    ]
    mock_ollama.generate.return_value = "Cleaned output."

    result = clean_transcript(
        text="um this is uh broken",
        provider="ollama",
        ollama_client=mock_ollama,
    )

    assert result == "Cleaned output."
    mock_ollama.generate.assert_called_once_with(
        model="llama3.2:latest",
        prompt="um this is uh broken",
        system_prompt=DEFAULT_CLEANUP_PROMPT,
    )


def test_clean_transcript_ollama_falls_back_to_dolphin3() -> None:
    """clean_transcript falls back to dolphin3:8b when no suitable model is returned."""
    mock_ollama = MagicMock(spec=OllamaClient)
    mock_ollama.list_models.return_value = ["qwen2.5vl:3b", "all-minilm:latest"]
    mock_ollama.generate.return_value = "Fallback cleaned."

    result = clean_transcript(
        text="uh test",
        provider="ollama",
        ollama_client=mock_ollama,
    )

    assert result == "Fallback cleaned."
    mock_ollama.generate.assert_called_once_with(
        model="dolphin3:8b",
        prompt="uh test",
        system_prompt=DEFAULT_CLEANUP_PROMPT,
    )


def test_clean_transcript_ollama_explicit_model_and_custom_prompt() -> None:
    """clean_transcript respects explicit model and custom system_prompt."""
    mock_ollama = MagicMock(spec=OllamaClient)
    mock_ollama.generate.return_value = "Custom cleaned."

    result = clean_transcript(
        text="raw text",
        provider="ollama",
        model="mistral:latest",
        system_prompt="Make it terse.",
        ollama_client=mock_ollama,
    )

    assert result == "Custom cleaned."
    mock_ollama.list_models.assert_not_called()
    mock_ollama.generate.assert_called_once_with(
        model="mistral:latest",
        prompt="raw text",
        system_prompt="Make it terse.",
    )


def test_clean_transcript_ollama_wraps_error() -> None:
    """clean_transcript wraps OllamaError in VoiceCleanupError."""
    mock_ollama = MagicMock(spec=OllamaClient)
    mock_ollama.generate.side_effect = OllamaConnectionError("Ollama down")

    with pytest.raises(VoiceCleanupError, match="Ollama down"):
        clean_transcript(
            text="hello",
            provider="ollama",
            model="llama3.2",
            ollama_client=mock_ollama,
        )


def test_clean_transcript_api_provider_uses_cloud_client() -> None:
    """clean_transcript routes provider='api' to cloud_client.generate."""
    mock_cloud = MagicMock(spec=CloudTextClient)
    mock_cloud.generate.return_value = "Cloud cleaned."

    result = clean_transcript(
        text="um raw transcript",
        provider="api",
        system_prompt="Fix punctuation.",
        cloud_client=mock_cloud,
    )

    assert result == "Cloud cleaned."
    mock_cloud.generate.assert_called_once_with(
        prompt="um raw transcript",
        system_prompt="Fix punctuation.",
    )
