"""Unit tests for OllamaClient."""

import io
import json
import urllib.error
from unittest.mock import MagicMock, patch

import pytest

from src.ollama_client import (
    OllamaAPIError,
    OllamaClient,
    OllamaConnectionError,
    OllamaError,
)


def _mock_http_response(status: int = 200, data: dict | str = "") -> MagicMock:
    """Create a mock HTTP response context manager."""
    if isinstance(data, dict):
        body_bytes = json.dumps(data).encode("utf-8")
    else:
        body_bytes = data.encode("utf-8")

    mock_resp = MagicMock()
    mock_resp.status = status
    mock_resp.read.return_value = body_bytes
    mock_resp.__enter__.return_value = mock_resp
    mock_resp.__exit__.return_value = None
    return mock_resp


class TestOllamaClientInitialization:
    """Tests for OllamaClient initialization and configuration."""

    def test_default_base_url(self) -> None:
        client = OllamaClient()
        assert client.base_url == "http://127.0.0.1:11434"
        assert client.timeout == 180.0
        assert client.last_error is None

    def test_custom_base_url_and_timeout(self) -> None:
        client = OllamaClient(base_url="http://localhost:11434/", timeout=15.0)
        assert client.base_url == "http://localhost:11434"
        assert client.timeout == 15.0

    def test_invalid_base_url(self) -> None:
        with pytest.raises(ValueError, match="Base URL must start with http:// or https://"):
            OllamaClient(base_url="invalid-url")


class TestListModels:
    """Tests for OllamaClient.list_models."""

    @patch("urllib.request.urlopen")
    def test_list_models_success(self, mock_urlopen: MagicMock) -> None:
        mock_data = {
            "models": [
                {"name": "llama3.2:latest", "size": 2000000},
                {"name": "mistral:latest", "size": 4000000},
            ]
        }
        mock_urlopen.return_value = _mock_http_response(200, mock_data)

        client = OllamaClient()
        models = client.list_models()

        assert models == ["llama3.2:latest", "mistral:latest"]
        assert client.last_error is None
        mock_urlopen.assert_called_once()
        req = mock_urlopen.call_args[0][0]
        assert req.get_full_url() == "http://127.0.0.1:11434/api/tags"
        assert req.get_method() == "GET"

    @patch("urllib.request.urlopen")
    def test_list_models_empty_list_returned_when_no_models(self, mock_urlopen: MagicMock) -> None:
        mock_urlopen.return_value = _mock_http_response(200, {"models": []})

        client = OllamaClient()
        models = client.list_models()

        assert models == []
        assert client.last_error is None

    @patch("urllib.request.urlopen")
    def test_list_models_graceful_fallback_on_connection_refused(
        self, mock_urlopen: MagicMock
    ) -> None:
        mock_urlopen.side_effect = urllib.error.URLError("[Errno 111] Connection refused")

        client = OllamaClient()
        models = client.list_models()

        assert models == []
        assert client.last_error is not None
        assert "Connection refused" in client.last_error

    @patch("urllib.request.urlopen")
    def test_list_models_graceful_fallback_on_timeout(self, mock_urlopen: MagicMock) -> None:
        mock_urlopen.side_effect = TimeoutError("Request timed out")

        client = OllamaClient()
        models = client.list_models()

        assert models == []
        assert client.last_error is not None
        assert "timed out" in client.last_error.lower()

    @patch("urllib.request.urlopen")
    def test_list_models_graceful_fallback_on_http_error(
        self, mock_urlopen: MagicMock
    ) -> None:
        err = urllib.error.HTTPError(
            url="http://127.0.0.1:11434/api/tags",
            code=500,
            msg="Internal Server Error",
            hdrs={},
            fp=io.BytesIO(b"Internal Server Error"),
        )
        mock_urlopen.side_effect = err

        client = OllamaClient()
        models = client.list_models()

        assert models == []
        assert client.last_error is not None
        assert "500" in client.last_error

    @patch("urllib.request.urlopen")
    def test_list_models_graceful_fallback_on_invalid_json(
        self, mock_urlopen: MagicMock
    ) -> None:
        mock_urlopen.return_value = _mock_http_response(200, "not-json-content")

        client = OllamaClient()
        models = client.list_models()

        assert models == []
        assert client.last_error is not None
        assert "JSON" in client.last_error or "decode" in client.last_error.lower()


