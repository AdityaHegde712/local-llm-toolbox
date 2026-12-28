"""Extensible local script runner with Pandoc DOCX-to-Markdown conversion."""

from __future__ import annotations

import base64
import binascii
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Optional, Union

from src.icon_extractor import (
    IconExtractorError,
    extract_exe_icons,
    format_icon_results_markdown,
)
from src.ollama_client import OllamaError
from src.semantic_search import (
    SemanticSearchError,
    format_results_markdown,
    search_directory,
)
from src.text_cleaner import strip_cli_bars

_DATA_URI_PREFIX_RE = re.compile(r"^data:[^;]*;base64,", re.IGNORECASE)
_PANDOC_TIMEOUT_SECONDS = 60


class ScriptToolError(Exception):
    """Raised when a script tool fails validation, discovery, or execution."""


TOOL_REGISTRY: list[dict[str, str]] = [
    {
        "id": "docx_to_md",
        "name": "DOCX to Markdown (Pandoc)",
        "description": "Convert a .docx Word document to clean GitHub-Flavored Markdown (ignores images).",
        "accept": ".docx",
        "input_mode": "file",
    },
    {
        "id": "semantic_search",
        "name": "Directory Semantic Search (all-minilm)",
        "description": "Rank directory contents (ls -a) by semantic similarity to a short query.",
        "accept": "",
        "input_mode": "directory_search",
    },
    {
        "id": "exe_icon_extractor",
        "name": "EXE Icon Extractor",
        "description": "Extract .ico icon files from a Windows .exe into <exe_dir>/<exe_name>_icon/.",
        "accept": ".exe",
        "input_mode": "exe_file",
    },
    {
        "id": "strip_cli_bars",
        "name": "Strip CLI Bars (agy copy cleaner)",
        "description": "Remove leading vertical bar characters (┃ / │) and base indentation from copied CLI text.",
        "accept": "",
        "input_mode": "text",
    },
]


def list_tools() -> list[dict[str, str]]:
    """Return metadata for all registered local script tools."""
    return [dict(tool) for tool in TOOL_REGISTRY]


def resolve_pandoc_path() -> str:
    """Resolve the Pandoc executable path from env, LocalAppData, or PATH."""
    env_pandoc = os.environ.get("PANDOC_PATH", "").strip()
    if env_pandoc and Path(env_pandoc).is_file():
        return env_pandoc

    local_appdata = os.environ.get("LOCALAPPDATA", "").strip()
    if local_appdata:
        candidate = Path(local_appdata) / "Pandoc" / "pandoc.exe"
        if candidate.is_file():
            return str(candidate)

    which_pandoc = shutil.which("pandoc")
    if which_pandoc:
        return which_pandoc

    raise ScriptToolError(
        "Pandoc executable not found. Install Pandoc or set PANDOC_PATH."
    )


def _run_pandoc_docx(pandoc_path: str, target_path: Path) -> str:
    """Execute Pandoc to convert a DOCX file to GitHub-Flavored Markdown."""
    try:
        proc = subprocess.run(
            [pandoc_path, "-f", "docx", "-t", "gfm", "--wrap=none", str(target_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=_PANDOC_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ScriptToolError(
            f"Pandoc conversion timed out after {_PANDOC_TIMEOUT_SECONDS}s."
        ) from exc
    except OSError as exc:
        raise ScriptToolError(f"Failed to execute Pandoc: {exc}") from exc

    if proc.returncode != 0:
        raise ScriptToolError(f"Pandoc conversion failed: {proc.stderr.strip()}")

    return proc.stdout


def convert_docx_to_md(
    file_path: Optional[Union[str, Path]] = None,
    file_base64: str = "",
    filename: str = "input.docx",
) -> str:
    """Convert a .docx file (by path or base64 payload) to GitHub-Flavored Markdown."""
    resolved_file: Optional[Path] = None
    if file_path is not None and str(file_path).strip():
        candidate = Path(file_path)
        if candidate.is_file():
            resolved_file = candidate

    cleaned_b64 = file_base64.strip()
    if resolved_file is None and not cleaned_b64:
        raise ScriptToolError(
            "Provide an existing file_path or a non-empty file_base64 payload."
        )

    pandoc_path = resolve_pandoc_path()

    if resolved_file is not None:
        return _run_pandoc_docx(pandoc_path, resolved_file)

    stripped_b64 = _DATA_URI_PREFIX_RE.sub("", cleaned_b64)
    try:
        raw_bytes = base64.b64decode(stripped_b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ScriptToolError(f"Invalid base64 payload: {exc}") from exc

    safe_stem = Path(filename).stem if filename else "input"
    safe_name = f"{safe_stem or 'input'}.docx"

    with tempfile.TemporaryDirectory() as tmp_dir:
        temp_docx = Path(tmp_dir) / safe_name
        temp_docx.write_bytes(raw_bytes)
        return _run_pandoc_docx(pandoc_path, temp_docx)


def run_tool(
    tool_id: str,
    file_path: Optional[Union[str, Path]] = None,
    file_base64: str = "",
    filename: str = "",
    directory: str = "",
    query: str = "",
    top_k: int = 3,
    model: str = "all-minilm",
    exe_path: str = "",
    min_size: int = 100,
    text: str = "",
) -> str:
    """Dispatch a registered script tool by ID."""
    normalized_id = tool_id.strip().lower()
    if normalized_id == "docx_to_md":
        return convert_docx_to_md(
            file_path=file_path,
            file_base64=file_base64,
            filename=filename,
        )
    if normalized_id == "semantic_search":
        try:
            results = search_directory(
                directory=directory,
                query=query,
                top_k=top_k,
                model=model,
            )
        except (SemanticSearchError, OllamaError) as exc:
            raise ScriptToolError(str(exc)) from exc
        return format_results_markdown(
            directory=directory,
            query=query,
            results=results,
        )
    if normalized_id == "exe_icon_extractor":
        try:
            result = extract_exe_icons(exe_path, min_size=min_size)
        except IconExtractorError as exc:
            raise ScriptToolError(str(exc)) from exc
        return format_icon_results_markdown(result)
    if normalized_id == "strip_cli_bars":
        return strip_cli_bars(text)

    raise ScriptToolError(f"Unknown tool: {tool_id}")
