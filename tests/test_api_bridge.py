"""Unit tests for ApiBridge (pywebview Python-to-JavaScript API)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from src.api_bridge import ApiBridge
from src.ocr_api_client import OCRApiClient, OCRApiError
from src.ollama_client import OllamaClient, OllamaConnectionError, OllamaError
from src.script_runner import ScriptToolError
from src.task_manager import TaskManager


@pytest.fixture
def temp_tasks_file(tmp_path: Path) -> Path:
    """Fixture providing temporary path for tasks.json."""
    return tmp_path / "tasks.json"


@pytest.fixture
def task_manager(temp_tasks_file: Path) -> TaskManager:
    """Fixture providing TaskManager backed by temp file."""
    return TaskManager(storage_path=temp_tasks_file)


@pytest.fixture
def mock_ollama_client() -> MagicMock:
    """Fixture providing a mock OllamaClient."""
    client = MagicMock(spec=OllamaClient)
    client.last_error = None
    return client


@pytest.fixture
def mock_ocr_api_client() -> MagicMock:
    """Fixture providing a mock OCRApiClient."""
    return MagicMock(spec=OCRApiClient)


@pytest.fixture
def api_bridge(
    mock_ollama_client: MagicMock,
    task_manager: TaskManager,
    mock_ocr_api_client: MagicMock,
) -> ApiBridge:
    """Fixture providing ApiBridge with mocked Ollama, OCR API, and isolated TaskManager."""
    return ApiBridge(
        ollama_client=mock_ollama_client,
        task_manager=task_manager,
        ocr_api_client=mock_ocr_api_client,
    )


def test_api_bridge_initialization_defaults() -> None:
    """Verify ApiBridge initializes with default clients if none provided."""
    bridge = ApiBridge()
    assert isinstance(bridge.ollama_client, OllamaClient)
    assert isinstance(bridge.task_manager, TaskManager)


def test_get_models_success(api_bridge: ApiBridge, mock_ollama_client: MagicMock) -> None:
    """Verify get_models returns model list and first model as default."""
    mock_ollama_client.list_models.return_value = ["llama3.2:latest", "mistral:latest"]
    result = api_bridge.get_models()

    assert result["models"] == ["llama3.2:latest", "mistral:latest"]
    assert result["default"] == "llama3.2:latest"
    assert result["error"] is None


def test_get_models_empty_offline(api_bridge: ApiBridge, mock_ollama_client: MagicMock) -> None:
    """Verify get_models returns default model and diagnostic error when offline."""
    mock_ollama_client.list_models.return_value = []
    mock_ollama_client.last_error = "Connection refused to Ollama"

    result = api_bridge.get_models()
    assert result["models"] == []
    assert result["default"] == "llama3.2"
    assert result["error"] == "Connection refused to Ollama"


def test_get_models_handles_unexpected_exception(
    api_bridge: ApiBridge, mock_ollama_client: MagicMock
) -> None:
    """Verify get_models catches unexpected exceptions and returns error dict."""
    mock_ollama_client.list_models.side_effect = RuntimeError("Socket explosion")

    result = api_bridge.get_models()
    assert result["models"] == []
    assert result["default"] == "llama3.2"
    assert "Socket explosion" in result["error"]


def test_get_tasks_returns_all_tasks(api_bridge: ApiBridge) -> None:
    """Verify get_tasks returns built-in and custom tasks."""
    tasks = api_bridge.get_tasks()
    assert isinstance(tasks, list)
    assert len(tasks) >= 2
    task_names = [t["name"] for t in tasks]
    assert "Summarize" in task_names
    assert "Generation" in task_names


def test_add_task_success(api_bridge: ApiBridge) -> None:
    """Verify add_task adds a new custom task successfully."""
    result = api_bridge.add_task(
        name="Proofread",
        description="Fix grammar and improve flow.",
        system_prompt="You are a meticulous editor.",
    )

    assert result["success"] is True
    assert result["error"] is None
    assert result["task"]["name"] == "Proofread"
    assert result["task"]["is_builtin"] is False

    # Check task is now returned by get_tasks
    tasks = api_bridge.get_tasks()
    assert any(t["name"] == "Proofread" for t in tasks)


def test_add_task_validation_failure(api_bridge: ApiBridge) -> None:
    """Verify add_task returns error dict when inputs are invalid."""
    result = api_bridge.add_task(
        name="",
        description="Empty name task",
        system_prompt="Valid prompt",
    )
    assert result["success"] is False
    assert result["task"] is None
    assert "Task name cannot be empty" in result["error"]


def test_add_task_duplicate_failure(api_bridge: ApiBridge) -> None:
    """Verify add_task returns error when task name already exists."""
    result = api_bridge.add_task(
        name="Summarize",
        description="Duplicate of built-in",
        system_prompt="Prompt",
    )
    assert result["success"] is False
    assert result["task"] is None
    assert "already exists" in result["error"]


def test_delete_task_success(api_bridge: ApiBridge) -> None:
    """Verify delete_task deletes an existing custom task."""
    api_bridge.add_task(
        name="Temporary",
        description="Temporary task",
        system_prompt="Prompt",
    )
    del_result = api_bridge.delete_task("Temporary")
    assert del_result["success"] is True
    assert del_result["error"] is None

    # Verify task is gone
    tasks = api_bridge.get_tasks()
    assert not any(t["name"] == "Temporary" for t in tasks)


def test_delete_task_builtin_failure(api_bridge: ApiBridge) -> None:
    """Verify delete_task fails when attempting to delete a built-in task."""
    result = api_bridge.delete_task("Summarize")
    assert result["success"] is False
    assert "Cannot delete built-in task" in result["error"]


def test_delete_task_not_found(api_bridge: ApiBridge) -> None:
    """Verify delete_task returns error when task does not exist."""
    result = api_bridge.delete_task("NonExistentTask")
    assert result["success"] is False
    assert "not found" in result["error"].lower()


def test_run_task_success(api_bridge: ApiBridge, mock_ollama_client: MagicMock) -> None:
    """Verify run_task executes generate and returns output."""
    mock_ollama_client.generate.return_value = "This is a summary of the text."

    result = api_bridge.run_task(
        task_name="Summarize",
        model="llama3.2",
        system_prompt="Summarize briefly.",
        input_text="Long article text goes here.",
    )

    assert result["success"] is True
    assert result["output"] == "This is a summary of the text."
    assert result["error"] is None
    mock_ollama_client.generate.assert_called_once_with(
        model="llama3.2",
        prompt="Long article text goes here.",
        system_prompt="Summarize briefly.",
    )


def test_run_task_summarize_empty_input_rejected(
    api_bridge: ApiBridge, mock_ollama_client: MagicMock
) -> None:
    """Verify run_task rejects blank input for Summarize task."""
    result = api_bridge.run_task(
        task_name="Summarize",
        model="llama3.2",
        system_prompt="Summarize briefly.",
        input_text="   \n  ",
    )

    assert result["success"] is False
    assert result["output"] == ""
    assert "cannot be blank" in result["error"].lower()
    mock_ollama_client.generate.assert_not_called()


def test_run_task_generation_empty_input_allowed(
    api_bridge: ApiBridge, mock_ollama_client: MagicMock
) -> None:
    """Verify run_task allows empty input for Generation task."""
    mock_ollama_client.generate.return_value = "Here is a story."

    result = api_bridge.run_task(
        task_name="Generation",
        model="llama3.2",
        system_prompt="Write a fantasy tale.",
        input_text="",
    )

    assert result["success"] is True
    assert result["output"] == "Here is a story."
    assert result["error"] is None
    mock_ollama_client.generate.assert_called_once_with(
        model="llama3.2",
        prompt="",
        system_prompt="Write a fantasy tale.",
    )


def test_run_task_ephemeral_prompt_does_not_mutate_base_task(
    api_bridge: ApiBridge, mock_ollama_client: MagicMock
) -> None:
    """Verify tweaking system prompt in run_task does not alter stored task."""
    mock_ollama_client.generate.return_value = "Generated text."

    orig_task = api_bridge.task_manager.get_task("Generation")
    assert orig_task is not None
    orig_prompt = orig_task["system_prompt"]

    result = api_bridge.run_task(
        task_name="Generation",
        model="llama3.2",
        system_prompt="Tweaked prompt for single run.",
        input_text="Hello",
    )
    assert result["success"] is True

    # Base task prompt remains unchanged
    stored_task = api_bridge.task_manager.get_task("Generation")
    assert stored_task is not None
    assert stored_task["system_prompt"] == orig_prompt


def test_run_task_auto_resolves_model_if_omitted(
    api_bridge: ApiBridge, mock_ollama_client: MagicMock
) -> None:
    """Verify run_task auto-selects first available model if model param is empty."""
    mock_ollama_client.list_models.return_value = ["qwen2.5:latest"]
    mock_ollama_client.generate.return_value = "Auto model output."

    result = api_bridge.run_task(
        task_name="Generation",
        model="",
        system_prompt="Prompt",
        input_text="Hi",
    )
    assert result["success"] is True
    mock_ollama_client.generate.assert_called_once_with(
        model="qwen2.5:latest",
        prompt="Hi",
        system_prompt="Prompt",
    )


def test_run_task_unknown_task_error(api_bridge: ApiBridge) -> None:
    """Verify run_task returns error when task is not found."""
    result = api_bridge.run_task(
        task_name="NoSuchTask",
        model="llama3.2",
        system_prompt="Prompt",
        input_text="Hi",
    )
    assert result["success"] is False
    assert result["output"] == ""
    assert "not found" in result["error"].lower()


def test_run_task_ollama_error_handled(
    api_bridge: ApiBridge, mock_ollama_client: MagicMock
) -> None:
    """Verify run_task catches OllamaError and returns clean error message."""
    mock_ollama_client.generate.side_effect = OllamaConnectionError(
        "Failed to connect to Ollama at http://127.0.0.1:11434"
    )

    result = api_bridge.run_task(
        task_name="Generation",
        model="llama3.2",
        system_prompt="Prompt",
        input_text="Hi",
    )
    assert result["success"] is False
    assert result["output"] == ""
    assert "Failed to connect to Ollama" in result["error"]


def test_api_bridge_initializes_default_ocr_api_client() -> None:
    """Verify ApiBridge initializes a default OCRApiClient if none provided."""
    bridge = ApiBridge()
    assert isinstance(bridge.ocr_api_client, OCRApiClient)


def test_run_task_ocr_missing_image_rejected(
    api_bridge: ApiBridge,
    mock_ollama_client: MagicMock,
    mock_ocr_api_client: MagicMock,
) -> None:
    """Verify OCR task rejects missing or blank image_base64."""
    result = api_bridge.run_task(task_name="OCR", image_base64="   ")

    assert result["success"] is False
    assert result["output"] == ""
    assert result["error"] == "An image is required for the OCR task."
    mock_ollama_client.generate.assert_not_called()
    mock_ocr_api_client.extract_markdown.assert_not_called()


def test_run_task_ocr_ollama_provider_prefers_vision_model_and_strips_prefix(
    api_bridge: ApiBridge,
    mock_ollama_client: MagicMock,
) -> None:
    """Verify OCR with ollama prefers vision model, strips data URI prefix, and passes images."""
    mock_ollama_client.list_models.return_value = ["llama3.2:latest", "qwen2.5vl:3b"]
    mock_ollama_client.generate.return_value = "# Extracted Heading"

    result = api_bridge.run_task(
        task_name="OCR",
        image_base64="data:image/png;base64,QUJDRA==",
        ocr_provider="ollama",
    )

    assert result["success"] is True
    assert result["output"] == "# Extracted Heading"
    assert result["error"] is None
    ocr_task = api_bridge.task_manager.get_task("OCR")
    assert ocr_task is not None
    mock_ollama_client.generate.assert_called_once_with(
        model="qwen2.5vl:3b",
        prompt="Extract all text from this image as Markdown.",
        system_prompt=ocr_task["system_prompt"],
        images=["QUJDRA=="],
    )


def test_run_task_ocr_ollama_fallback_model_when_no_models_installed(
    api_bridge: ApiBridge,
    mock_ollama_client: MagicMock,
) -> None:
    """Verify OCR with ollama falls back to qwen2.5vl:3b when list_models is empty."""
    mock_ollama_client.list_models.return_value = []
    mock_ollama_client.generate.return_value = "Fallback OCR text"

    result = api_bridge.run_task(
        task_name="OCR",
        image_base64="QUJDRA==",
        input_text="Read receipt",
    )

    assert result["success"] is True
    assert result["output"] == "Fallback OCR text"
    mock_ollama_client.generate.assert_called_once()
    call_kwargs = mock_ollama_client.generate.call_args.kwargs
    assert call_kwargs["model"] == "qwen2.5vl:3b"
    assert call_kwargs["prompt"] == "Read receipt"
    assert call_kwargs["images"] == ["QUJDRA=="]


def test_run_task_ocr_api_provider_success(
    api_bridge: ApiBridge,
    mock_ollama_client: MagicMock,
    mock_ocr_api_client: MagicMock,
) -> None:
    """Verify OCR with ocr_provider='api' routes to OCRApiClient.extract_markdown."""
    mock_ocr_api_client.extract_markdown.return_value = "| Col1 | Col2 |\n| --- | --- |"

    result = api_bridge.run_task(
        task_name="OCR",
        system_prompt="Extract tables only.",
        input_text="Parse table",
        image_base64="data:image/jpeg;base64,WFla",
        ocr_provider="api",
    )

    assert result["success"] is True
    assert result["output"] == "| Col1 | Col2 |\n| --- | --- |"
    assert result["error"] is None
    mock_ocr_api_client.extract_markdown.assert_called_once_with(
        image_base64="WFla",
        system_prompt="Extract tables only.",
        user_prompt="Parse table",
    )
    mock_ollama_client.generate.assert_not_called()


def test_run_task_ocr_api_provider_error_handled(
    api_bridge: ApiBridge,
    mock_ocr_api_client: MagicMock,
) -> None:
    """Verify OCRApiError is caught and returned as clean error dict."""
    mock_ocr_api_client.extract_markdown.side_effect = OCRApiError("Missing API key")

    result = api_bridge.run_task(
        task_name="OCR",
        image_base64="WFla",
        ocr_provider="api",
    )

    assert result["success"] is False
    assert result["output"] == ""
    assert "Missing API key" in result["error"]


def test_run_task_non_ocr_with_image_passes_images(
    api_bridge: ApiBridge,
    mock_ollama_client: MagicMock,
) -> None:
    """Verify non-OCR tasks pass images kwarg when image_base64 is provided."""
    mock_ollama_client.generate.return_value = "Image description."

    result = api_bridge.run_task(
        task_name="Generation",
        model="qwen2.5vl:3b",
        system_prompt="Describe image.",
        input_text="What is this?",
        image_base64="data:image/png;base64,QUJD",
    )

    assert result["success"] is True
    assert result["output"] == "Image description."
    mock_ollama_client.generate.assert_called_once_with(
        model="qwen2.5vl:3b",
        prompt="What is this?",
        system_prompt="Describe image.",
        images=["QUJD"],
    )


def test_frontend_html_contains_ocr_ui_and_six_arg_bridge_call() -> None:
    """Verify src/web/index.html exposes OCR UI controls and 6-arg run_task call."""
    from pathlib import Path

    html_path = Path(__file__).resolve().parent.parent / "src" / "web" / "index.html"
    content = html_path.read_text(encoding="utf-8")

    assert 'id="ocrProviderSelect"' in content
    assert 'value="ollama"' in content
    assert 'value="api"' in content
    assert 'id="imageFileInput"' in content
    assert 'accept="image/*"' in content
    assert 'id="imageDropzone"' in content
    assert 'id="imagePreview"' in content
    assert 'id="clearImageBtn"' in content
    assert "api.run_task(taskName, selectedModel, ephemeralPrompt, inputTextVal, currentImageBase64, ocrProvider)" in content


def test_get_script_tools_returns_registered_tools(api_bridge: ApiBridge) -> None:
    """Verify get_script_tools delegates to script_runner.list_tools."""
    tools = api_bridge.get_script_tools()
    assert isinstance(tools, list)
    assert any(tool.get("id") == "docx_to_md" for tool in tools)


def test_run_script_tool_success(api_bridge: ApiBridge) -> None:
    """Verify run_script_tool returns success dict with markdown output."""
    with patch("src.api_bridge.script_runner.run_tool", return_value="# Converted MD") as mock_run:
        result = api_bridge.run_script_tool(
            tool_id="docx_to_md",
            file_base64="QUJD",
            filename="report.docx",
        )

    assert result == {
        "success": True,
        "output": "# Converted MD",
        "error": None,
    }
    mock_run.assert_called_once_with(
        tool_id="docx_to_md",
        file_base64="QUJD",
        filename="report.docx",
    )


def test_run_script_tool_script_tool_error(api_bridge: ApiBridge) -> None:
    """Verify run_script_tool catches ScriptToolError and returns clean error dict."""
    with patch(
        "src.api_bridge.script_runner.run_tool",
        side_effect=ScriptToolError("Pandoc executable not found."),
    ):
        result = api_bridge.run_script_tool(
            tool_id="docx_to_md",
            file_base64="QUJD",
            filename="report.docx",
        )

    assert result == {
        "success": False,
        "output": "",
        "error": "Pandoc executable not found.",
    }


def test_run_script_tool_unexpected_error(api_bridge: ApiBridge) -> None:
    """Verify run_script_tool catches unexpected exceptions and returns clean error dict."""
    with patch(
        "src.api_bridge.script_runner.run_tool",
        side_effect=RuntimeError("Unexpected failure"),
    ):
        result = api_bridge.run_script_tool(
            tool_id="docx_to_md",
            file_base64="QUJD",
            filename="report.docx",
        )

    assert result == {
        "success": False,
        "output": "",
        "error": "Unexpected failure",
    }


def test_frontend_html_contains_scripts_tab_and_bridge_calls() -> None:
    """Verify src/web/index.html exposes the Scripts tab UI and script bridge calls."""
    html_path = Path(__file__).resolve().parent.parent / "src" / "web" / "index.html"
    content = html_path.read_text(encoding="utf-8")

    assert 'data-tab="scripts-tab"' in content
    assert 'id="scripts-tab"' in content
    assert 'id="scriptToolSelect"' in content
    assert 'id="scriptToolDesc"' in content
    assert 'id="scriptDropzone"' in content
    assert 'id="scriptFileInput"' in content
    assert 'id="scriptFileInfo"' in content
    assert 'id="runScriptBtn"' in content
    assert 'id="scriptStatusIndicator"' in content
    assert 'id="scriptErrorBanner"' in content
    assert 'id="scriptOutputArea"' in content
    assert 'id="copyScriptOutputBtn"' in content
    assert "get_script_tools" in content
    assert "run_script_tool" in content


def test_pick_directory_success(api_bridge: ApiBridge) -> None:
    """Verify pick_directory returns selected folder path when user picks a directory."""
    mock_window = MagicMock()
    mock_window.create_file_dialog.return_value = ("C:/Users/test/Projects",)

    with patch("src.api_bridge.webview") as mock_webview:
        mock_webview.active_window.return_value = mock_window
        mock_webview.FileDialog.FOLDER = 20

        result = api_bridge.pick_directory()

    assert result == {
        "success": True,
        "path": "C:/Users/test/Projects",
        "error": None,
    }
    mock_window.create_file_dialog.assert_called_once_with(20)


def test_pick_directory_cancelled(api_bridge: ApiBridge) -> None:
    """Verify pick_directory returns cancellation error when dialog returns None or empty."""
    mock_window = MagicMock()
    mock_window.create_file_dialog.return_value = None

    with patch("src.api_bridge.webview") as mock_webview:
        mock_webview.active_window.return_value = mock_window
        mock_webview.FileDialog.FOLDER = 20

        result = api_bridge.pick_directory()

    assert result == {
        "success": False,
        "path": "",
        "error": "Selection cancelled.",
    }


def test_pick_directory_no_active_window(api_bridge: ApiBridge) -> None:
    """Verify pick_directory returns error when no active pywebview window exists."""
    with patch("src.api_bridge.webview") as mock_webview:
        mock_webview.active_window.return_value = None

        result = api_bridge.pick_directory()

    assert result == {
        "success": False,
        "path": "",
        "error": "No active window available.",
    }


def test_pick_directory_fallback_folder_dialog_constant(api_bridge: ApiBridge) -> None:
    """Verify pick_directory falls back to webview.FOLDER_DIALOG if FileDialog is absent."""
    mock_window = MagicMock()
    mock_window.create_file_dialog.return_value = ("/tmp/selected",)

    fake_webview = MagicMock(spec=["active_window", "FOLDER_DIALOG"])
    fake_webview.active_window.return_value = mock_window
    fake_webview.FOLDER_DIALOG = 20

    with patch("src.api_bridge.webview", fake_webview):
        result = api_bridge.pick_directory()

    assert result == {
        "success": True,
        "path": "/tmp/selected",
        "error": None,
    }
    mock_window.create_file_dialog.assert_called_once_with(20)


def test_run_script_tool_semantic_search_passes_directory_query_top_k(
    api_bridge: ApiBridge,
) -> None:
    """Verify run_script_tool forwards directory, query, and top_k to script_runner.run_tool."""
    with patch(
        "src.api_bridge.script_runner.run_tool",
        return_value="### Semantic Search Results\n",
    ) as mock_run:
        result = api_bridge.run_script_tool(
            tool_id="semantic_search",
            directory="C:/docs",
            query="budget",
            top_k=5,
        )

    assert result == {
        "success": True,
        "output": "### Semantic Search Results\n",
        "error": None,
    }
    mock_run.assert_called_once_with(
        tool_id="semantic_search",
        file_base64="",
        filename="",
        directory="C:/docs",
        query="budget",
        top_k=5,
    )


def test_frontend_html_contains_semantic_search_ui_and_bridge_calls() -> None:
    """Verify src/web/index.html exposes directory semantic search UI and bridge calls."""
    html_path = Path(__file__).resolve().parent.parent / "src" / "web" / "index.html"
    content = html_path.read_text(encoding="utf-8")

    assert 'id="scriptFileSection"' in content
    assert 'id="scriptDirSection"' in content
    assert 'id="scriptDirInput"' in content
    assert 'id="browseDirBtn"' in content
    assert 'id="scriptQueryInput"' in content
    assert 'id="scriptTopKSelect"' in content
    assert "pick_directory" in content
    assert "semantic_search" in content


def test_pick_file_success_with_file_types(api_bridge: ApiBridge) -> None:
    """Verify pick_file returns selected file path using FileDialog.OPEN and file_types."""
    mock_window = MagicMock()
    mock_window.create_file_dialog.return_value = ("C:/Apps/MyApp.exe",)

    with patch("src.api_bridge.webview") as mock_webview:
        mock_webview.active_window.return_value = mock_window
        mock_webview.FileDialog.OPEN = 10

        result = api_bridge.pick_file(file_types=["Executable Files (*.exe)"])

    assert result == {
        "success": True,
        "path": "C:/Apps/MyApp.exe",
        "error": None,
    }
    mock_window.create_file_dialog.assert_called_once_with(
        10, file_types=("Executable Files (*.exe)",)
    )


def test_pick_file_cancelled(api_bridge: ApiBridge) -> None:
    """Verify pick_file returns cancellation error when dialog returns None."""
    mock_window = MagicMock()
    mock_window.create_file_dialog.return_value = None

    with patch("src.api_bridge.webview") as mock_webview:
        mock_webview.active_window.return_value = mock_window
        mock_webview.FileDialog.OPEN = 10

        result = api_bridge.pick_file()

    assert result == {
        "success": False,
        "path": "",
        "error": "Selection cancelled.",
    }


def test_pick_file_no_active_window(api_bridge: ApiBridge) -> None:
    """Verify pick_file returns error when no active pywebview window exists."""
    with patch("src.api_bridge.webview") as mock_webview:
        mock_webview.active_window.return_value = None

        result = api_bridge.pick_file()

    assert result == {
        "success": False,
        "path": "",
        "error": "No active window available.",
    }


def test_pick_file_fallback_open_dialog_constant(api_bridge: ApiBridge) -> None:
    """Verify pick_file falls back to webview.OPEN_DIALOG if FileDialog is absent."""
    mock_window = MagicMock()
    mock_window.create_file_dialog.return_value = ("/tmp/app.exe",)

    fake_webview = MagicMock(spec=["active_window", "OPEN_DIALOG"])
    fake_webview.active_window.return_value = mock_window
    fake_webview.OPEN_DIALOG = 10

    with patch("src.api_bridge.webview", fake_webview):
        result = api_bridge.pick_file()

    assert result == {
        "success": True,
        "path": "/tmp/app.exe",
        "error": None,
    }
    mock_window.create_file_dialog.assert_called_once_with(10)


def test_run_script_tool_exe_icon_extractor_passes_exe_path_and_min_size(
    api_bridge: ApiBridge,
) -> None:
    """Verify run_script_tool forwards exe_path and min_size to script_runner.run_tool."""
    with patch(
        "src.api_bridge.script_runner.run_tool",
        return_value="### Extracted Icons\n",
    ) as mock_run:
        result = api_bridge.run_script_tool(
            tool_id="exe_icon_extractor",
            exe_path="C:/Apps/MyApp.exe",
            min_size=128,
        )

    assert result == {
        "success": True,
        "output": "### Extracted Icons\n",
        "error": None,
    }
    mock_run.assert_called_once_with(
        tool_id="exe_icon_extractor",
        file_base64="",
        filename="",
        exe_path="C:/Apps/MyApp.exe",
        min_size=128,
    )


def test_frontend_html_contains_exe_icon_extractor_ui_and_bridge_calls() -> None:
    """Verify src/web/index.html exposes EXE icon extractor UI and bridge calls."""
    html_path = Path(__file__).resolve().parent.parent / "src" / "web" / "index.html"
    content = html_path.read_text(encoding="utf-8")

    assert 'id="scriptExeSection"' in content
    assert 'id="scriptExeInput"' in content
    assert 'id="browseExeBtn"' in content
    assert 'id="scriptMinSizeSelect"' in content
    assert "pick_file" in content
    assert "exe_icon_extractor" in content


def test_run_script_tool_strip_cli_bars_passes_text(api_bridge: ApiBridge) -> None:
    """Verify run_script_tool forwards text to script_runner.run_tool for strip_cli_bars."""
    with patch(
        "src.api_bridge.script_runner.run_tool",
        return_value="- Cleaned item",
    ) as mock_run:
        result = api_bridge.run_script_tool(
            tool_id="strip_cli_bars",
            text="┃  - Cleaned item",
        )

    assert result == {
        "success": True,
        "output": "- Cleaned item",
        "error": None,
    }
    mock_run.assert_called_once_with(
        tool_id="strip_cli_bars",
        file_base64="",
        filename="",
        text="┃  - Cleaned item",
    )


def test_frontend_html_contains_text_cleaner_ui_and_bridge_calls() -> None:
    """Verify src/web/index.html exposes Text Cleaner UI and strip_cli_bars references."""
    html_path = Path(__file__).resolve().parent.parent / "src" / "web" / "index.html"
    content = html_path.read_text(encoding="utf-8")

    assert 'id="scriptTextSection"' in content
    assert 'id="scriptTextInput"' in content
    assert 'id="clearScriptTextBtn"' in content
    assert "strip_cli_bars" in content


def test_api_bridge_voice_methods_delegate_to_voice_engine(
    mock_ollama_client: MagicMock,
    task_manager: TaskManager,
    mock_ocr_api_client: MagicMock,
) -> None:
    """Verify ApiBridge voice methods delegate to injected VoiceEngine."""
    from src.voice_engine import DEFAULT_CLEANUP_PROMPT, VoiceEngine

    mock_voice = MagicMock(spec=VoiceEngine)
    mock_voice.get_state.return_value = {
        "status": "ready",
        "error": None,
        "is_listening": False,
        "transcript": "hello",
        "transcript_chunks": ["hello"],
        "model": "TinyASR en-es-it-pt (int4)",
    }
    mock_voice.start_listening.return_value = {"success": True, "error": None}
    mock_voice.stop_listening.return_value = {"success": True, "error": None}

    bridge = ApiBridge(
        ollama_client=mock_ollama_client,
        task_manager=task_manager,
        ocr_api_client=mock_ocr_api_client,
        voice_engine=mock_voice,
    )

    assert bridge.get_voice_state()["status"] == "ready"
    assert bridge.start_voice_listening() == {"success": True, "error": None}
    assert bridge.stop_voice_listening() == {"success": True, "error": None}
    assert bridge.clear_voice_transcript() == {"success": True, "error": None}
    mock_voice.clear_transcript.assert_called_once()
    assert bridge.get_default_cleanup_prompt() == DEFAULT_CLEANUP_PROMPT


def test_api_bridge_cleanup_voice_transcript_success_and_error(
    mock_ollama_client: MagicMock,
    task_manager: TaskManager,
    mock_ocr_api_client: MagicMock,
) -> None:
    """Verify cleanup_voice_transcript calls clean_transcript and wraps errors."""
    from src.voice_cleanup import CloudTextClient, VoiceCleanupError

    mock_cloud = MagicMock(spec=CloudTextClient)
    bridge = ApiBridge(
        ollama_client=mock_ollama_client,
        task_manager=task_manager,
        ocr_api_client=mock_ocr_api_client,
        cloud_text_client=mock_cloud,
    )

    with patch("src.api_bridge.clean_transcript", return_value="Cleaned text.") as mock_clean:
        result = bridge.cleanup_voice_transcript(
            text="um raw text",
            provider="api",
            model="",
            system_prompt="Be concise.",
        )

    assert result == {
        "success": True,
        "output": "Cleaned text.",
        "error": None,
    }
    mock_clean.assert_called_once_with(
        text="um raw text",
        provider="api",
        model="",
        system_prompt="Be concise.",
        ollama_client=mock_ollama_client,
        cloud_client=mock_cloud,
    )

    with patch(
        "src.api_bridge.clean_transcript",
        side_effect=VoiceCleanupError("API not configured"),
    ):
        err_result = bridge.cleanup_voice_transcript(text="um raw text", provider="api")

    assert err_result == {
        "success": False,
        "output": "",
        "error": "API not configured",
    }


def test_frontend_html_contains_voice_tab_ui_and_bridge_calls() -> None:
    """Verify src/web/index.html exposes the Voice tab UI and voice bridge calls."""
    html_path = Path(__file__).resolve().parent.parent / "src" / "web" / "index.html"
    content = html_path.read_text(encoding="utf-8")

    assert 'data-tab="voice-tab"' in content
    assert 'id="voice-tab"' in content
    assert 'id="voiceStatusBadge"' in content
    assert 'id="voiceModelLabel"' in content
    assert 'id="voiceToggleBtn"' in content
    assert 'id="voiceErrorBanner"' in content
    assert 'id="voiceTranscriptArea"' in content
    assert 'id="copyVoiceRawBtn"' in content
    assert 'id="clearVoiceBtn"' in content
    assert 'id="voiceCleanupProvider"' in content
    assert 'id="voiceCleanupApiHint"' in content
    assert 'id="voiceCleanupPromptCollapsible"' in content
    assert 'id="voiceCleanupPromptToggle"' in content
    assert 'id="voiceCleanupPromptInput"' in content
    assert 'id="resetVoicePromptBtn"' in content
    assert 'id="voiceCleanupBtn"' in content
    assert 'id="voiceCleanupStatus"' in content
    assert 'id="voiceCleanedArea"' in content
    assert 'id="copyVoiceCleanedBtn"' in content
    assert "get_voice_state" in content
    assert "start_voice_listening" in content
    assert "stop_voice_listening" in content
    assert "clear_voice_transcript" in content
    assert "get_default_cleanup_prompt" in content
    assert "cleanup_voice_transcript" in content


def test_api_bridge_transcribe_voice_file_base64_and_data_uri(
    mock_ollama_client: MagicMock,
    task_manager: TaskManager,
    mock_ocr_api_client: MagicMock,
) -> None:
    """Verify transcribe_voice_file strips data URI, writes temp file with sanitized suffix, and transcribes."""
    import base64
    from src.voice_engine import VoiceEngine

    captured: dict[str, Any] = {}

    def fake_transcribe(path: Path) -> str:
        p = Path(path)
        captured["suffix"] = p.suffix
        captured["bytes"] = p.read_bytes()
        captured["exists"] = p.exists()
        return "Hello from MP3"

    mock_voice = MagicMock(spec=VoiceEngine)
    mock_voice.transcribe_file.side_effect = fake_transcribe

    bridge = ApiBridge(
        ollama_client=mock_ollama_client,
        task_manager=task_manager,
        ocr_api_client=mock_ocr_api_client,
        voice_engine=mock_voice,
    )

    raw_bytes = b"ID3fake-mp3-bytes"
    b64 = base64.b64encode(raw_bytes).decode("ascii")
    data_uri = f"data:audio/mpeg;base64,{b64}"

    result = bridge.transcribe_voice_file(file_base64=data_uri, filename="my recording.mp3")

    assert result == {
        "success": True,
        "output": "Hello from MP3",
        "error": None,
    }
    assert captured["suffix"] == ".mp3"
    assert captured["bytes"] == raw_bytes
    assert captured["exists"] is True


def test_api_bridge_transcribe_voice_file_missing_input(
    mock_ollama_client: MagicMock,
    task_manager: TaskManager,
    mock_ocr_api_client: MagicMock,
) -> None:
    """Verify transcribe_voice_file returns error dict when neither base64 nor path is given."""
    from src.voice_engine import VoiceEngine

    mock_voice = MagicMock(spec=VoiceEngine)
    bridge = ApiBridge(
        ollama_client=mock_ollama_client,
        task_manager=task_manager,
        ocr_api_client=mock_ocr_api_client,
        voice_engine=mock_voice,
    )

    result = bridge.transcribe_voice_file()

    assert result["success"] is False
    assert result["output"] == ""
    assert result["error"]
    mock_voice.transcribe_file.assert_not_called()


def test_api_bridge_transcribe_voice_file_error_handling(
    mock_ollama_client: MagicMock,
    task_manager: TaskManager,
    mock_ocr_api_client: MagicMock,
) -> None:
    """Verify transcribe_voice_file catches decode/model errors and returns structured error dict."""
    from src.voice_engine import VoiceEngine

    mock_voice = MagicMock(spec=VoiceEngine)
    mock_voice.transcribe_file.side_effect = RuntimeError("ffmpeg failed to decode audio")

    bridge = ApiBridge(
        ollama_client=mock_ollama_client,
        task_manager=task_manager,
        ocr_api_client=mock_ocr_api_client,
        voice_engine=mock_voice,
    )

    result = bridge.transcribe_voice_file(file_path="C:/missing/audio.mp3")

    assert result == {
        "success": False,
        "output": "",
        "error": "ffmpeg failed to decode audio",
    }


def test_frontend_html_contains_voice_mp3_upload_ui_and_bridge_calls() -> None:
    """Verify src/web/index.html exposes MP3 upload controls and transcribe_voice_file bridge call."""
    html_path = Path(__file__).resolve().parent.parent / "src" / "web" / "index.html"
    content = html_path.read_text(encoding="utf-8")

    assert 'id="uploadVoiceMp3Btn"' in content
    assert 'id="voiceMp3Input"' in content
    assert 'accept=".mp3,audio/mpeg"' in content
    assert "transcribe_voice_file" in content