class TestGenerate:
    """Tests for OllamaClient.generate."""

    @patch("urllib.request.urlopen")
    def test_generate_success_with_system_prompt(self, mock_urlopen: MagicMock) -> None:
        mock_data = {
            "model": "llama3.2:latest",
            "response": "Artificial Intelligence is a field of computer science.",
            "done": True,
        }
        mock_urlopen.return_value = _mock_http_response(200, mock_data)

        client = OllamaClient()
        result = client.generate(
            model="llama3.2:latest",
            prompt="What is AI?",
            system_prompt="You are a concise expert.",
        )

        assert result == "Artificial Intelligence is a field of computer science."
        mock_urlopen.assert_called_once()
        req = mock_urlopen.call_args[0][0]
        assert req.get_full_url() == "http://127.0.0.1:11434/api/generate"
        assert req.get_method() == "POST"
        assert req.headers["Content-type"] == "application/json"

        sent_body = json.loads(req.data.decode("utf-8"))
        assert sent_body == {
            "model": "llama3.2:latest",
            "prompt": "What is AI?",
            "system": "You are a concise expert.",
            "stream": False,
        }

    @patch("urllib.request.urlopen")
    def test_generate_default_empty_system_prompt(self, mock_urlopen: MagicMock) -> None:
        mock_data = {"response": "Generated output"}
        mock_urlopen.return_value = _mock_http_response(200, mock_data)

        client = OllamaClient()
        result = client.generate(model="llama3.2:latest", prompt="Hello")

        assert result == "Generated output"
        req = mock_urlopen.call_args[0][0]
        sent_body = json.loads(req.data.decode("utf-8"))
        assert sent_body["system"] == ""
        assert sent_body["stream"] is False
        assert "images" not in sent_body

    @patch("urllib.request.urlopen")
    def test_generate_with_images_includes_images_in_payload(
        self, mock_urlopen: MagicMock
    ) -> None:
        mock_data = {"response": "# Extracted Text"}
        mock_urlopen.return_value = _mock_http_response(200, mock_data)

        client = OllamaClient()
        result = client.generate(
            model="qwen2.5vl:latest",
            prompt="Extract markdown",
            images=["base64data"],
        )

        assert result == "# Extracted Text"
        req = mock_urlopen.call_args[0][0]
        sent_body = json.loads(req.data.decode("utf-8"))
        assert sent_body["images"] == ["base64data"]

    @patch("urllib.request.urlopen")
    def test_generate_with_empty_images_omits_images_key(
        self, mock_urlopen: MagicMock
    ) -> None:
        mock_data = {"response": "Text output"}
        mock_urlopen.return_value = _mock_http_response(200, mock_data)

        client = OllamaClient()
        result = client.generate(
            model="llama3.2:latest",
            prompt="Hello",
            images=[],
        )

        assert result == "Text output"
        req = mock_urlopen.call_args[0][0]
        sent_body = json.loads(req.data.decode("utf-8"))
        assert "images" not in sent_body

    def test_generate_empty_model_raises_value_error(self) -> None:
        client = OllamaClient()
        with pytest.raises(ValueError, match="Model name cannot be empty"):
            client.generate(model="", prompt="Hello")

    @patch("urllib.request.urlopen")
    def test_generate_connection_error_raises_ollama_connection_error(
        self, mock_urlopen: MagicMock
    ) -> None:
        mock_urlopen.side_effect = urllib.error.URLError("[Errno 111] Connection refused")

        client = OllamaClient()
        with pytest.raises(OllamaConnectionError) as exc_info:
            client.generate(model="llama3.2:latest", prompt="Hello")

        assert "Failed to connect to Ollama" in str(exc_info.value)
        assert isinstance(exc_info.value, OllamaError)

    @patch("urllib.request.urlopen")
    def test_generate_timeout_raises_ollama_connection_error(
        self, mock_urlopen: MagicMock
    ) -> None:
        mock_urlopen.side_effect = TimeoutError("Socket timed out")

        client = OllamaClient()
        with pytest.raises(OllamaConnectionError) as exc_info:
            client.generate(model="llama3.2:latest", prompt="Hello")

        assert "timed out" in str(exc_info.value).lower()

    @patch("urllib.request.urlopen")
    def test_generate_http_error_raises_ollama_api_error(
        self, mock_urlopen: MagicMock
    ) -> None:
        err = urllib.error.HTTPError(
            url="http://127.0.0.1:11434/api/generate",
            code=404,
            msg="model 'unknown' not found",
            hdrs={},
            fp=io.BytesIO(b'{"error": "model \'unknown\' not found"}'),
        )
        mock_urlopen.side_effect = err

        client = OllamaClient()
        with pytest.raises(OllamaAPIError) as exc_info:
            client.generate(model="unknown", prompt="Hello")

        assert "404" in str(exc_info.value)
        assert "not found" in str(exc_info.value).lower()
        assert exc_info.value.status_code == 404

    @patch("urllib.request.urlopen")
    def test_generate_invalid_json_raises_ollama_api_error(
        self, mock_urlopen: MagicMock
    ) -> None:
        mock_urlopen.return_value = _mock_http_response(200, "invalid-json")

        client = OllamaClient()
        with pytest.raises(OllamaAPIError) as exc_info:
            client.generate(model="llama3.2:latest", prompt="Hello")

        assert "Failed to parse Ollama response JSON" in str(exc_info.value)


