"""Tests for extensible script runner and Pandoc DOCX-to-MD in src.script_runner."""

from __future__ import annotations

import base64
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from src.icon_extractor import IconExtractorError
from src.ollama_client import OllamaError
from src.script_runner import (
    TOOL_REGISTRY,
    ScriptToolError,
    convert_docx_to_md,
    list_tools,
    resolve_pandoc_path,
    run_tool,
)
from src.semantic_search import SemanticSearchError


def test_list_tools_returns_docx_to_md() -> None:
    """list_tools returns registered tools including docx_to_md metadata."""
    tools = list_tools()
    assert isinstance(tools, list)
    assert len(tools) >= 1
    expected = {
        "id": "docx_to_md",
        "name": "DOCX to Markdown (Pandoc)",
        "description": "Convert a .docx Word document to clean GitHub-Flavored Markdown (ignores images).",
        "accept": ".docx",
        "input_mode": "file",
    }
    assert expected in tools
    assert any(t["id"] == "docx_to_md" for t in TOOL_REGISTRY)


def test_list_tools_includes_semantic_search() -> None:
    """list_tools returns semantic_search metadata with directory_search input_mode."""
    tools = list_tools()
    expected = {
        "id": "semantic_search",
        "name": "Directory Semantic Search (all-minilm)",
        "description": "Rank directory contents (ls -a) by semantic similarity to a short query.",
        "accept": "",
        "input_mode": "directory_search",
    }
    assert expected in tools
    assert any(t["id"] == "semantic_search" for t in TOOL_REGISTRY)


