"""Unit and integration tests for the CLI runner (src.cli)."""

from __future__ import annotations

import base64
import sys
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from src.cli import main
from src.ocr_api_client import OCRApiError
from src.ollama_client import OllamaAPIError, OllamaConnectionError
from src.script_runner import ScriptToolError


@pytest.fixture
def mock_task_manager():
    """Mock TaskManager fixture."""
    with patch("src.cli.TaskManager") as mock_cls:
        manager_instance = MagicMock()
        mock_cls.return_value = manager_instance
        manager_instance.list_tasks.return_value = [
            {
                "name": "Summarize",
                "description": "Concise, structured, high-signal summary of input text.",
                "system_prompt": "You are an expert summarizer.",
                "is_builtin": True,
            },
            {
                "name": "Generation",
                "description": "Creative and direct general-purpose text generation.",
                "system_prompt": "You are a versatile AI assistant.",
                "is_builtin": True,
            },
        ]
        yield manager_instance


@pytest.fixture
def mock_ollama_client():
    """Mock OllamaClient fixture."""
    with patch("src.cli.OllamaClient") as mock_cls:
        client_instance = MagicMock()
        mock_cls.return_value = client_instance
        client_instance.list_models.return_value = ["llama3.2:latest", "mistral:latest"]
        client_instance.generate.return_value = "Model response output."
        client_instance.last_error = None
        yield client_instance


@pytest.fixture
def mock_ocr_api_client():
    """Mock OCRApiClient fixture."""
    with patch("src.cli.OCRApiClient") as mock_cls:
        client_instance = MagicMock()
        mock_cls.return_value = client_instance
        client_instance.extract_markdown.return_value = "# Extracted Markdown"
        yield client_instance


class TestCLIHelpAndEmpty:
    """Tests for CLI without arguments or with help flag."""

    def test_help_flag(self, capsys: pytest.CaptureFixture[str]) -> None:
        """--help prints usage information and exits with 0."""
        with pytest.raises(SystemExit) as exc_info:
            main(["--help"])
        assert exc_info.value.code == 0
        captured = capsys.readouterr()
        assert "General LLM CLI" in captured.out or "usage:" in captured.out.lower()

    def test_no_arguments_shows_help(self, capsys: pytest.CaptureFixture[str]) -> None:
        """Invoking CLI with no arguments prints usage and returns 0."""
        code = main([])
        assert code == 0
        captured = capsys.readouterr()
        assert "usage:" in captured.out.lower() or "general llm" in captured.out.lower()