class TestEmbed:
    """Tests for OllamaClient.embed."""

    @patch("urllib.request.urlopen")
    def test_embed_success(self, mock_urlopen: MagicMock) -> None:
        mock_data = {
            "model": "all-minilm",
            "embeddings": [[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]],
        }
        mock_urlopen.return_value = _mock_http_response(200, mock_data)

        client = OllamaClient()
        result = client.embed(model="all-minilm", texts=["hello", "world"])

        assert result == [[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]]
        mock_urlopen.assert_called_once()
        req = mock_urlopen.call_args[0][0]
        assert req.get_full_url() == "http://127.0.0.1:11434/api/embed"
        assert req.get_method() == "POST"
        assert req.headers["Content-type"] == "application/json"

        sent_body = json.loads(req.data.decode("utf-8"))
        assert sent_body == {
            "model": "all-minilm",
            "input": ["hello", "world"],
        }

    @patch("urllib.request.urlopen")
    def test_embed_with_keep_alive_includes_keep_alive_in_payload(
        self, mock_urlopen: MagicMock
    ) -> None:
        mock_data = {
            "model": "all-minilm",
            "embeddings": [[0.1, 0.2, 0.3]],
        }
        mock_urlopen.return_value = _mock_http_response(200, mock_data)

        client = OllamaClient()
        result = client.embed(model="all-minilm", texts=["hello"], keep_alive="30m")

        assert result == [[0.1, 0.2, 0.3]]
        req = mock_urlopen.call_args[0][0]
        sent_body = json.loads(req.data.decode("utf-8"))
        assert sent_body == {
            "model": "all-minilm",
            "input": ["hello"],
            "keep_alive": "30m",
        }

    @patch("urllib.request.urlopen")
    def test_embed_with_empty_or_none_keep_alive_omits_key(
        self, mock_urlopen: MagicMock
    ) -> None:
        mock_data = {
            "model": "all-minilm",
            "embeddings": [[0.1, 0.2, 0.3]],
        }
        mock_urlopen.return_value = _mock_http_response(200, mock_data)

        client = OllamaClient()
        client.embed(model="all-minilm", texts=["hello"], keep_alive=None)
        req_none = mock_urlopen.call_args[0][0]
        assert "keep_alive" not in json.loads(req_none.data.decode("utf-8"))

        mock_urlopen.return_value = _mock_http_response(200, mock_data)
        client.embed(model="all-minilm", texts=["hello"], keep_alive="")
        req_empty = mock_urlopen.call_args[0][0]
        assert "keep_alive" not in json.loads(req_empty.data.decode("utf-8"))

    @patch("urllib.request.urlopen")
    def test_embed_empty_texts_returns_empty_without_http_call(
        self, mock_urlopen: MagicMock
    ) -> None:
        client = OllamaClient()
        result = client.embed(model="all-minilm", texts=[])

        assert result == []
        mock_urlopen.assert_not_called()

    def test_embed_empty_model_raises_value_error(self) -> None:
        client = OllamaClient()
        with pytest.raises(ValueError, match="Model name cannot be empty"):
            client.embed(model="   ", texts=["hello"])

    @patch("urllib.request.urlopen")
    def test_embed_connection_error_raises_ollama_connection_error(
        self, mock_urlopen: MagicMock
    ) -> None:
        mock_urlopen.side_effect = urllib.error.URLError("[Errno 111] Connection refused")

        client = OllamaClient()
        with pytest.raises(OllamaConnectionError) as exc_info:
            client.embed(model="all-minilm", texts=["hello"])

        assert "Failed to connect to Ollama" in str(exc_info.value)

    @patch("urllib.request.urlopen")
    def test_embed_timeout_raises_ollama_connection_error(
        self, mock_urlopen: MagicMock
    ) -> None:
        mock_urlopen.side_effect = TimeoutError("Socket timed out")

        client = OllamaClient()
        with pytest.raises(OllamaConnectionError) as exc_info:
            client.embed(model="all-minilm", texts=["hello"])

        assert "timed out" in str(exc_info.value).lower()

    @patch("urllib.request.urlopen")
    def test_embed_http_error_raises_ollama_api_error(
        self, mock_urlopen: MagicMock
    ) -> None:
        err = urllib.error.HTTPError(
            url="http://127.0.0.1:11434/api/embed",
            code=404,
            msg="model not found",
            hdrs={},
            fp=io.BytesIO(b'{"error": "model \'all-minilm\' not found"}'),
        )
        mock_urlopen.side_effect = err

        client = OllamaClient()
        with pytest.raises(OllamaAPIError) as exc_info:
            client.embed(model="all-minilm", texts=["hello"])

        assert exc_info.value.status_code == 404
        assert "404" in str(exc_info.value)

    @patch("urllib.request.urlopen")
    def test_embed_invalid_json_raises_ollama_api_error(
        self, mock_urlopen: MagicMock
    ) -> None:
        mock_urlopen.return_value = _mock_http_response(200, "not-valid-json")

        client = OllamaClient()
        with pytest.raises(OllamaAPIError, match="Failed to parse Ollama response JSON"):
            client.embed(model="all-minilm", texts=["hello"])

    @patch("urllib.request.urlopen")
    def test_embed_malformed_embeddings_raises_ollama_api_error(
        self, mock_urlopen: MagicMock
    ) -> None:
        mock_urlopen.return_value = _mock_http_response(200, {"embeddings": "invalid"})

        client = OllamaClient()
        with pytest.raises(OllamaAPIError, match="embeddings"):
            client.embed(model="all-minilm", texts=["hello"])