def test_resolve_pandoc_path_from_env(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """resolve_pandoc_path prefers PANDOC_PATH when set and file exists."""
    fake_pandoc = tmp_path / "pandoc.exe"
    fake_pandoc.write_text("binary", encoding="utf-8")
    monkeypatch.setenv("PANDOC_PATH", str(fake_pandoc))
    monkeypatch.delenv("LOCALAPPDATA", raising=False)

    with patch("src.script_runner.shutil.which", return_value=None):
        assert resolve_pandoc_path() == str(fake_pandoc)


def test_resolve_pandoc_path_from_localappdata(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """resolve_pandoc_path falls back to LOCALAPPDATA/Pandoc/pandoc.exe."""
    monkeypatch.setenv("PANDOC_PATH", str(tmp_path / "missing_pandoc.exe"))
    local_dir = tmp_path / "LocalAppData"
    pandoc_exe = local_dir / "Pandoc" / "pandoc.exe"
    pandoc_exe.parent.mkdir(parents=True, exist_ok=True)
    pandoc_exe.write_text("binary", encoding="utf-8")
    monkeypatch.setenv("LOCALAPPDATA", str(local_dir))

    with patch("src.script_runner.shutil.which", return_value=None):
        assert resolve_pandoc_path() == str(pandoc_exe)


def test_resolve_pandoc_path_from_which(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """resolve_pandoc_path falls back to shutil.which('pandoc')."""
    monkeypatch.delenv("PANDOC_PATH", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "empty_local"))

    with patch("src.script_runner.shutil.which", return_value="/usr/bin/pandoc"):
        assert resolve_pandoc_path() == "/usr/bin/pandoc"


def test_resolve_pandoc_path_missing_raises(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """resolve_pandoc_path raises ScriptToolError when no executable is found."""
    monkeypatch.delenv("PANDOC_PATH", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "empty_local"))

    with patch("src.script_runner.shutil.which", return_value=None):
        with pytest.raises(
            ScriptToolError,
            match="Pandoc executable not found. Install Pandoc or set PANDOC_PATH.",
        ):
            resolve_pandoc_path()


def test_convert_docx_to_md_via_file_path(tmp_path: Path) -> None:
    """convert_docx_to_md converts an existing file_path via pandoc subprocess."""
    docx_file = tmp_path / "sample.docx"
    docx_file.write_bytes(b"PK\x03\x04fake-docx")

    mock_proc = MagicMock(returncode=0, stdout="# Heading\n\nBody text\n", stderr="")

    with (
        patch("src.script_runner.resolve_pandoc_path", return_value="pandoc"),
        patch("src.script_runner.subprocess.run", return_value=mock_proc) as mock_run,
    ):
        result = convert_docx_to_md(file_path=docx_file)

    assert result == "# Heading\n\nBody text\n"
    mock_run.assert_called_once_with(
        ["pandoc", "-f", "docx", "-t", "gfm", "--wrap=none", str(docx_file)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )


def test_convert_docx_to_md_via_base64_with_data_uri() -> None:
    """convert_docx_to_md decodes base64 (stripping data URI prefix) to temp .docx."""
    raw_bytes = b"PK\x03\x04docx-payload"
    encoded = base64.b64encode(raw_bytes).decode("ascii")
    data_uri = (
        "data:application/vnd.openxmlformats-officedocument.wordprocessingml.document;"
        f"base64,{encoded}"
    )

    captured_bytes: list[bytes] = []
    captured_suffix: list[str] = []

    def fake_run(cmd: list[str], **kwargs: object) -> MagicMock:
        target = Path(cmd[-1])
        captured_suffix.append(target.suffix)
        captured_bytes.append(target.read_bytes())
        return MagicMock(returncode=0, stdout="Converted MD", stderr="")

    with (
        patch("src.script_runner.resolve_pandoc_path", return_value="pandoc"),
        patch("src.script_runner.subprocess.run", side_effect=fake_run),
    ):
        result = convert_docx_to_md(file_base64=data_uri, filename="report.docx")

    assert result == "Converted MD"
    assert captured_suffix == [".docx"]
    assert captured_bytes == [raw_bytes]


def test_convert_docx_to_md_invalid_base64_raises() -> None:
    """convert_docx_to_md raises ScriptToolError on malformed base64 input."""
    with patch("src.script_runner.resolve_pandoc_path", return_value="pandoc"):
        with pytest.raises(ScriptToolError, match="Invalid base64"):
            convert_docx_to_md(file_base64="!!!not-valid-base64!!!")


def test_convert_docx_to_md_nonzero_exit_raises(tmp_path: Path) -> None:
    """convert_docx_to_md raises ScriptToolError when pandoc exits non-zero."""
    docx_file = tmp_path / "broken.docx"
    docx_file.write_bytes(b"bad")

    mock_proc = MagicMock(returncode=2, stdout="", stderr="corrupt archive\n")

    with (
        patch("src.script_runner.resolve_pandoc_path", return_value="pandoc"),
        patch("src.script_runner.subprocess.run", return_value=mock_proc),
    ):
        with pytest.raises(
            ScriptToolError, match="Pandoc conversion failed: corrupt archive"
        ):
            convert_docx_to_md(file_path=docx_file)


def test_convert_docx_to_md_missing_input_raises(tmp_path: Path) -> None:
    """convert_docx_to_md raises ScriptToolError when no valid input is provided."""
    with pytest.raises(ScriptToolError):
        convert_docx_to_md()

    with pytest.raises(ScriptToolError):
        convert_docx_to_md(file_path=tmp_path / "does_not_exist.docx", file_base64="")


def test_run_tool_dispatches_case_insensitive(tmp_path: Path) -> None:
    """run_tool dispatches 'docx_to_md' case-insensitively."""
    docx_file = tmp_path / "doc.docx"
    docx_file.write_bytes(b"data")

    with patch(
        "src.script_runner.convert_docx_to_md", return_value="# Output"
    ) as mock_convert:
        result = run_tool("DOCX_TO_MD", file_path=docx_file, filename="doc.docx")

    assert result == "# Output"
    mock_convert.assert_called_once_with(
        file_path=docx_file, file_base64="", filename="doc.docx"
    )


def test_run_tool_unknown_raises() -> None:
    """run_tool raises ScriptToolError for an unknown tool_id."""
    with pytest.raises(ScriptToolError, match="Unknown tool"):
        run_tool("nonexistent_tool")


def test_run_tool_semantic_search_success(tmp_path: Path) -> None:
    """run_tool dispatches semantic_search and formats results as Markdown."""
    fake_results = [
        {"rank": 1, "name": "readme.md", "type": "file", "path": str(tmp_path / "readme.md"), "score": 0.92}
    ]
    with (
        patch("src.script_runner.search_directory", return_value=fake_results) as mock_search,
        patch("src.script_runner.format_results_markdown", return_value="### Semantic Search Results\n...") as mock_fmt,
    ):
        output = run_tool(
            "SEMANTIC_SEARCH",
            directory=str(tmp_path),
            query="readme",
            top_k=5,
            model="all-minilm",
        )

    assert output == "### Semantic Search Results\n..."
    mock_search.assert_called_once_with(
        directory=str(tmp_path),
        query="readme",
        top_k=5,
        model="all-minilm",
    )
    mock_fmt.assert_called_once_with(
        directory=str(tmp_path),
        query="readme",
        results=fake_results,
    )


def test_run_tool_semantic_search_wraps_semantic_search_error() -> None:
    """run_tool catches SemanticSearchError and raises ScriptToolError."""
    with patch(
        "src.script_runner.search_directory",
        side_effect=SemanticSearchError("Query cannot be empty"),
    ):
        with pytest.raises(ScriptToolError, match="Query cannot be empty"):
            run_tool("semantic_search", directory="/tmp", query="")


def test_run_tool_semantic_search_wraps_ollama_error() -> None:
    """run_tool catches OllamaError and raises ScriptToolError."""
    with patch(
        "src.script_runner.search_directory",
        side_effect=OllamaError("Connection refused"),
    ):
        with pytest.raises(ScriptToolError, match="Connection refused"):
            run_tool("semantic_search", directory="/tmp", query="test")


def test_list_tools_includes_exe_icon_extractor() -> None:
    """list_tools returns exe_icon_extractor metadata with exe_file input_mode."""
    tools = list_tools()
    expected = {
        "id": "exe_icon_extractor",
        "name": "EXE Icon Extractor",
        "description": "Extract .ico icon files from a Windows .exe into <exe_dir>/<exe_name>_icon/.",
        "accept": ".exe",
        "input_mode": "exe_file",
    }
    assert expected in tools
    assert any(t["id"] == "exe_icon_extractor" for t in TOOL_REGISTRY)


def test_run_tool_exe_icon_extractor_success(tmp_path: Path) -> None:
    """run_tool dispatches exe_icon_extractor and formats results as Markdown."""
    fake_result = {
        "exe_path": str(tmp_path / "App.exe"),
        "output_dir": str(tmp_path / "App_icon"),
        "extracted_files": [str(tmp_path / "App_icon" / "App_g1_all.ico")],
        "total_variants": 1,
        "used_fallback": False,
    }
    with (
        patch("src.script_runner.extract_exe_icons", return_value=fake_result) as mock_extract,
        patch("src.script_runner.format_icon_results_markdown", return_value="### Extracted Icons\n") as mock_fmt,
    ):
        output = run_tool(
            "EXE_ICON_EXTRACTOR",
            exe_path=str(tmp_path / "App.exe"),
            min_size=128,
        )

    assert output == "### Extracted Icons\n"
    mock_extract.assert_called_once_with(str(tmp_path / "App.exe"), min_size=128)
    mock_fmt.assert_called_once_with(fake_result)


def test_run_tool_exe_icon_extractor_wraps_error() -> None:
    """run_tool catches IconExtractorError and raises ScriptToolError."""
    with patch(
        "src.script_runner.extract_exe_icons",
        side_effect=IconExtractorError("No icon resources found in executable."),
    ):
        with pytest.raises(ScriptToolError, match="No icon resources found in executable."):
            run_tool("exe_icon_extractor", exe_path="C:/missing.exe")


def test_list_tools_includes_strip_cli_bars() -> None:
    """list_tools returns strip_cli_bars metadata with text input_mode."""
    tools = list_tools()
    expected = {
        "id": "strip_cli_bars",
        "name": "Strip CLI Bars (agy copy cleaner)",
        "description": "Remove leading vertical bar characters (┃ / │) and base indentation from copied CLI text.",
        "accept": "",
        "input_mode": "text",
    }
    assert expected in tools
    assert any(t["id"] == "strip_cli_bars" for t in TOOL_REGISTRY)


def test_run_tool_strip_cli_bars_success() -> None:
    """run_tool dispatches strip_cli_bars case-insensitively and returns cleaned text."""
    raw = "Header\n┃  - Item 1\n┃    - Nested"
    expected = "Header\n- Item 1\n  - Nested"
    output = run_tool("STRIP_CLI_BARS", text=raw)
    assert output == expected