class TestListTasks:
    """Tests for --list-tasks command."""

    def test_list_tasks_formatting(
        self,
        mock_task_manager: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--list-tasks displays tasks with [built-in] and [custom] tags."""
        mock_task_manager.list_tasks.return_value = [
            {
                "name": "Summarize",
                "description": "Summarize text.",
                "system_prompt": "Prompt 1",
                "is_builtin": True,
            },
            {
                "name": "CodeReview",
                "description": "Review code diffs.",
                "system_prompt": "Prompt 2",
                "is_builtin": False,
            },
        ]

        exit_code = main(["--list-tasks"])
        assert exit_code == 0

        captured = capsys.readouterr()
        assert "Summarize" in captured.out
        assert "[built-in]" in captured.out
        assert "Summarize text." in captured.out
        assert "CodeReview" in captured.out
        assert "[custom]" in captured.out
        assert "Review code diffs." in captured.out


class TestListModels:
    """Tests for --list-models command."""

    def test_list_models_success(
        self,
        mock_ollama_client: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--list-models prints discovered models from OllamaClient."""
        mock_ollama_client.list_models.return_value = ["llama3.2:latest", "phi3:latest"]

        exit_code = main(["--list-models"])
        assert exit_code == 0

        captured = capsys.readouterr()
        assert "llama3.2:latest" in captured.out
        assert "phi3:latest" in captured.out

    def test_list_models_unreachable(
        self,
        mock_ollama_client: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--list-models prints diagnostic when Ollama returns empty or error."""
        mock_ollama_client.list_models.return_value = []
        mock_ollama_client.last_error = "Connection refused at http://127.0.0.1:11434"

        exit_code = main(["--list-models"])
        assert exit_code == 0

        captured = capsys.readouterr()
        assert "Connection refused" in captured.out or "unreachable" in captured.out.lower()


class TestRunTask:
    """Tests for running tasks via CLI."""

    def test_run_summarize_missing_input_fails(
        self,
        mock_task_manager: MagicMock,
        mock_ollama_client: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Summarize task without input fails with exit code 1."""
        mock_task_manager.get_task.return_value = {
            "name": "Summarize",
            "description": "Summary task",
            "system_prompt": "Summarize text.",
            "is_builtin": True,
        }

        exit_code = main(["--task", "summarize"])
        assert exit_code == 1

        captured = capsys.readouterr()
        assert "error" in captured.err.lower() or "error" in captured.out.lower()
        assert "input" in captured.err.lower() or "input" in captured.out.lower()
        mock_ollama_client.generate.assert_not_called()

    def test_run_summarize_success(
        self,
        mock_task_manager: MagicMock,
        mock_ollama_client: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Summarize task executes successfully with provided input."""
        mock_task_manager.get_task.return_value = {
            "name": "Summarize",
            "description": "Summary task",
            "system_prompt": "You are an expert summarizer.",
            "is_builtin": True,
        }
        mock_ollama_client.generate.return_value = "This is a summary."

        exit_code = main(["--task", "summarize", "--input", "Long article text to summarize."])
        assert exit_code == 0

        captured = capsys.readouterr()
        assert "This is a summary." in captured.out
        mock_ollama_client.generate.assert_called_once_with(
            model="llama3.2:latest",
            prompt="Long article text to summarize.",
            system_prompt="You are an expert summarizer.",
        )

    def test_run_generation_empty_input_success(
        self,
        mock_task_manager: MagicMock,
        mock_ollama_client: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Generation task succeeds even when input is omitted."""
        mock_task_manager.get_task.return_value = {
            "name": "Generation",
            "description": "General generation",
            "system_prompt": "You are a versatile assistant.",
            "is_builtin": True,
        }
        mock_ollama_client.generate.return_value = "Generated poem."

        exit_code = main(["--task", "generation"])
        assert exit_code == 0

        captured = capsys.readouterr()
        assert "Generated poem." in captured.out
        mock_ollama_client.generate.assert_called_once_with(
            model="llama3.2:latest",
            prompt="",
            system_prompt="You are a versatile assistant.",
        )

    def test_run_task_with_prompt_alias(
        self,
        mock_task_manager: MagicMock,
        mock_ollama_client: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--prompt is accepted as alias for --input."""
        mock_task_manager.get_task.return_value = {
            "name": "Generation",
            "description": "General generation",
            "system_prompt": "You are a versatile assistant.",
            "is_builtin": True,
        }
        mock_ollama_client.generate.return_value = "Story output."

        exit_code = main(["--task", "generation", "--prompt", "Write a story about space."])
        assert exit_code == 0

        captured = capsys.readouterr()
        assert "Story output." in captured.out
        mock_ollama_client.generate.assert_called_once_with(
            model="llama3.2:latest",
            prompt="Write a story about space.",
            system_prompt="You are a versatile assistant.",
        )

    def test_run_task_system_prompt_override(
        self,
        mock_task_manager: MagicMock,
        mock_ollama_client: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--system-prompt overrides base task prompt ephemerally."""
        mock_task_manager.get_task.return_value = {
            "name": "Summarize",
            "description": "Summary task",
            "system_prompt": "Default prompt.",
            "is_builtin": True,
        }
        mock_ollama_client.generate.return_value = "Custom summary."

        exit_code = main([
            "--task", "summarize",
            "--input", "Source text",
            "--system-prompt", "Summarize in 3 bullet points only.",
        ])
        assert exit_code == 0

        mock_ollama_client.generate.assert_called_once_with(
            model="llama3.2:latest",
            prompt="Source text",
            system_prompt="Summarize in 3 bullet points only.",
        )

    def test_run_task_explicit_model(
        self,
        mock_task_manager: MagicMock,
        mock_ollama_client: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--model overrides auto-selected model."""
        mock_task_manager.get_task.return_value = {
            "name": "Generation",
            "description": "General generation",
            "system_prompt": "Prompt.",
            "is_builtin": True,
        }

        exit_code = main(["--task", "generation", "--model", "custom-model:v1"])
        assert exit_code == 0

        mock_ollama_client.generate.assert_called_once_with(
            model="custom-model:v1",
            prompt="",
            system_prompt="Prompt.",
        )

    def test_run_task_model_fallback_when_ollama_has_no_models(
        self,
        mock_task_manager: MagicMock,
        mock_ollama_client: MagicMock,
    ) -> None:
        """When list_models() returns empty, defaults to llama3.2."""
        mock_ollama_client.list_models.return_value = []
        mock_task_manager.get_task.return_value = {
            "name": "Generation",
            "description": "General generation",
            "system_prompt": "Prompt.",
            "is_builtin": True,
        }

        exit_code = main(["--task", "generation"])
        assert exit_code == 0

        mock_ollama_client.generate.assert_called_once_with(
            model="llama3.2",
            prompt="",
            system_prompt="Prompt.",
        )

    def test_run_task_unknown_task_fails(
        self,
        mock_task_manager: MagicMock,
        mock_ollama_client: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Specifying an unknown task name returns exit code 1."""
        mock_task_manager.get_task.return_value = None

        exit_code = main(["--task", "nonexistent"])
        assert exit_code == 1

        captured = capsys.readouterr()
        assert "not found" in captured.err.lower() or "not found" in captured.out.lower()
        mock_ollama_client.generate.assert_not_called()

    def test_run_task_ollama_connection_error(
        self,
        mock_task_manager: MagicMock,
        mock_ollama_client: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Ollama connection failure during generation exits with code 1."""
        mock_task_manager.get_task.return_value = {
            "name": "Generation",
            "description": "Gen",
            "system_prompt": "Prompt",
            "is_builtin": True,
        }
        mock_ollama_client.generate.side_effect = OllamaConnectionError("Failed to reach Ollama")

        exit_code = main(["--task", "generation"])
        assert exit_code == 1

        captured = capsys.readouterr()
        assert "failed to reach ollama" in captured.err.lower() or "failed to reach ollama" in captured.out.lower()

    def test_run_task_ollama_api_error(
        self,
        mock_task_manager: MagicMock,
        mock_ollama_client: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Ollama API error during generation exits with code 1."""
        mock_task_manager.get_task.return_value = {
            "name": "Generation",
            "description": "Gen",
            "system_prompt": "Prompt",
            "is_builtin": True,
        }
        mock_ollama_client.generate.side_effect = OllamaAPIError("Model not found", status_code=404)

        exit_code = main(["--task", "generation"])
        assert exit_code == 1

        captured = capsys.readouterr()
        assert "model not found" in captured.err.lower() or "model not found" in captured.out.lower()


class TestAddTask:
    """Tests for --add-task command."""

    def test_add_task_success(
        self,
        mock_task_manager: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--add-task successfully creates a custom task."""
        mock_task_manager.add_task.return_value = {
            "name": "CodeReview",
            "description": "Review pull requests",
            "system_prompt": "Review code for security.",
            "is_builtin": False,
        }

        exit_code = main([
            "--add-task",
            "--name", "CodeReview",
            "--desc", "Review pull requests",
            "--system-prompt", "Review code for security.",
        ])
        assert exit_code == 0

        captured = capsys.readouterr()
        assert "CodeReview" in captured.out
        assert "successfully" in captured.out.lower() or "added" in captured.out.lower()
        mock_task_manager.add_task.assert_called_once_with(
            name="CodeReview",
            description="Review pull requests",
            system_prompt="Review code for security.",
        )

    def test_add_task_with_description_alias(
        self,
        mock_task_manager: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--description works as alias for --desc."""
        mock_task_manager.add_task.return_value = {
            "name": "GrammarCheck",
            "description": "Fix grammar",
            "system_prompt": "Fix spelling.",
            "is_builtin": False,
        }

        exit_code = main([
            "--add-task",
            "--name", "GrammarCheck",
            "--description", "Fix grammar",
            "--system-prompt", "Fix spelling.",
        ])
        assert exit_code == 0
        mock_task_manager.add_task.assert_called_once_with(
            name="GrammarCheck",
            description="Fix grammar",
            system_prompt="Fix spelling.",
        )

    def test_add_task_missing_name_fails(
        self,
        mock_task_manager: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--add-task without --name fails with exit code 1."""
        exit_code = main([
            "--add-task",
            "--desc", "Some description",
            "--system-prompt", "Some prompt",
        ])
        assert exit_code == 1

        captured = capsys.readouterr()
        assert "name" in captured.err.lower() or "name" in captured.out.lower()
        mock_task_manager.add_task.assert_not_called()

    def test_add_task_missing_system_prompt_fails(
        self,
        mock_task_manager: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--add-task without --system-prompt fails with exit code 1."""
        exit_code = main([
            "--add-task",
            "--name", "NewTask",
            "--desc", "Some description",
        ])
        assert exit_code == 1

        captured = capsys.readouterr()
        assert "system-prompt" in captured.err.lower() or "system" in captured.out.lower()
        mock_task_manager.add_task.assert_not_called()

    def test_add_task_duplicate_name_error(
        self,
        mock_task_manager: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--add-task with duplicate name handles ValueError and exits 1."""
        mock_task_manager.add_task.side_effect = ValueError("Task with name 'Summarize' already exists.")

        exit_code = main([
            "--add-task",
            "--name", "Summarize",
            "--desc", "Duplicate",
            "--system-prompt", "Prompt",
        ])
        assert exit_code == 1

        captured = capsys.readouterr()
        assert "already exists" in captured.err.lower() or "already exists" in captured.out.lower()


class TestOCRAandImageFlags:
    """Tests for --image and --ocr-provider CLI flags."""

    def test_run_ocr_with_image_ollama_provider(
        self,
        tmp_path: Path,
        mock_task_manager: MagicMock,
        mock_ollama_client: MagicMock,
        mock_ocr_api_client: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--task ocr --image <path> reads, base64-encodes, and passes images to OllamaClient."""
        img_file = tmp_path / "sample.png"
        raw_bytes = b"\x89PNG\r\n\x1a\nfakeimagebytes"
        img_file.write_bytes(raw_bytes)
        expected_b64 = base64.b64encode(raw_bytes).decode("ascii")

        mock_task_manager.get_task.return_value = {
            "name": "OCR",
            "description": "Extract text as Markdown",
            "system_prompt": "Extract Markdown.",
            "is_builtin": True,
        }
        mock_ollama_client.list_models.return_value = ["llama3.2:latest", "qwen2.5vl:3b"]
        mock_ollama_client.generate.return_value = "# Invoice Title"

        exit_code = main(["--task", "ocr", "--image", str(img_file)])
        assert exit_code == 0

        captured = capsys.readouterr()
        assert "# Invoice Title" in captured.out
        mock_ollama_client.generate.assert_called_once_with(
            model="qwen2.5vl:3b",
            prompt="Extract all text from this image as Markdown.",
            system_prompt="Extract Markdown.",
            images=[expected_b64],
        )
        mock_ocr_api_client.extract_markdown.assert_not_called()

    def test_run_ocr_missing_image_file_returns_exit_1(
        self,
        tmp_path: Path,
        mock_task_manager: MagicMock,
        mock_ollama_client: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--image pointing to nonexistent file prints error to stderr and exits 1."""
        missing_path = tmp_path / "does_not_exist.png"
        exit_code = main(["--task", "ocr", "--image", str(missing_path)])
        assert exit_code == 1

        captured = capsys.readouterr()
        assert "not found" in captured.err.lower() or "does not exist" in captured.err.lower() or "error" in captured.err.lower()
        mock_ollama_client.generate.assert_not_called()

    def test_run_ocr_without_image_flag_returns_exit_1(
        self,
        mock_task_manager: MagicMock,
        mock_ollama_client: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--task ocr without --image exits 1 with image required error."""
        mock_task_manager.get_task.return_value = {
            "name": "OCR",
            "description": "Extract text as Markdown",
            "system_prompt": "Extract Markdown.",
            "is_builtin": True,
        }

        exit_code = main(["--task", "ocr"])
        assert exit_code == 1

        captured = capsys.readouterr()
        assert "image" in captured.err.lower()
        mock_ollama_client.generate.assert_not_called()

    def test_run_ocr_with_api_provider_success(
        self,
        tmp_path: Path,
        mock_task_manager: MagicMock,
        mock_ollama_client: MagicMock,
        mock_ocr_api_client: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--task ocr --image <path> --ocr-provider api calls OCRApiClient.extract_markdown."""
        img_file = tmp_path / "doc.jpg"
        raw_bytes = b"fake-jpeg-data"
        img_file.write_bytes(raw_bytes)
        expected_b64 = base64.b64encode(raw_bytes).decode("ascii")

        mock_task_manager.get_task.return_value = {
            "name": "OCR",
            "description": "Extract text as Markdown",
            "system_prompt": "Extract Markdown.",
            "is_builtin": True,
        }
        mock_ocr_api_client.extract_markdown.return_value = "## Extracted Table"

        exit_code = main([
            "--task", "ocr",
            "--image", str(img_file),
            "--ocr-provider", "api",
            "--input", "Focus on tables",
        ])
        assert exit_code == 0

        captured = capsys.readouterr()
        assert "## Extracted Table" in captured.out
        mock_ocr_api_client.extract_markdown.assert_called_once_with(
            image_base64=expected_b64,
            system_prompt="Extract Markdown.",
            user_prompt="Focus on tables",
        )
        mock_ollama_client.generate.assert_not_called()

    def test_run_ocr_with_api_provider_error_exits_1(
        self,
        tmp_path: Path,
        mock_task_manager: MagicMock,
        mock_ollama_client: MagicMock,
        mock_ocr_api_client: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """OCRApiError during --ocr-provider api exits with code 1."""
        img_file = tmp_path / "doc.png"
        img_file.write_bytes(b"pngdata")

        mock_task_manager.get_task.return_value = {
            "name": "OCR",
            "description": "Extract text as Markdown",
            "system_prompt": "Extract Markdown.",
            "is_builtin": True,
        }
        mock_ocr_api_client.extract_markdown.side_effect = OCRApiError("External OCR API is not configured.")

        exit_code = main([
            "--task", "ocr",
            "--image", str(img_file),
            "--ocr-provider", "api",
        ])
        assert exit_code == 1

        captured = capsys.readouterr()
        assert "not configured" in captured.err.lower()


class TestScriptCLI:
    """Tests for --list-scripts and --script CLI commands."""

    def test_list_scripts_prints_tools_and_exits_0(
        self,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--list-scripts prints registered script tools and exits 0."""
        exit_code = main(["--list-scripts"])
        assert exit_code == 0

        captured = capsys.readouterr()
        assert "docx_to_md" in captured.out
        assert "DOCX to Markdown" in captured.out

    def test_run_script_docx_to_md_success(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--script docx_to_md --file <path> prints Markdown output and exits 0."""
        docx_file = tmp_path / "sample.docx"
        docx_file.write_bytes(b"PK\x03\x04fake-docx")

        with patch("src.cli.script_runner.run_tool", return_value="# Document Title\n\nBody.") as mock_run:
            exit_code = main(["--script", "docx_to_md", "--file", str(docx_file)])

        assert exit_code == 0
        captured = capsys.readouterr()
        assert "# Document Title" in captured.out
        mock_run.assert_called_once_with(tool_id="docx_to_md", file_path=str(docx_file))

    def test_run_script_missing_file_flag_exits_1(
        self,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--script without --file prints error to stderr and exits 1."""
        exit_code = main(["--script", "docx_to_md"])
        assert exit_code == 1

        captured = capsys.readouterr()
        assert "--file" in captured.err

    def test_run_script_nonexistent_file_exits_1(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--script with non-existent --file prints error to stderr and exits 1."""
        missing_path = tmp_path / "does_not_exist.docx"
        exit_code = main(["--script", "docx_to_md", "--file", str(missing_path)])
        assert exit_code == 1

        captured = capsys.readouterr()
        assert "not found" in captured.err.lower()

    def test_run_script_tool_error_exits_1(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """ScriptToolError during --script execution prints error to stderr and exits 1."""
        docx_file = tmp_path / "sample.docx"
        docx_file.write_bytes(b"PK\x03\x04fake-docx")

        with patch(
            "src.cli.script_runner.run_tool",
            side_effect=ScriptToolError("Pandoc conversion failed: bad file"),
        ):
            exit_code = main(["--script", "docx_to_md", "--file", str(docx_file)])

        assert exit_code == 1
        captured = capsys.readouterr()
        assert "Pandoc conversion failed: bad file" in captured.err

    def test_list_scripts_includes_semantic_search(
        self,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--list-scripts includes semantic_search in output."""
        exit_code = main(["--list-scripts"])
        assert exit_code == 0

        captured = capsys.readouterr()
        assert "semantic_search" in captured.out

    def test_run_script_semantic_search_success(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--script semantic_search --dir ... --query ... --top-k ... prints Markdown and exits 0."""
        with patch(
            "src.cli.script_runner.run_tool",
            return_value="### Semantic Search Results\n| 1 | `notes.txt` |",
        ) as mock_run:
            exit_code = main([
                "--script", "semantic_search",
                "--dir", str(tmp_path),
                "--query", "notes",
                "--top-k", "5",
            ])

        assert exit_code == 0
        captured = capsys.readouterr()
        assert "### Semantic Search Results" in captured.out
        mock_run.assert_called_once_with(
            tool_id="semantic_search",
            directory=str(tmp_path),
            query="notes",
            top_k=5,
        )

    def test_run_script_semantic_search_default_top_k(
        self,
        tmp_path: Path,
    ) -> None:
        """--script semantic_search defaults --top-k to 3."""
        with patch("src.cli.script_runner.run_tool", return_value="ok") as mock_run:
            exit_code = main([
                "--script", "semantic_search",
                "--dir", str(tmp_path),
                "--query", "config",
            ])

        assert exit_code == 0
        mock_run.assert_called_once_with(
            tool_id="semantic_search",
            directory=str(tmp_path),
            query="config",
            top_k=3,
        )

    def test_run_script_semantic_search_missing_dir_exits_1(
        self,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--script semantic_search without --dir prints error to stderr and exits 1."""
        exit_code = main(["--script", "semantic_search", "--query", "config"])
        assert exit_code == 1

        captured = capsys.readouterr()
        assert "--dir" in captured.err

    def test_run_script_semantic_search_missing_query_exits_1(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--script semantic_search without --query prints error to stderr and exits 1."""
        exit_code = main(["--script", "semantic_search", "--dir", str(tmp_path)])
        assert exit_code == 1

        captured = capsys.readouterr()
        assert "--query" in captured.err

    def test_run_script_semantic_search_tool_error_exits_1(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """ScriptToolError during semantic_search prints error to stderr and exits 1."""
        with patch(
            "src.cli.script_runner.run_tool",
            side_effect=ScriptToolError("Directory does not exist"),
        ):
            exit_code = main([
                "--script", "semantic_search",
                "--dir", str(tmp_path),
                "--query", "config",
            ])

        assert exit_code == 1
        captured = capsys.readouterr()
        assert "Directory does not exist" in captured.err

    def test_run_script_exe_icon_extractor_success(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--script exe_icon_extractor --exe ... --min-size ... prints Markdown and exits 0."""
        exe_file = tmp_path / "MyApp.exe"
        exe_file.write_bytes(b"MZ")

        with patch(
            "src.cli.script_runner.run_tool",
            return_value="### Extracted Icons\n- `MyApp_g1_all.ico`",
        ) as mock_run:
            exit_code = main([
                "--script", "exe_icon_extractor",
                "--exe", str(exe_file),
                "--min-size", "128",
            ])

        assert exit_code == 0
        captured = capsys.readouterr()
        assert "### Extracted Icons" in captured.out
        mock_run.assert_called_once_with(
            tool_id="exe_icon_extractor",
            exe_path=str(exe_file),
            min_size=128,
        )

    def test_run_script_exe_icon_extractor_default_min_size(
        self,
        tmp_path: Path,
    ) -> None:
        """--script exe_icon_extractor defaults --min-size to 100."""
        exe_file = tmp_path / "MyApp.exe"
        exe_file.write_bytes(b"MZ")

        with patch("src.cli.script_runner.run_tool", return_value="ok") as mock_run:
            exit_code = main([
                "--script", "exe_icon_extractor",
                "--exe", str(exe_file),
            ])

        assert exit_code == 0
        mock_run.assert_called_once_with(
            tool_id="exe_icon_extractor",
            exe_path=str(exe_file),
            min_size=100,
        )

    def test_run_script_exe_icon_extractor_missing_exe_exits_1(
        self,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--script exe_icon_extractor without --exe prints error to stderr and exits 1."""
        exit_code = main(["--script", "exe_icon_extractor"])
        assert exit_code == 1

        captured = capsys.readouterr()
        assert "--exe" in captured.err

    def test_run_script_exe_icon_extractor_tool_error_exits_1(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """ScriptToolError during exe_icon_extractor prints error to stderr and exits 1."""
        exe_file = tmp_path / "Bad.exe"
        exe_file.write_bytes(b"MZ")

        with patch(
            "src.cli.script_runner.run_tool",
            side_effect=ScriptToolError("No icon resources found in executable."),
        ):
            exit_code = main([
                "--script", "exe_icon_extractor",
                "--exe", str(exe_file),
            ])

        assert exit_code == 1
        captured = capsys.readouterr()
        assert "No icon resources found in executable." in captured.err

    def test_run_script_strip_cli_bars_with_text_flag(
        self,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--script strip_cli_bars --text <payload> prints cleaned text and exits 0."""
        with patch(
            "src.cli.script_runner.run_tool",
            return_value="- Cleaned bullet",
        ) as mock_run:
            exit_code = main([
                "--script", "strip_cli_bars",
                "--text", "┃  - Cleaned bullet",
            ])

        assert exit_code == 0
        captured = capsys.readouterr()
        assert "- Cleaned bullet" in captured.out
        mock_run.assert_called_once_with(
            tool_id="strip_cli_bars",
            text="┃  - Cleaned bullet",
        )

    def test_run_script_strip_cli_bars_from_stdin(
        self,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--script strip_cli_bars reads payload from non-TTY stdin when --text is omitted."""
        import io

        fake_stdin = io.StringIO("┃  - From stdin")
        fake_stdin.isatty = lambda: False  # type: ignore[method-assign]
        monkeypatch.setattr(sys, "stdin", fake_stdin)

        with patch(
            "src.cli.script_runner.run_tool",
            return_value="- From stdin",
        ) as mock_run:
            exit_code = main(["--script", "strip_cli_bars"])

        assert exit_code == 0
        captured = capsys.readouterr()
        assert "- From stdin" in captured.out
        mock_run.assert_called_once_with(
            tool_id="strip_cli_bars",
            text="┃  - From stdin",
        )

    def test_run_script_strip_cli_bars_missing_text_and_tty_stdin_exits_1(
        self,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--script strip_cli_bars without --text and with TTY stdin prints error and exits 1."""
        import io

        fake_stdin = io.StringIO("")
        fake_stdin.isatty = lambda: True  # type: ignore[method-assign]
        monkeypatch.setattr(sys, "stdin", fake_stdin)

        exit_code = main(["--script", "strip_cli_bars"])
        assert exit_code == 1
        captured = capsys.readouterr()
        assert "--text" in captured.err or "stdin" in captured.err.lower()


class TestVoiceCLI:
    """Tests for --transcribe and --cleanup-transcript CLI flags."""

    def test_transcribe_success(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--transcribe <path> runs VoiceEngine.transcribe_file and prints transcript."""
        audio_file = tmp_path / "sample.wav"
        audio_file.write_bytes(b"RIFFfake")

        with patch("src.cli.VoiceEngine") as mock_engine_cls:
            mock_engine_cls.return_value.transcribe_file.return_value = "hello from audio"
            exit_code = main(["--transcribe", str(audio_file)])

        assert exit_code == 0
        captured = capsys.readouterr()
        assert "hello from audio" in captured.out
        mock_engine_cls.return_value.transcribe_file.assert_called_once_with(str(audio_file))

    def test_transcribe_missing_file_exits_1(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--transcribe with non-existent file exits 1."""
        missing_path = tmp_path / "missing.wav"
        exit_code = main(["--transcribe", str(missing_path)])
        assert exit_code == 1
        captured = capsys.readouterr()
        assert "not found" in captured.err.lower()

    def test_transcribe_error_exits_1(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--transcribe wraps runtime errors and exits 1."""
        audio_file = tmp_path / "sample.wav"
        audio_file.write_bytes(b"RIFFfake")

        with patch("src.cli.VoiceEngine") as mock_engine_cls:
            mock_engine_cls.return_value.transcribe_file.side_effect = RuntimeError("ASR failed")
            exit_code = main(["--transcribe", str(audio_file)])

        assert exit_code == 1
        captured = capsys.readouterr()
        assert "ASR failed" in captured.err

    def test_cleanup_transcript_success(
        self,
        mock_ollama_client: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """--cleanup-transcript invokes clean_transcript with selected provider."""
        with patch("src.cli.clean_transcript", return_value="Clean output.") as mock_clean:
            exit_code = main([
                "--cleanup-transcript", "um dirty text",
                "--cleanup-provider", "api",
                "--model", "custom-model",
                "--system-prompt", "Tighten it.",
            ])

        assert exit_code == 0
        captured = capsys.readouterr()
        assert "Clean output." in captured.out
        mock_clean.assert_called_once_with(
            text="um dirty text",
            provider="api",
            model="custom-model",
            system_prompt="Tighten it.",
            ollama_client=mock_ollama_client,
        )

    def test_cleanup_transcript_default_provider_is_ollama(
        self,
        mock_ollama_client: MagicMock,
    ) -> None:
        """--cleanup-transcript defaults --cleanup-provider to ollama."""
        with patch("src.cli.clean_transcript", return_value="Clean output.") as mock_clean:
            exit_code = main(["--cleanup-transcript", "um hello"])

        assert exit_code == 0
        mock_clean.assert_called_once_with(
            text="um hello",
            provider="ollama",
            model="",
            system_prompt="",
            ollama_client=mock_ollama_client,
        )

    def test_cleanup_transcript_error_exits_1(
        self,
        mock_ollama_client: MagicMock,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """VoiceCleanupError during --cleanup-transcript prints error and exits 1."""
        from src.voice_cleanup import VoiceCleanupError

        with patch(
            "src.cli.clean_transcript",
            side_effect=VoiceCleanupError("Cloud API missing"),
        ):
            exit_code = main(["--cleanup-transcript", "um hello", "--cleanup-provider", "api"])

        assert exit_code == 1
        captured = capsys.readouterr()
        assert "Cloud API missing" in captured.err