class TestLocalhostProxyBypass:
    """Tests for bypassing system HTTP proxies on localhost Ollama requests."""

    @patch("urllib.request.build_opener")
    @patch("urllib.request.ProxyHandler")
    @patch("urllib.request.getproxies", return_value={"http": "http://127.0.0.1:59541"})
    def test_local_client_bypasses_proxy_in_list_models_and_post_json(
        self,
        mock_getproxies: MagicMock,
        mock_proxy_handler: MagicMock,
        mock_build_opener: MagicMock,
    ) -> None:
        mock_opener = MagicMock()
        mock_opener.open.side_effect = [
            _mock_http_response(200, {"models": [{"name": "llama3.2:latest"}]}),
            _mock_http_response(200, {"response": "ok"}),
        ]
        mock_build_opener.return_value = mock_opener

        client = OllamaClient(base_url="http://127.0.0.1:11434", timeout=30.0)
        models = client.list_models()
        reply = client.generate(model="llama3.2:latest", prompt="hi")

        assert models == ["llama3.2:latest"]
        assert reply == "ok"
        assert mock_getproxies.call_count == 2
        mock_proxy_handler.assert_called_with({})
        assert mock_proxy_handler.call_count == 2
        mock_build_opener.assert_called_with(mock_proxy_handler.return_value)
        assert mock_build_opener.call_count == 2
        assert mock_opener.open.call_count == 2
        for call in mock_opener.open.call_args_list:
            assert call.kwargs["timeout"] == 30.0

